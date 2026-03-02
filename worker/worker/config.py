"""
Worker-side configuration loaded from environment variables.
No pydantic dependency — keeps the worker image lean.
"""
import os

# Redis
REDIS_URL: str = os.getenv("REDIS_URL", "redis://redis:6379/0")
CELERY_BROKER_URL: str = os.getenv("CELERY_BROKER_URL", REDIS_URL)
CELERY_RESULT_BACKEND: str = os.getenv("CELERY_RESULT_BACKEND", REDIS_URL)

# Storage
UPLOAD_DIR: str = os.getenv("UPLOAD_DIR", "/app/uploads")

# AI model
MODEL_NAME: str = os.getenv("MODEL_NAME", "Salesforce/blip-image-captioning-base")
USE_MOCK_CAPTIONER: bool = os.getenv("USE_MOCK_CAPTIONER", "false").lower() == "true"

# Task timeouts (seconds)
TASK_SOFT_TIME_LIMIT: int = int(os.getenv("TASK_SOFT_TIME_LIMIT", "120"))
TASK_HARD_TIME_LIMIT: int = int(os.getenv("TASK_HARD_TIME_LIMIT", "150"))

# Retry policy
TASK_MAX_RETRIES: int = int(os.getenv("TASK_MAX_RETRIES", "3"))
TASK_RETRY_BACKOFF_BASE: int = int(os.getenv("TASK_RETRY_BACKOFF_BASE", "60"))  # seconds

# Redis job TTL
JOB_TTL_SECONDS: int = int(os.getenv("JOB_TTL_SECONDS", "86400"))  # 24 h
