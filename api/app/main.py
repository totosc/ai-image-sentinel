"""
AI Image Sentinel — FastAPI entry point.

Endpoints:
    POST /upload          Upload image → enqueue processing → return job_id
    GET  /jobs/{job_id}   Poll job status and result
    GET  /health          Liveness + Redis connectivity probe
"""
import logging
import sys
import time
import uuid as uuid_mod
from contextlib import asynccontextmanager

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.config import get_settings
from app.job_store import JobStore
from app.queue import enqueue_image_processing
from app.redis_client import get_redis_client, ping_redis
from app.schemas import HealthResponse, JobResponse, UploadResponse
from app.utils import generate_job_id, validate_and_save_file

# ── Logging ───────────────────────────────────────────────────────────────────
settings = get_settings()
logging.basicConfig(
    stream=sys.stdout,
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
)
logger = logging.getLogger(__name__)

# ── Rate limiter ───────────────────────────────────────────────────────────────
limiter = Limiter(key_func=get_remote_address, default_limits=["200/minute"])


# ── Lifespan ───────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting AI Image Sentinel API (env=%s)", settings.app_env)
    if not ping_redis():
        logger.error("Redis is not reachable on startup — check REDIS_URL")
    yield
    logger.info("Shutting down AI Image Sentinel API")


# ── App factory ────────────────────────────────────────────────────────────────
app = FastAPI(
    title="AI Image Sentinel",
    description="Async AI-powered image captioning service",
    version="1.0.0",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_request_timing(request: Request, call_next):
    start = time.monotonic()
    response = await call_next(request)
    duration_ms = (time.monotonic() - start) * 1000
    logger.info(
        "REQUEST  %s %s  status=%d  %.1fms",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response


# ── Exception handlers ─────────────────────────────────────────────────────────
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    error_id = str(uuid_mod.uuid4())
    logger.exception(
        "Unhandled exception error_id=%s for %s %s",
        error_id, request.method, request.url,
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error.", "error_id": error_id},
    )


# ── Routes ─────────────────────────────────────────────────────────────────────

@app.get("/health", response_model=HealthResponse, tags=["ops"])
def health(request: Request):
    """Liveness + readiness probe."""
    redis_ok = ping_redis()
    queue_depth = None
    if redis_ok:
        try:
            queue_depth = get_redis_client().llen("celery")
        except Exception:
            pass
    return HealthResponse(
        status="ok" if redis_ok else "degraded",
        redis="ok" if redis_ok else "unreachable",
        queue_depth=queue_depth,
    )


@app.post("/upload", response_model=UploadResponse, status_code=202, tags=["jobs"])
@limiter.limit(settings.rate_limit_upload)
async def upload_image(request: Request, file: UploadFile = File(...)):
    """
    Accept an image file, validate it, persist it, and enqueue AI processing.

    Returns a job_id immediately — the client polls GET /jobs/{job_id} for results.
    """
    job_id = generate_job_id()

    # Validate type (magic bytes) + size, then write to shared volume
    file_path = await validate_and_save_file(file, job_id)

    # Create job record in Redis
    redis_client = get_redis_client()
    job_store = JobStore(redis_client)
    job_store.create_job(job_id, file.filename or "unknown")

    # Push task to Celery
    task_id = enqueue_image_processing(job_id, file_path)

    logger.info(
        "Accepted upload: job_id=%s task_id=%s file='%s'",
        job_id,
        task_id,
        file.filename,
    )
    return UploadResponse(job_id=job_id, message="Job accepted and queued.")


@app.get("/jobs/{job_id}", response_model=JobResponse, tags=["jobs"])
@limiter.limit(settings.rate_limit_status)
def get_job_status(request: Request, job_id: str):
    """
    Return current status and result of a processing job.

    Poll this endpoint until status is DONE or FAILED.
    Recommended polling interval: 2 s with exponential back-off.
    """
    try:
        uuid_mod.UUID(job_id, version=4)
    except ValueError:
        raise HTTPException(status_code=422, detail="Invalid job_id: must be a UUID4.")

    redis_client = get_redis_client()
    job_store = JobStore(redis_client)
    job = job_store.get_job(job_id)

    if job is None:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")

    return JobResponse(job_id=job_id, **job)
