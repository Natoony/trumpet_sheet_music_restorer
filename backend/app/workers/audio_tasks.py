"""Celery tasks for audio processing."""

import asyncio
import time
from pathlib import Path
from uuid import UUID

from celery import shared_task
from sqlalchemy import select

from app.config import settings
from app.database import async_session_maker
from app.models.job import Job, JobStatus
from app.pipelines.audio_pipeline import run_audio_pipeline
from app.utils.logging import get_logger, setup_logging
from app.utils.storage import get_storage

setup_logging()
logger = get_logger(__name__)


@shared_task(bind=True, name="app.workers.audio_tasks.process_audio_job")
def process_audio_job(self, job_id: str) -> dict:
    """Process an audio job through the transcription pipeline."""
    return asyncio.run(_process_audio_job_async(job_id))


async def _process_audio_job_async(job_id: str) -> dict:
    job_uuid = UUID(job_id)
    start_time = time.time()

    async with async_session_maker() as db:
        job = await db.get(Job, job_uuid)
        if not job:
            logger.error("Job not found", job_id=job_id)
            return {"status": "error", "error": "Job not found"}

        try:
            # Update status
            job.status = JobStatus.PROCESSING
            job.started_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
            job.progress = 5
            job.current_step = "Downloading input file"
            job.steps_completed = ["queued"]
            await db.commit()

            # Download input file
            storage = get_storage()
            input_data = await storage.get(job.input_storage_key)
            if not input_data:
                raise FileNotFoundError(f"Input file not found in storage: {job.input_storage_key}")

            # Create temp directory for processing
            with tempfile.TemporaryDirectory(prefix=f"trumpet_audio_job_{job_id}_") as tmp_dir:
                tmp_path = Path(tmp_dir)
                input_path = tmp_path / job.original_filename
                input_path.write_bytes(input_data)

                # Progress callback
                async def update_progress(step: str, progress: int, log: str = ""):
                    job.current_step = step
                    job.progress = progress
                    if log:
                        job.logs.append(log)
                    await db.commit()

                await update_progress("Loading audio", 10, "Starting audio pipeline")

                # Run the audio pipeline
                result = await run_audio_pipeline(
                    input_path=input_path,
                    work_dir=tmp_path / "work",
                    options=job.options,
                    progress_callback=update_progress,
                )

                await update_progress("Saving output files", 95, "Uploading results")

                # Upload output files
                pdf_key = f"outputs/{job_id}/{job.original_filename.rsplit('.', 1)[0]}_trumpet_restored.pdf"
                xml_key = f"outputs/{job_id}/{job.original_filename.rsplit('.', 1)[0]}_trumpet.musicxml"

                await storage.put(pdf_key, result["pdf_bytes"], "application/pdf")
                await storage.put(xml_key, result["xml_bytes"], "application/vnd.recordare.musicxml+xml")

                # Update job with results
                job.status = JobStatus.COMPLETED
                job.progress = 100
                job.current_step = "Completed"
                job.steps_completed.append("completed")
                job.completed_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
                job.duration_seconds = time.time() - start_time
                job.output_pdf_storage_key = pdf_key
                job.output_xml_storage_key = xml_key
                job.output_pdf_size = len(result["pdf_bytes"])
                job.output_xml_size = len(result["xml_bytes"])
                job.page_count = result.get("page_count")
                job.audio_engine_used = result.get("engine")
                job.logs.extend(result.get("logs", []))

                await db.commit()

                logger.info("Audio job completed", job_id=job_id, duration=job.duration_seconds)
                return {"status": "success", "job_id": job_id}

        except Exception as e:
            logger.exception("Audio job failed", job_id=job_id, error=str(e))
            job.status = JobStatus.FAILED
            job.error_message = str(e)
            job.completed_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
            job.duration_seconds = time.time() - start_time
            await db.commit()
            return {"status": "error", "error": str(e)}


# Need to import tempfile
import tempfile