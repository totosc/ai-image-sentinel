"""
Centralised configuration via environment variables.
All settings have safe defaults for local development.
"""
from functools import lru_cache
from typing import Any

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Redis / Broker
    redis_url: str = "redis://redis:6379/0"
    celery_broker_url: str = "redis://redis:6379/0"
    celery_result_backend: str = "redis://redis:6379/0"

    # Storage
    upload_dir: str = "/app/uploads"
    max_file_size_mb: int = 10

    # Rate limiting (slowapi syntax: "N/period")
    rate_limit_upload: str = "10/minute"
    rate_limit_status: str = "60/minute"

    # CORS — set CORS_ORIGINS="http://a.com,http://b.com" in .env for production
    cors_origins: list[str] = ["*"]

    # Logging
    log_level: str = "INFO"
    app_env: str = "production"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, v: Any) -> list[str]:
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",") if origin.strip()]
        return v

    @property
    def max_file_size_bytes(self) -> int:
        return self.max_file_size_mb * 1024 * 1024

    @property
    def allowed_content_types(self) -> frozenset[str]:
        return frozenset({"image/jpeg", "image/png", "image/gif", "image/webp"})


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings singleton."""
    return Settings()
