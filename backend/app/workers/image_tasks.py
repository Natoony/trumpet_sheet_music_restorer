"""Celery task for image jobs."""

from celery import shared_task

from app.workers.runner import run_job


@shared_task(name="app.workers.image_tasks.process_image_job")
def process_image_job(job_id: str) -> dict:
    return run_job(job_id)
