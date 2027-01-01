"""Jobs API routes: create, list, status, WebSocket progress."""

import asyncio
import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import PurePosixPath

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    Response,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from pydantic import ValidationError
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import InvalidRequestError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    get_current_user,
    get_db,
    get_upload_rate_limit,
    upload_limit_key,
    user_from_access_token,
)
from app.config import settings
from app.limiter import limiter
from app.models.job import Correction, Job, JobStatus, JobType
from app.models.user import User
from app.pipelines.score_rebuilder import INSTRUMENTS, Part, engrave
from app.schemas.job import (
    AudioProcessingOptions,
    ImageProcessingOptions,
    JobChange,
    JobResponse,
    JobDetail,
    JobProgressUpdate,
    JobListParams,
    JobListResponse,
    PartDetail,
    printable,
)
from app.utils.logging import get_logger
from app.utils.storage import get_storage, save_upload_file
from app.workers.runner import dispatch, revoke

router = APIRouter(prefix="/jobs", tags=["Jobs"])
logger = get_logger(__name__)

# Each MuseScore uses a processor and a few hundred MB, so two run at a time.
engraving = asyncio.Semaphore(2)

# Hybrid jobs have no pipeline yet, so they are refused.
OPTIONS_BY_TYPE = {
    JobType.IMAGE: ImageProcessingOptions,
    JobType.AUDIO: AudioProcessingOptions,
}
CONTENT_TYPES = {
    JobType.IMAGE: {"image/png", "image/jpeg", "image/tiff", "image/bmp", "application/pdf"},
    JobType.AUDIO: {
        "audio/mpeg", "audio/wav", "audio/x-wav", "audio/flac", "audio/ogg", "audio/mp4", "audio/x-m4a",
    },
}
FINISHED = (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED)


@router.post("", response_model=JobDetail, status_code=status.HTTP_201_CREATED)
@limiter.limit(get_upload_rate_limit, key_func=upload_limit_key)
async def create_job(
    request: Request,
    job_type: JobType = Form(...),
    options: str = Form(...),  # JSON string
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> JobDetail:
    """Create a new processing job with file upload."""
    if job_type not in OPTIONS_BY_TYPE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{job_type.value.capitalize()} jobs are not supported yet",
        )

    try:
        parsed_options = OPTIONS_BY_TYPE[job_type](**json.loads(options))
    except (json.JSONDecodeError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON in options",
        )
    except ValidationError as e:
        problems = "; ".join(f"{'.'.join(map(str, p['loc']))}: {p['msg']}" for p in e.errors())
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Invalid options. {problems}")

    # Validate file
    # Keep only the last part, so a crafted name cannot point at another folder.
    name = PurePosixPath(printable(file.filename or "").replace("\\", "/"))
    filename = name.stem[:200] + name.suffix
    if not filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No filename provided",
        )

    # Check file size
    if (file.size or 0) > settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File too large (max {settings.MAX_UPLOAD_SIZE_MB}MB)",
        )
    file_data = await file.read()

    if file.content_type not in CONTENT_TYPES[job_type]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type for {job_type.value}: {file.content_type}",
        )

    # Save file to storage
    try:
        storage_key = await save_upload_file(file_data, filename, file.content_type)
    except ValueError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))

    # Create job record
    job = Job(
        user_id=user.id,
        job_type=job_type,
        status=JobStatus.PENDING,
        original_filename=filename,
        original_file_size=len(file_data),
        original_content_type=file.content_type,
        input_storage_key=storage_key,
        options=parsed_options.model_dump(),
        expires_at=datetime.now(timezone.utc) + timedelta(hours=settings.FILE_TTL_HOURS),
    )
    db.add(job)
    try:
        await db.commit()
    except Exception:  # such as an account deleted during the upload
        await delete_files([storage_key])
        raise
    await db.refresh(job)

    try:
        dispatch(job)
    except Exception:
        logger.exception("Job could not be queued", job_id=str(job.id))
        await db.delete(job)
        await db.commit()
        await delete_files([storage_key])
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The server cannot take new jobs right now. Try again later.")

    logger.info("Job created", job_id=str(job.id), job_type=job_type.value, user_id=user.id)

    return _job_to_detail(job)


