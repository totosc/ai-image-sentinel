FROM python:3.11-slim

# Metadata
LABEL maintainer="ai-image-sentinel"
LABEL description="FastAPI service for async image processing"

# curl is used by both the HEALTHCHECK directive and docker-compose healthcheck.
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies first (layer-cached when requirements.txt unchanged).
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# Copy application source
COPY app/ ./app/

# Non-root user for security; create upload directory in the same layer.
RUN useradd --create-home --shell /bin/bash appuser \
    && mkdir -p /app/uploads \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

# Health check: call the /health endpoint directly in the container.
HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# UVICORN_WORKERS: number of uvicorn processes (default: 2).
# Tune to (2 * CPU cores + 1) for CPU-bound workloads.
CMD ["sh", "-c", \
     "uvicorn app.main:app \
      --host 0.0.0.0 \
      --port 8000 \
      --workers ${UVICORN_WORKERS:-2} \
      --log-level info \
      --access-log"]
