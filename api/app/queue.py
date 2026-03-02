"""
Celery task dispatcher for the API service.

The API only *sends* tasks — it does not define or run them.
Tasks are routed by name to the worker service.
"""
import logging
from functools import lru_cache

from celery import Celery

from app.config import get_settings

logger = logging.getLogger(__name__)

TASK_NAME = "worker.tasks.process_image"


@lru_cache(maxsize=1)
def _get_celery_app() -> Celery:
    settings = get_settings()
    app = Celery(
        broker=settings.celery_broker_url,
        backend=settings.celery_result_backend,
    )
    app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
    )
    return app


def enqueue_image_processing(job_id: str, file_path: str) -> str:
    """
    Push an image-processing task onto the Celery queue.
    Returns the Celery task ID (different from job_id).
    """
    app = _get_celery_app()
    result = app.send_task(
        TASK_NAME,
        kwargs={"job_id": job_id, "file_path": file_path},
    )
    logger.info("Enqueued task %s for job %s", result.id, job_id)
    return result.id
