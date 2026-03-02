"""
Thin data-access layer for job records stored in Redis hashes.

Key schema:
    job:{job_id}  →  hash with fields:
        status      PENDING | PROCESSING | DONE | FAILED
        filename    original filename supplied by the client
        caption     AI-generated caption (set on DONE)
        error       error message (set on FAILED)
        created_at  ISO-8601 UTC timestamp
        updated_at  ISO-8601 UTC timestamp
"""
import logging
import time
from datetime import datetime, timezone
from typing import Any, Callable, Optional

import redis

logger = logging.getLogger(__name__)


def _with_retry(fn: Callable, max_attempts: int = 3, base_delay: float = 0.1) -> Any:
    """
    Call fn(); retry up to max_attempts times on redis.RedisError.
    Delays between attempts: base_delay, base_delay*2 (exponential backoff).
    Re-raises the last exception if all attempts fail.
    """
    last_exc: redis.RedisError
    for attempt in range(max_attempts):
        try:
            return fn()
        except redis.RedisError as exc:
            last_exc = exc
            if attempt < max_attempts - 1:
                delay = base_delay * (2 ** attempt)
                logger.warning(
                    "Redis error (attempt %d/%d), retrying in %.2fs: %s",
                    attempt + 1, max_attempts, delay, exc,
                )
                time.sleep(delay)
    raise last_exc

# Jobs expire after 24 h to prevent unbounded Redis growth.
JOB_TTL_SECONDS = 86_400
JOB_KEY_PREFIX = "job:"


def _now() -> str:
    return datetime.now(tz=timezone.utc).isoformat()


def _key(job_id: str) -> str:
    return f"{JOB_KEY_PREFIX}{job_id}"


class JobStore:
    def __init__(self, redis_client: redis.Redis) -> None:
        self.r = redis_client

    # ── write ──────────────────────────────────────────────────────────────

    def create_job(self, job_id: str, filename: str) -> dict[str, Any]:
        """Persist a new job with PENDING status and return its record."""
        now = _now()
        record: dict[str, str] = {
            "status": "PENDING",
            "filename": filename,
            "caption": "",
            "error": "",
            "created_at": now,
            "updated_at": now,
        }
        key = _key(job_id)
        def _write_create():
            self.r.hset(key, mapping=record)
            self.r.expire(key, JOB_TTL_SECONDS)
        _with_retry(_write_create)
        logger.debug("Created job %s for file '%s'", job_id, filename)
        return record

    def update_job(self, job_id: str, **fields: str) -> None:
        """Partial update — only provided fields + updated_at are written."""
        fields["updated_at"] = _now()
        key = _key(job_id)
        def _write_update():
            self.r.hset(key, mapping=fields)
            # Refresh TTL on every update so active jobs don't expire mid-flight.
            self.r.expire(key, JOB_TTL_SECONDS)
        _with_retry(_write_update)

    # ── read ───────────────────────────────────────────────────────────────

    def get_job(self, job_id: str) -> Optional[dict[str, Any]]:
        """Return job record dict or None if not found."""
        data: dict[str, str] = self.r.hgetall(_key(job_id))
        if not data:
            return None
        # Convert empty strings back to None for optional fields
        return {k: (v if v != "" else None) for k, v in data.items()}

    def job_exists(self, job_id: str) -> bool:
        return bool(self.r.exists(_key(job_id)))