@router.get("", response_model=JobListResponse)
async def list_jobs(
    params: JobListParams = Depends(),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> JobListResponse:
    """List jobs for the current user."""
    query = select(Job).where(Job.user_id == user.id)

    if params.status:
        query = query.where(Job.status == params.status)
    if params.job_type:
        query = query.where(Job.job_type == params.job_type)
    if params.search:
        query = query.where(
            or_(
                Job.original_filename.icontains(params.search, autoescape=True),
                Job.options["title"].as_string().icontains(params.search, autoescape=True),
            )
        )

    # Count total
    count_query = select(func.count()).select_from(query.subquery())
    total = await db.scalar(count_query) or 0

    # Apply sorting
    sort_col = getattr(Job, params.sort_by, Job.created_at)
    if params.sort_order == "desc":
        query = query.order_by(sort_col.desc())
    else:
        query = query.order_by(sort_col.asc())

    query = query.limit(params.limit).offset(params.offset)
    result = await db.execute(query)
    jobs = result.scalars().all()

    items = [_job_to_response(job) for job in jobs]
    return JobListResponse(items=items, total=total, limit=params.limit, offset=params.offset)


@router.get("/{job_id}", response_model=JobDetail)
async def get_job(
    job_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> JobDetail:
    """Get job details."""
    job = await db.get(Job, job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found",
        )

    # Check ownership
    if job.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to view this job",
        )

    return _job_to_detail(job)


@router.websocket("/{job_id}/ws")
async def job_websocket(
    websocket: WebSocket,
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    """
    Sends a job's progress until it finishes.

    Browsers cannot set headers on a WebSocket, so the first message must be
    {"token": "<access token>"} from the user who owns the job.
    """
    await websocket.accept()
    try:
        message = await asyncio.wait_for(websocket.receive_json(), timeout=10)
        user = await user_from_access_token(message["token"], db)
        job = await db.get(Job, job_id)
    except WebSocketDisconnect:
        return
    except (HTTPException, KeyError, TypeError, ValueError, asyncio.TimeoutError):
        await websocket.close(status.WS_1008_POLICY_VIOLATION)
        return

    if not job or job.user_id != user.id:
        await websocket.close(status.WS_1008_POLICY_VIOLATION)
        return

    try:
        while True:
            await websocket.send_json(_job_to_progress_update(job).model_dump(mode="json"))
            if job.status in FINISHED:
                await websocket.close()
                return
            await db.commit()  # gives the connection back while waiting
            await asyncio.sleep(1)
            await db.refresh(job)
    except InvalidRequestError:  # the job was deleted
        await websocket.close()
    except WebSocketDisconnect:
        logger.info("WebSocket disconnected", job_id=str(job_id))


@router.post("/{job_id}/cancel")
async def cancel_job(
    job_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Cancel a pending or processing job."""
    job = await db.get(Job, job_id)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job not found",
        )

    if job.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to cancel this job",
        )

    if job.status not in (JobStatus.PENDING, JobStatus.QUEUED, JobStatus.PROCESSING):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot cancel job in status: {job.status.value}",
        )

    job.status = JobStatus.CANCELLED
    job.completed_at = datetime.now(timezone.utc)
    await db.commit()
    revoke(job)

    logger.info("Job cancelled", job_id=str(job_id))
    return {"message": "Job cancelled"}


@router.get("/{job_id}/parts/{instrument}", response_model=PartDetail)
async def get_part(
    job_id: uuid.UUID,
    instrument: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PartDetail:
    """What to look out for when the score is shown for this instrument."""
    _, part = await _load_part(job_id, instrument, user, db)
    return PartDetail(out_of_range=part.out_of_range(), to_check=part.to_check())


@router.get("/{job_id}/parts/{instrument}/xml")
async def get_part_xml(
    job_id: uuid.UUID,
    instrument: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    _, part = await _load_part(job_id, instrument, user, db)
    return Response(part.xml(), media_type="application/vnd.recordare.musicxml+xml")


@router.get("/{job_id}/parts/{instrument}/pdf")
async def get_part_pdf(
    job_id: uuid.UUID,
    instrument: str,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    job, part = await _load_part(job_id, instrument, user, db)
    pdf = await get_storage().get(job.output_pdf_storage_key) if part.is_saved_as_is else None
    if pdf is None:
        await db.commit()  # gives the connection back: engraving can take minutes
        async with engraving:
            pdf = await asyncio.to_thread(engrave, part.xml())
    return Response(pdf, media_type="application/pdf")


@router.patch("/{job_id}", response_model=JobDetail)
async def change_job(
    job_id: uuid.UUID,
    change: JobChange,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> JobDetail:
    job = await db.get(Job, job_id)
    if not job or job.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    job.options = {**job.options, "composer": (change.composer or "").strip() or None}
    await db.commit()
    return _job_to_detail(job)


@router.delete("/{job_id}")
async def delete_job(
    job_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Delete a job and its files, stopping it first if it is running."""
    job = await db.get(Job, job_id)
    if not job or job.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    files = await remove_job(job, db)
    await db.commit()
    await delete_files(files)
    return {"message": "Job deleted"}


# Helper functions


async def remove_job(job: Job, db: AsyncSession) -> list[str]:
    """
    Deletes the job's rows and returns the names of its files.

    The caller commits and only then deletes the files. A job that is just
    finishing either saved first, and its files go here, or finds its row gone
    and removes them itself.
    """
    if job.status not in FINISHED:
        revoke(job)
    await db.execute(delete(Correction).where(Correction.job_id == job.id))
    await db.execute(delete(Job).where(Job.id == job.id))
    return [job.input_storage_key, f"outputs/{job.id}/score.pdf", f"outputs/{job.id}/score.musicxml"]


async def delete_files(keys: list[str]) -> None:
    for key in keys:
        try:
            await get_storage().delete(key)
        except Exception:  # the rows are gone, so the other files must still go
            logger.exception("File could not be deleted", key=key)


async def _load_part(job_id: uuid.UUID, instrument: str, user: User, db: AsyncSession) -> tuple[Job, Part]:
    job = await db.get(Job, job_id)
    if not job or job.user_id != user.id or not job.output_xml_storage_key:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Score not found")
    if instrument not in INSTRUMENTS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown instrument")
    saved = await get_storage().get(job.output_xml_storage_key)
    if saved is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "The files of this score are gone")
    return job, Part(saved, instrument, job.options.get("composer"))


def _title(job: Job) -> str:
    return job.options.get("title") or PurePosixPath(job.original_filename).stem.replace("_", " ")


def _job_to_response(job: Job) -> JobResponse:
    return JobResponse(
        id=job.id,
        job_type=job.job_type,
        status=job.status,
        title=_title(job),
        original_filename=job.original_filename,
        progress=job.progress,
        current_step=job.current_step,
        page_count=job.page_count,
        duration_seconds=job.duration_seconds,
        created_at=job.created_at,
        completed_at=job.completed_at,
        error_message=job.error_message,
    )


def _job_to_detail(job: Job) -> JobDetail:
    return JobDetail(
        **_job_to_response(job).model_dump(),
        started_at=job.started_at,
        options=job.options,
        original_file_size=job.original_file_size,
        original_content_type=job.original_content_type,
        steps_completed=job.steps_completed,
        logs=job.logs,
        omr_engine_used=job.omr_engine_used,
        audio_engine_used=job.audio_engine_used,
    )


def _job_to_progress_update(job: Job) -> JobProgressUpdate:
    return JobProgressUpdate(
        job_id=job.id,
        status=job.status,
        progress=job.progress,
        current_step=job.current_step,
        started_at=job.started_at,
        steps_completed=job.steps_completed,
        logs=job.logs,
        error_message=job.error_message,
    )
