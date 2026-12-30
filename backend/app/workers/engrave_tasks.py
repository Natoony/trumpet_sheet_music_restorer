"""Celery tasks for PDF engraving (standalone)."""

import asyncio
import time
from pathlib import Path
from uuid import UUID

from celery import shared_task
from sqlalchemy import select

from app.config import settings
from app.database import async_session_maker
from app.models.job import Job, JobStatus
from app.utils.logging import get_logger, setup_logging
from app.utils.storage import get_storage

setup_logging()
logger = get_logger(__name__)


@shared_task(bind=True, name="app.workers.engrave_tasks.engrave_pdf")
def engrave_pdf_task(self, job_id: str, xml_storage_key: str, output_filename: str) -> dict:
    """Engrave a MusicXML file to PDF using MuseScore."""
    return asyncio.run(_engrave_pdf_async(job_id, xml_storage_key, output_filename))


async def _engrave_pdf_async(job_id: str, xml_storage_key: str, output_filename: str) -> dict:
    import subprocess
    import tempfile
    import sys
    sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent))

    import restore_trumpet_score as rts

    start_time = time.time()
    job_uuid = UUID(job_id)

    async with async_session_maker() as db:
        job = await db.get(Job, job_uuid)
        if not job:
            return {"status": "error", "error": "Job not found"}

        try:
            job.status = JobStatus.PROCESSING
            job.progress = 50
            job.current_step = "Engraving PDF with MuseScore"
            await db.commit()

            storage = get_storage()
            xml_data = await storage.get(xml_storage_key)
            if not xml_data:
                raise FileNotFoundError(f"MusicXML not found: {xml_storage_key}")

            with tempfile.TemporaryDirectory(prefix=f"engrave_{job_id}_") as tmp_dir:
                tmp_path = Path(tmp_dir)
                xml_path = tmp_path / "score.musicxml"
                pdf_path = tmp_path / output_filename

                xml_path.write_bytes(xml_data)

                musescore_bin = rts.find_musescore_executable(settings.MUSESCORE_PATH)
                cmd = [musescore_bin, str(xml_path), "-o", str(pdf_path)]
                subprocess.run(cmd, check=True, timeout=settings.MUSESCORE_TIMEOUT_SECONDS)

                if not pdf_path.exists():
                    raise RuntimeError("MuseScore did not produce output PDF")

                pdf_bytes = pdf_path.read_bytes()
                pdf_key = f"outputs/{job_id}/{output_filename}"
                await storage.put(pdf_key, pdf_bytes, "application/pdf")

                job.output_pdf_storage_key = pdf_key
                job.output_pdf_size = len(pdf_bytes)
                job.status = JobStatus.COMPLETED
                job.progress = 100
                job.current_step = "Completed"
                job.completed_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
                job.duration_seconds = time.time() - start_time
                await db.commit()

                return {"status": "success", "pdf_key": pdf_key}

        except Exception as e:
            logger.exception("Engraving failed", job_id=job_id, error=str(e))
            job.status = JobStatus.FAILED
            job.error_message = str(e)
            job.completed_at = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
            await db.commit()
            return {"status": "error", "error": str(e)}