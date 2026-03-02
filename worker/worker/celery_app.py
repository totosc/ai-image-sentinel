"""
Celery application instance for the worker service.

Key settings:
    task_acks_late=True         task is acknowledged only after it completes,
                                guaranteeing at-least-once delivery on crash.
    worker_prefetch_multiplier=1 worker fetches one task at a time — prevents
                                 one slow task from starving others.
    task_track_started=True     STARTED state is tracked in backend.
"""
from celery import Celery

from worker.config import CELERY_BROKER_URL, CELERY_RESULT_BACKEND

celery_app = Celery(
    "sentinel_worker",
    broker=CELERY_BROKER_URL,
    backend=CELERY_RESULT_BACKEND,
    include=["worker.tasks"],
)

celery_app.conf.update(
    # Serialisation
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    # Time zone
    timezone="UTC",
    enable_utc=True,
    # Reliability
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_track_started=True,
    # Results
    result_expires=86_400,        # Celery result backend TTL: 24 h
    # Logging
    worker_hijack_root_logger=False,   # let our own logger config take effect
    worker_log_color=False,
)
