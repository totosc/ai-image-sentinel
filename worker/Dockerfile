# ── Stage 1: builder ─────────────────────────────────────────────────────────
# Installs build tools and compiles native extensions.
# gcc/g++ are NOT carried into the runtime image.
FROM python:3.11-slim AS builder

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

# Isolated venv keeps the runtime copy clean and self-contained.
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

RUN pip install --no-cache-dir --upgrade pip

# Install PyTorch CPU-only first (~700 MB vs ~2.5 GB GPU build).
RUN pip install --no-cache-dir \
    torch==2.2.0 torchvision==0.17.0 \
    --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt


# ── Stage 2: runtime ──────────────────────────────────────────────────────────
# Slim image with only runtime libs — no compiler, no build headers.
FROM python:3.11-slim

LABEL maintainer="ai-image-sentinel"
LABEL description="Celery worker for async AI image captioning"

# Runtime libs required by Pillow (libGL) and glib (libglib).
# These are runtime dependencies, NOT build tools.
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Copy the compiled venv from builder (no gcc/g++ included).
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

WORKDIR /app

# Application source
COPY worker/ ./worker/

# Shared upload directory (must match API service volume mount)
RUN mkdir -p /app/uploads

# Non-root user
RUN useradd --create-home --shell /bin/bash celeryuser \
    && chown -R celeryuser:celeryuser /app
USER celeryuser

# Health check: verify the worker process is alive and connected to Redis.
# --start-period=120s accounts for initial model download on first run.
HEALTHCHECK --interval=30s --timeout=10s --start-period=120s --retries=3 \
    CMD celery -A worker.celery_app inspect ping || exit 1

# Worker options:
#   WORKER_CONCURRENCY        parallel tasks per worker (default: 2, tune to CPU cores)
#   WORKER_MAX_TASKS_PER_CHILD recycle worker after N tasks (prevents memory leaks)
CMD ["sh", "-c", \
     "celery -A worker.celery_app worker \
      --loglevel=info \
      --concurrency=${WORKER_CONCURRENCY:-2} \
      --max-tasks-per-child=${WORKER_MAX_TASKS_PER_CHILD:-50}"]
