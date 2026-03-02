"""
Celery task definitions for the worker service.

process_image:
    1. Pull job_id + file_path from the queue.
    2. Update Redis status → PROCESSING.
    3. Run AI captioning (BLIP or mock).
    4. Update Redis status → DONE or FAILED.
    5. Retry with exponential back-off on transient errors.
"""
import logging
import sys
from datetime import datetime, timezone

import redis
from celery.exceptions import SoftTimeLimitExceeded

from worker.captioner import generate_caption
from worker.celery_app import celery_app
from worker.config import (
    JOB_TTL_SECONDS,
    REDIS_URL,
    TASK_HARD_TIME_LIMIT,
    TASK_MAX_RETRIES,
    TASK_RETRY_BACKOFF_BASE,
    TASK_SOFT_TIME_LIMIT,
)

# ── Logging ────────────────────────────────────────────────────────────────────
logging.basicConfig(
    stream=sys.stdout,
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
)
logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


def _update_job(r: redis.Redis, job_id: str, **fields: str) -> None:
    """Partial-update a job hash and refresh its TTL."""
    key = f"job:{job_id}"
    r.hset(key, mapping={"updated_at": _now(), **fields})
    r.expire(key, JOB_TTL_SECONDS)


# Module-level connection pool — created once per worker process.
_redis_pool = redis.ConnectionPool.from_url(REDIS_URL, decode_responses=True)


def _get_redis() -> redis.Redis:
    return redis.Redis(connection_pool=_redis_pool)


# ── Task ───────────────────────────────────────────────────────────────────────

@celery_app.task(
    bind=True,
    name="worker.tasks.process_image",
    max_retries=TASK_MAX_RETRIES,
    soft_time_limit=TASK_SOFT_TIME_LIMIT,   # raises SoftTimeLimitExceeded → retry
    time_limit=TASK_HARD_TIME_LIMIT,         # kills the task process forcefully
    acks_late=True,
    reject_on_worker_lost=True,              # re-queue if worker crashes mid-task
)
def process_image(self, *, job_id: str, file_path: str) -> dict:
    """
    Core image-processing task.

    Retry policy: exponential back-off — attempt N waits
    TASK_RETRY_BACKOFF_BASE * 2^(N-1) seconds before retrying.
    e.g. with base=60: 60 s, 120 s, 240 s.
    """
    r = _get_redis()
    logger.info(
        "START  job_id=%s  attempt=%d/%d  file=%s",
        job_id,
        self.request.retries + 1,
        TASK_MAX_RETRIES + 1,
        file_path,
    )

    try:
        # ── 1. Mark as PROCESSING ──────────────────────────────────────────
        _update_job(r, job_id, status="PROCESSING")

        # ── 2. AI captioning ───────────────────────────────────────────────
        caption = generate_caption(file_path)

        # ── 3. Mark DONE ───────────────────────────────────────────────────
        _update_job(r, job_id, status="DONE", caption=caption, error="")
        logger.info("DONE   job_id=%s  caption='%s'", job_id, caption)
        return {"job_id": job_id, "status": "DONE", "caption": caption}

    except SoftTimeLimitExceeded:
        # Treat timeout as permanent failure — retrying a timed-out task would
        # just time out again. Mark FAILED and let Celery record the outcome.
        error_msg = f"SoftTimeLimitExceeded: task exceeded {TASK_SOFT_TIME_LIMIT}s"
        logger.error("TIMEOUT  job_id=%s  error=%s", job_id, error_msg)
        try:
            _update_job(r, job_id, status="FAILED", error=error_msg, caption="")
        except redis.RedisError:
            logger.error("Could not update job %s to FAILED after timeout", job_id)
        raise

    except Exception as exc:
        retry_count = self.request.retries
        logger.warning(
            "FAIL   job_id=%s  attempt=%d  error=%s",
            job_id,
            retry_count + 1,
            exc,
        )

        if retry_count < TASK_MAX_RETRIES:
            # Exponential back-off
            countdown = TASK_RETRY_BACKOFF_BASE * (2 ** retry_count)
            logger.info(
                "RETRY  job_id=%s  in=%ds  (attempt %d/%d)",
                job_id,
                countdown,
                retry_count + 2,
                TASK_MAX_RETRIES + 1,
            )
            _update_job(r, job_id, status="PROCESSING")   # still working
            raise self.retry(exc=exc, countdown=countdown)

        # Max retries exhausted → permanent failure
        error_msg = f"{type(exc).__name__}: {exc}"
        _update_job(r, job_id, status="FAILED", error=error_msg, caption="")
        logger.error("FAILED job_id=%s  error=%s", job_id, error_msg)
        raise
