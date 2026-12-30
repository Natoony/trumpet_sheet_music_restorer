"""Celery application configuration."""

from celery import Celery
from celery.signals import task_failure, task_success, worker_ready

from app.config import settings
from app.utils.logging import get_logger, setup_logging

setup_logging()
logger = get_logger(__name__)

celery_app = Celery(
    "trumpet_restorer",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=[
        "app.workers.image_tasks",
        "app.workers.audio_tasks",
        "app.workers.engrave_tasks",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=settings.CELERY_TASK_TRACK_STARTED,
    task_time_limit=settings.CELERY_TASK_TIME_LIMIT,
    task_soft_time_limit=settings.CELERY_TASK_TIME_LIMIT - 60,
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=10,
    result_expires=86400,  # 24 hours
    task_routes={
        "app.workers.image_tasks.*": {"queue": "image_processing"},
        "app.workers.audio_tasks.*": {"queue": "audio_processing"},
        "app.workers.engrave_tasks.*": {"queue": "engraving"},
        "app.workers.image_tasks.process_image_job": {"queue": "processing"},
        "app.workers.audio_tasks.process_audio_job": {"queue": "processing"},
    },
    beat_schedule={},
)


@worker_ready.connect
def on_worker_ready(**kwargs):
    logger.info("Celery worker ready")


@task_success.connect
def on_task_success(sender=None, result=None, **kwargs):
    logger.info("Task succeeded", task_name=sender.name, task_id=sender.request.id)


@task_failure.connect
def on_task_failure(sender=None, exception=None, traceback=None, **kwargs):
    logger.error(
        "Task failed",
        task_name=sender.name,
        task_id=sender.request.id,
        exception=str(exception),
        traceback=traceback,
    )


if __name__ == "__main__":
    celery_app.start()