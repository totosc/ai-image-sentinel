"""
Pydantic I/O schemas for request/response validation.
All request/response DTOs live here — keeps main.py clean.
"""
from typing import Optional

from pydantic import BaseModel, Field


class UploadResponse(BaseModel):
    job_id: str = Field(..., description="Unique job identifier (UUID4)")
    message: str = Field(..., description="Human-readable status message")


class JobResponse(BaseModel):
    job_id: str
    status: str = Field(..., description="PENDING | PROCESSING | DONE | FAILED")
    filename: Optional[str] = None
    caption: Optional[str] = None
    error: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class HealthResponse(BaseModel):
    status: str
    redis: str
    version: str = "1.0.0"
    queue_depth: Optional[int] = None
