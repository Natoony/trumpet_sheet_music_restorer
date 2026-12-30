"""Jobs API routes: create, list, status, WebSocket progress."""

import uuid
from datetime import datetime, timedelta, timezone
from typing import List

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db, get_upload_rate_limit
from app.config import settings
from app.limiter import limiter
from app.models.job import Job, JobStatus, JobType
from app.models.user import User
from app.schemas.job import (
    JobCreate,
    JobResponse,
    JobDetail,
    JobProgressUpdate,
    JobCancelRequest,
    JobListParams,
    JobListResponse,
)
from app.utils.logging import get_logger
from app.utils.storage import get_file_url, save_upload_file
from app.workers.celery_app import celery_app

router = APIRouter(prefix="/jobs", tags=["Jobs"])
logger = get_logger(__name__)


@router.post("", response_model=JobDetail, status_code=status.HTTP_201_CREATED)
@limiter.limit(get_upload_rate_limit)
async def create_job(
    request: Request,
    job_type: JobType = Form(...),
    options: str = Form(...),  # JSON string
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> JobDetail:
    """Create a new processing job with file upload."""
    import json

    # Parse and validate options
    try:
        options_dict = json.loads(options)
    except json.JSONDecodeError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JSON in options",
        )

    # Validate file
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No filename provided",
        )

    # Check file size
    file_data = await file.read()
    if len(file_data) > settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File too large (max {settings.MAX_UPLOAD_SIZE_MB}MB)",
        )

    # Validate content type
    allowed_types = {
        JobType.IMAGE: ["image/png", "image/jpeg", "image/tiff", "image/bmp", "application/pdf"],
        JobType.AUDIO: ["audio/mpeg", "audio/wav", "audio/flac", "audio/ogg", "audio/mp4"],
        JobType.HYBRID: ["application/zip"],  # Zip containing image + audio
    }
    if file.content_type not in allowed_types.get(job_type, []):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type for {job_type.value}: {file.content_type}",
        )

    # Save file to storage
    storage_key = await save_upload_file(
        file_data,
        file.filename,
        file.content_type or "application/octet-stream",
        prefix="uploads",
    )

    # Create job record
    job = Job(
        user_id=user.id if user else None,
        job_type=job_type,
        status=JobStatus.PENDING,
        original_filename=file.filename,
        original_file_size=len(file_data),
        original_content_type=file.content_type or "application/octet-stream",
        input_storage_key=storage_key,
        options=options_dict,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=settings.FILE_TTL_HOURS),
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)

    # Queue the job
    celery_app.send_task(
        "process_job",
        args=[str(job.id)],
        queue="processing",
    )

    logger.info("Job created", job_id=str(job.id), job_type=job_type.value, user_id=user.id if user else None)

    return await _job_to_detail(job, db)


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

    return await _job_to_detail(job, db)


@router.websocket("/{job_id}/ws")
async def job_websocket(
    websocket: WebSocket,
    job_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    """WebSocket endpoint for real-time job progress."""
    await websocket.accept()

    try:
        # Send initial state
        job = await db.get(Job, job_id)
        if not job:
            await websocket.send_json({"error": "Job not found"})
            await websocket.close()
            return

        await websocket.send_json(_job_to_progress_update(job))

        # Subscribe to Celery events or poll
        # For simplicity, we'll poll the database
        import asyncio

        while True:
            await asyncio.sleep(1)
            await db.refresh(job)

            await websocket.send_json(_job_to_progress_update(job))

            if job.status in (JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.CANCELLED):
                break

    except WebSocketDisconnect:
        logger.info("WebSocket disconnected", job_id=str(job_id))
    except Exception as e:
        logger.error("WebSocket error", job_id=str(job_id), error=str(e))
        try:
            await websocket.send_json({"error": str(e)})
        except Exception:
            pass
        await websocket.close()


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

    # Revoke Celery task
    celery_app.control.revoke(str(job.id), terminate=True)

    job.status = JobStatus.CANCELLED
    job.completed_at = datetime.now(timezone.utc)
    await db.commit()

    logger.info("Job cancelled", job_id=str(job_id))
    return {"message": "Job cancelled"}


@router.get("/{job_id}/download/pdf")
async def download_pdf(
    job_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Get signed URL for PDF download."""
    job = await db.get(Job, job_id)
    if not job or not job.output_pdf_storage_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="PDF not found",
        )

    if job.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized",
        )

    url = await get_file_url(job.output_pdf_storage_key)
    if not url:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not generate download URL",
        )

    return {"url": url, "filename": f"{job.original_filename.rsplit('.', 1)[0]}_trumpet_restored.pdf"}


@router.get("/{job_id}/download/xml")
async def download_xml(
    job_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Get signed URL for MusicXML download."""
    job = await db.get(Job, job_id)
    if not job or not job.output_xml_storage_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="MusicXML not found",
        )

    if job.user_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized",
        )

    url = await get_file_url(job.output_xml_storage_key)
    if not url:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not generate download URL",
        )

    return {"url": url, "filename": f"{job.original_filename.rsplit('.', 1)[0]}_trumpet.musicxml"}


# Helper functions


def _job_to_response(job: Job) -> JobResponse:
    return JobResponse(
        id=job.id,
        job_type=job.job_type,
        status=job.status,
        original_filename=job.original_filename,
        progress=job.progress,
        current_step=job.current_step,
        page_count=job.page_count,
        duration_seconds=job.duration_seconds,
        created_at=job.created_at,
        completed_at=job.completed_at,
        error_message=job.error_message,
    )


async def _job_to_detail(job: Job, db: AsyncSession) -> JobDetail:
    pdf_url = None
    xml_url = None
    if job.output_pdf_storage_key:
        pdf_url = await get_file_url(job.output_pdf_storage_key)
    if job.output_xml_storage_key:
        xml_url = await get_file_url(job.output_xml_storage_key)

    return JobDetail(
        **_job_to_response(job).model_dump(),
        options=job.options,
        original_file_size=job.original_file_size,
        original_content_type=job.original_content_type,
        steps_completed=job.steps_completed,
        logs=job.logs,
        output_pdf_url=pdf_url,
        output_xml_url=xml_url,
        omr_engine_used=job.omr_engine_used,
        audio_engine_used=job.audio_engine_used,
    )


def _job_to_progress_update(job: Job) -> JobProgressUpdate:
    return JobProgressUpdate(
        job_id=job.id,
        status=job.status,
        progress=job.progress,
        current_step=job.current_step,
        steps_completed=job.steps_completed,
        logs=job.logs,
        error_message=job.error_message,
    )