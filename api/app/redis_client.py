"""
Thin Redis connection factory.
decode_responses=True keeps all values as Python strings (no manual .decode()).
"""
import logging

import redis

from app.config import get_settings

logger = logging.getLogger(__name__)


def get_redis_client() -> redis.Redis:
    """Return a Redis client connected to the configured URL."""
    settings = get_settings()
    client = redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=5,
        retry_on_timeout=True,
    )
    return client


def ping_redis() -> bool:
    """Health probe — returns True if Redis is reachable."""
    try:
        return get_redis_client().ping()
    except redis.RedisError as exc:
        logger.warning("Redis ping failed: %s", exc)
        return False
