FROM python:3.11-slim

LABEL maintainer="ai-image-sentinel"
LABEL description="Celery worker for async AI image captioning"

# Build tools for native extensions (e.g. Pillow, tokenizers)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# ── Install PyTorch CPU-only first (smaller image, ~700 MB vs ~2.5 GB GPU) ──
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir \
       torch==2.2.0 torchvision==0.17.0 \
       --index-url https://download.pytorch.org/whl/cpu

# ── Remaining Python deps ─────────────────────────────────────────────────────
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# ── Application source ────────────────────────────────────────────────────────
COPY worker/ ./worker/

# Shared upload directory (must match API service volume mount)
RUN mkdir -p /app/uploads

# Non-root user
RUN useradd --create-home --shell /bin/bash celeryuser \
    && chown -R celeryuser:celeryuser /app
USER celeryuser

# Worker options:
#   --concurrency   parallel tasks per worker process (tune to CPU cores)
#   --loglevel      structured log level
#   --max-tasks-per-child   recycle worker after N tasks (prevents memory leaks)
CMD ["celery", \
     "-A", "worker.celery_app", \
     "worker", \
     "--loglevel=info", \
     "--concurrency=2", \
     "--max-tasks-per-child=50"]
