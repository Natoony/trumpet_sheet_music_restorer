"""Celery task for audio jobs."""

from celery import shared_task

from app.workers.runner import run_job


@shared_task(name="app.workers.audio_tasks.process_audio_job")
def process_audio_job(job_id: str) -> dict:
    return run_job(job_id)
