"""
Thin Redis connection factory.
decode_responses=True keeps all values as Python strings (no manual .decode()).
A module-level ConnectionPool is created once per process and reused across
all requests, preventing per-call TCP connection overhead.
"""
import logging

import redis

from app.config import get_settings

logger = logging.getLogger(__name__)


def _build_pool() -> redis.ConnectionPool:
    """Build the connection pool from settings (called once at import time)."""
    settings = get_settings()
    return redis.ConnectionPool.from_url(
        settings.redis_url,
        decode_responses=True,
        max_connections=10,
        socket_connect_timeout=5,
        socket_timeout=5,
        retry_on_timeout=True,
    )


_pool: redis.ConnectionPool = _build_pool()


def get_redis_client() -> redis.Redis:
    """Return a Redis client backed by the shared connection pool."""
    return redis.Redis(connection_pool=_pool)


def ping_redis() -> bool:
    """Health probe — returns True if Redis is reachable."""
    try:
        return get_redis_client().ping()
    except redis.RedisError as exc:
        logger.warning("Redis ping failed: %s", exc)
        return False
