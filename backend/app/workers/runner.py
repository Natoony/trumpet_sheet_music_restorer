"""Starts jobs, and runs them the same way under Celery or in this process."""

import asyncio
import importlib
import os
import shutil
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import IO, Awaitable, Callable, Optional
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.exc import InvalidRequestError
from sqlalchemy.orm.exc import StaleDataError

from app.config import settings
from app.database import worker_session
from app.models.job import Job, JobStatus, JobType
from app.pipelines import CannotRead
from app.utils.logging import get_logger
from app.utils.storage import get_storage

if os.name == "nt":
    import msvcrt
else:
    import fcntl

logger = get_logger(__name__)

TASK_NAMES = {
    JobType.IMAGE: "app.workers.image_tasks.process_image_job",
    JobType.AUDIO: "app.workers.audio_tasks.process_audio_job",
}
PIPELINES = {
    JobType.IMAGE: ("app.pipelines.image_pipeline", "run_image_pipeline"),
    JobType.AUDIO: ("app.pipelines.audio_pipeline", "run_audio_pipeline"),
}

_inline_work = settings.LOCAL_STORAGE_PATH.resolve() / "work"  # pages being read by in-process jobs
WORK_PREFIX = "score_job_"

# One at a time: note recognition already uses every CPU core.
# shortcut: a restart fails unfinished jobs, use Celery when that matters.
_inline = ThreadPoolExecutor(max_workers=1, thread_name_prefix="job")


class JobCancelled(Exception):
    """The user cancelled the job while it was running."""


def dispatch(job: Job) -> None:
    """Queues a job. The Celery task id is the job id, so cancelling can find it."""
    job_id = str(job.id)
    if settings.JOB_RUNNER == "inline":
        _inline.submit(run_job, job_id)
        return

    from app.workers.celery_app import celery_app

    celery_app.send_task(TASK_NAMES[job.job_type], args=[job_id], task_id=job_id)


def revoke(job: Job) -> None:
    """Stops a job's Celery task. In-process jobs stop at their next progress update."""
    if settings.JOB_RUNNER == "celery":
        from app.workers.celery_app import celery_app

        celery_app.control.revoke(str(job.id), terminate=True)


def wait_until_idle() -> None:
    """Blocks until every in-process job queued so far has finished."""
    _inline.submit(lambda: None).result()


