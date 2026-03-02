# AI Image Sentinel

An async, AI-powered image captioning system built for production scale.

```
POST /upload → queue → Celery worker → BLIP model → Redis → GET /jobs/{id}
```

---

## Quick Start

```bash
# 1. Clone and configure
cp .env.example .env

# 2. Run everything
docker-compose up --build

# 3. Open frontend
open http://localhost:3000

# 4. Or call the API directly
curl -F "file=@photo.jpg" http://localhost:8000/upload
```

> **First run** will download the BLIP model (~1.5 GB) on first task execution.
> Set `USE_MOCK_CAPTIONER=true` in `.env` to skip the model and use instant mock captions.

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────────┐
│  Client (browser / curl)                                        │
└──────────────────────────┬──────────────────────────────────────┘
                           │ HTTP
                    ┌──────▼──────┐
                    │  web:3000   │  nginx static + reverse proxy
                    └──────┬──────┘
                           │ /api/* → http://api:8000/*
                    ┌──────▼──────┐
                    │  api:8000   │  FastAPI (2 uvicorn workers)
                    └──┬───────┬──┘
                       │       │
              writes   │       │  enqueues task
              to Redis │       │
                    ┌──▼───────▼──┐
                    │  redis:6379 │  Broker + Job Store + Result Backend
                    └──────┬──────┘
                           │  pulls task
                    ┌──────▼──────┐
                    │  worker     │  Celery (concurrency=2)
                    │             │  → BLIP captioner (or mock)
                    └─────────────┘
                           │
                  shared Docker volume
                  /app/uploads  (image files)
```

### Services

| Service  | Port | Role                                         |
| -------- | ---- | -------------------------------------------- |
| `web`    | 3000 | nginx — static frontend + API proxy          |
| `api`    | 8000 | FastAPI — upload, validation, job management |
| `worker` | —    | Celery — AI captioning                       |
| `redis`  | 6379 | Broker + job store + result backend          |

### Redis Job Schema

```
Key:  job:{job_id}
Type: Hash

Fields:
  status      PENDING | PROCESSING | DONE | FAILED
  filename    original client filename
  caption     AI caption (populated on DONE)
  error       error message (populated on FAILED)
  created_at  ISO-8601 UTC
  updated_at  ISO-8601 UTC

TTL: 24 h (auto-expired)
```

---

## API Reference

### POST /upload

Upload an image for captioning.

```bash
curl -X POST http://localhost:8000/upload \
  -F "file=@/path/to/image.jpg"
```

**Response 202:**

```json
{
  "job_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "message": "Job accepted and queued."
}
```

**Error codes:**

- `400` — empty file
- `413` — file exceeds 10 MB
- `415` — unsupported file type
- `429` — rate limit exceeded (10 uploads/minute per IP)

---

### GET /jobs/{job_id}

Poll job status. Call every 2–10 seconds until `status` is terminal.

```bash
curl http://localhost:8000/jobs/3fa85f64-5717-4562-b3fc-2c963f66afa6
```

**Response (in-progress):**

```json
{
  "job_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "status": "PROCESSING",
  "filename": "photo.jpg",
  "caption": null,
  "error": null,
  "created_at": "2024-01-15T10:00:00+00:00",
  "updated_at": "2024-01-15T10:00:01+00:00"
}
```

**Response (complete):**

```json
{
  "job_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "status": "DONE",
  "filename": "photo.jpg",
  "caption": "a dog running through a grassy park",
  "error": null,
  "created_at": "2024-01-15T10:00:00+00:00",
  "updated_at": "2024-01-15T10:00:04+00:00"
}
```

---

### GET /health

```bash
curl http://localhost:8000/health
```

```json
{ "status": "ok", "redis": "ok", "version": "1.0.0" }
```

---

## Configuration

All configuration is via environment variables. Copy `.env.example` to `.env`.

| Variable             | Default                                 | Description                         |
| -------------------- | --------------------------------------- | ----------------------------------- |
| `REDIS_URL`          | `redis://redis:6379/0`                  | Redis connection string             |
| `CELERY_BROKER_URL`  | same as REDIS_URL                       | Celery message broker               |
| `UPLOAD_DIR`         | `/app/uploads`                          | Shared file storage path            |
| `MAX_FILE_SIZE_MB`   | `10`                                    | Max upload size                     |
| `MODEL_NAME`         | `Salesforce/blip-image-captioning-base` | HuggingFace model ID                |
| `USE_MOCK_CAPTIONER` | `false`                                 | `true` = skip AI, use mock captions |
| `RATE_LIMIT_UPLOAD`  | `10/minute`                             | slowapi rate limit for POST /upload |
| `RATE_LIMIT_STATUS`  | `60/minute`                             | slowapi rate limit for GET /jobs/\* |
| `LOG_LEVEL`          | `INFO`                                  | Python logging level                |

---

## Error Handling Strategy

### API Layer

- **Input validation**: magic-byte file type detection (not spoofable Content-Type), size enforcement, empty file detection.
- **Structured errors**: every exception returns `{"detail": "..."}` with an appropriate HTTP status code.
- **Global handler**: uncaught exceptions return 500 without leaking stack traces.
- **Redis failures**: health endpoint reports degraded; uploads return 500 with a clear message.

### Worker Layer

- **Retry with exponential back-off**: 3 retries at 60 s / 120 s / 240 s intervals.
- **Soft + hard timeouts**: `SIGALRM` at 120 s (graceful), process kill at 150 s.
- **at-least-once delivery**: `acks_late=True` + `reject_on_worker_lost=True` — task is re-queued if the worker crashes mid-execution.
- **Captioner fallback**: model loading or inference failure silently falls back to mock output so the pipeline never stalls.
- **Memory safety**: `--max-tasks-per-child=50` recycles worker processes, preventing model-induced memory leaks.

---

## Development Tips

```bash
# Watch API logs only
docker-compose logs -f api

# Scale to 3 workers
docker-compose up --scale worker=3

# Open Redis CLI
docker-compose exec redis redis-cli

# Check a job directly
docker-compose exec redis redis-cli hgetall job:<job_id>

```

---

## Project Structure

```
ai-image-sentinel/
├── docker-compose.yml        # Orchestration — single command to run all services
├── .env.example              # Environment variable template
│
├── api/                      # FastAPI service
│   ├── Dockerfile
│   ├── requirements.txt
│   └── app/
│       ├── main.py           # Routes, middleware, rate limiting
│       ├── config.py         # Pydantic settings (env vars)
│       ├── redis_client.py   # Redis connection factory
│       ├── job_store.py      # Job CRUD on Redis hashes
│       ├── queue.py          # Celery task dispatcher
│       ├── schemas.py        # Pydantic I/O models
│       └── utils.py          # File validation, magic-byte detection
│
├── worker/                   # Celery worker service
│   ├── Dockerfile
│   ├── requirements.txt
│   └── worker/
│       ├── celery_app.py     # Celery instance + configuration
│       ├── tasks.py          # process_image task + retry logic
│       ├── captioner.py      # BLIP model wrapper + mock fallback
│       └── config.py         # Worker env-var config
│
└── web/                      # Static frontend (nginx)
    ├── Dockerfile
    ├── nginx.conf            # Static serve + /api/* reverse proxy
    └── index.html            # Vanilla JS upload UI + polling
```