def claim_storage() -> Optional[IO]:
    """
    An open file that marks the storage folder as used by this server, or None when another server has it.
    A second server must not clean up, because the scans it finds are still running.
    The system gives the folder free when the file closes, also when the server is killed.
    """
    _inline_work.mkdir(parents=True, exist_ok=True)
    claim = open(_inline_work / "server.lock", "a")
    try:
        if os.name == "nt":
            msvcrt.locking(claim.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl.flock(claim, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        claim.close()
        logger.warning("Another server uses this storage folder, so interrupted scans are not cleaned up")
        return None
    return claim


async def fail_interrupted_jobs() -> None:
    """
    In-process jobs die with the server. Called on shutdown, so that a running job stops at its
    next progress update instead of keeping the process open, and on startup, in case the server was killed.
    """
    async with worker_session() as db:
        await db.execute(
            update(Job)
            .where(Job.status.in_((JobStatus.PENDING, JobStatus.QUEUED, JobStatus.PROCESSING)))
            .values(status=JobStatus.FAILED, error_message="The server restarted while this was running. Please upload it again.")
        )
        await db.commit()


def remove_interrupted_work() -> None:
    """Deletes the pages of jobs that were being read when the server was killed, and nothing else."""
    if _inline_work.resolve() != _inline_work:
        return  # a link to some other folder
    for folder in _inline_work.glob(WORK_PREFIX + "*"):
        shutil.rmtree(folder, ignore_errors=True)


def load_pipeline(job_type: JobType) -> Callable[..., Awaitable[dict]]:
    # Imported on use, so the API does not load OpenCV and librosa to serve a request.
    module, name = PIPELINES[job_type]
    return getattr(importlib.import_module(module), name)


def run_job(job_id: str) -> dict:
    return asyncio.run(_run_job(job_id))


async def _run_job(job_id: str) -> dict:
    started = time.monotonic()
    pdf_key, xml_key = f"outputs/{job_id}/score.pdf", f"outputs/{job_id}/score.musicxml"

    async with worker_session() as db:
        job = await db.get(Job, UUID(job_id))
        if not job or job.status not in (JobStatus.PENDING, JobStatus.QUEUED):
            logger.warning("Job skipped", job_id=job_id)
            return {"status": "skipped", "job_id": job_id}

        async def stop_if_cancelled() -> None:
            try:
                # The player can change the options, such as the composer, during the scan.
                await db.refresh(job, ["status", "options"])
            except InvalidRequestError:  # the row was deleted
                raise JobCancelled
            if job.status in (JobStatus.CANCELLED, JobStatus.FAILED):  # failed: the server was stopped
                raise JobCancelled

        async def save() -> None:
            try:
                await db.commit()
            except StaleDataError:  # the row was deleted a moment ago
                await db.rollback()
                raise JobCancelled

        async def discard() -> dict:
            for key in (pdf_key, xml_key):
                await get_storage().delete(key)
            logger.info("Job stopped after cancellation", job_id=job_id)
            return {"status": "cancelled", "job_id": job_id}

        async def report(step: str, progress: int, log: str = "") -> None:
            await stop_if_cancelled()
            job.current_step = step
            job.progress = progress
            # JSON columns are saved only when reassigned, not when changed in place.
            if step not in job.steps_completed:
                job.steps_completed = [*job.steps_completed, step]
            if log:
                job.logs = [*job.logs, log]
            await save()

        try:
            job.status = JobStatus.PROCESSING
            job.started_at = datetime.now(timezone.utc)
            job.progress = 5
            job.current_step = "Starting"
            job.steps_completed = ["queued"]
            await save()

            storage = get_storage()
            data = await storage.get(job.input_storage_key)
            if data is None:
                raise CannotRead("The uploaded file is no longer available. Please upload it again.")

            name = Path(job.original_filename)
            options = {**job.options}
            options["title"] = options.get("title") or name.stem.replace("_", " ")

            # A Celery worker shares its storage with others, so it uses the system's own folder.
            work = _inline_work if settings.JOB_RUNNER == "inline" else None
            if work:
                work.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(prefix=WORK_PREFIX, dir=work) as tmp:
                source = Path(tmp) / f"input{name.suffix.lower()}"
                source.write_bytes(data)
                pipeline = load_pipeline(job.job_type)
                result = await pipeline(
                    input_path=source,
                    work_dir=Path(tmp) / "work",
                    options=options,
                    progress_callback=report,
                )

            await stop_if_cancelled()
            await storage.put(pdf_key, result["pdf_bytes"], "application/pdf")
            await storage.put(xml_key, result["xml_bytes"], "application/vnd.recordare.musicxml+xml")
            await stop_if_cancelled()

            # The name printed on the page, kept where the player can change it.
            composer = ET.fromstring(result["xml_bytes"]).findtext("identification/creator[@type='composer']")
            if composer and not (job.options.get("composer") or "").strip():
                job.options = {**job.options, "composer": composer[:200]}

            job.output_pdf_storage_key = pdf_key
            job.output_xml_storage_key = xml_key
            job.output_pdf_size = len(result["pdf_bytes"])
            job.output_xml_size = len(result["xml_bytes"])
            job.page_count = result["page_count"]
            if job.job_type == JobType.IMAGE:
                job.omr_engine_used = result["engine"]
            else:
                job.audio_engine_used = result["engine"]
            job.steps_completed = [*job.steps_completed, "completed"]
            job.status = JobStatus.COMPLETED
            job.progress = 100
            job.current_step = "Completed"
        except JobCancelled:
            # The player may have cancelled or deleted the job while the files were being saved.
            return await discard()
        except (Exception, SystemExit) as exc:  # the page reader exits when it cannot install a package
            logger.exception("Job failed", job_id=job_id)
            try:
                await stop_if_cancelled()
            except JobCancelled:
                return await discard()
            job.status = JobStatus.FAILED
            # Other errors can hold server paths and commands, so those stay in the log.
            job.error_message = str(exc) if isinstance(exc, CannotRead) else (
                "Something went wrong while reading this file. Please try again."
            )

        job.completed_at = datetime.now(timezone.utc)
        job.duration_seconds = time.monotonic() - started
        try:
            await save()
        except JobCancelled:
            return await discard()
        return {"status": job.status.value, "job_id": job_id}
