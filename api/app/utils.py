"""
File validation and storage utilities.

Security notes:
  - Content type is validated via magic bytes (not the client-supplied
    Content-Type header, which can be spoofed).
  - Filenames are sanitised to prevent path traversal.
  - File size is checked before writing to disk.
"""
import logging
import os
import re
import uuid
from typing import Optional

from fastapi import HTTPException, UploadFile

from app.config import get_settings

logger = logging.getLogger(__name__)

# Magic-byte signatures for allowed image formats
_MAGIC: list[tuple[bytes, Optional[int], bytes, str]] = [
    # (prefix, webp_offset, webp_marker, mime)
    (b"\xff\xd8\xff", None, b"", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", None, b"", "image/png"),
    (b"GIF87a", None, b"", "image/gif"),
    (b"GIF89a", None, b"", "image/gif"),
    (b"RIFF", 8, b"WEBP", "image/webp"),
]


def generate_job_id() -> str:
    return str(uuid.uuid4())


def _detect_image_type(data: bytes) -> Optional[str]:
    """Detect MIME type from magic bytes; returns None for unknown formats."""
    for prefix, webp_offset, webp_marker, mime in _MAGIC:
        if data[: len(prefix)] == prefix:
            if webp_offset is not None:
                if data[webp_offset : webp_offset + len(webp_marker)] == webp_marker:
                    return mime
            else:
                return mime
    return None


def _secure_filename(filename: str) -> str:
    """Strip directory components and non-safe characters."""
    # Keep only the basename (prevent path traversal)
    name = os.path.basename(filename)
    # Replace whitespace
    name = name.replace(" ", "_")
    # Allow alphanumerics, underscore, hyphen, dot
    name = re.sub(r"[^\w.\-]", "", name)
    return name or "upload"


async def validate_and_save_file(file: UploadFile, job_id: str) -> str:
    """
    Validate file type (magic bytes) and size, then persist to the upload dir.
    Streams the upload in 64 KB chunks to avoid loading the entire file into RAM.
    Returns the absolute path of the saved file.
    Raises HTTPException on validation failure.
    """
    settings = get_settings()
    CHUNK_SIZE = 65_536  # 64 KB

    # ── Step 1: Read header for magic-byte detection (max 32 bytes needed) ──
    try:
        header: bytes = await file.read(32)
    except Exception as exc:
        logger.error("Failed to read uploaded file: %s", exc)
        raise HTTPException(status_code=400, detail="Could not read uploaded file.") from exc

    if not header:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    # ── Step 2: Validate type before touching disk ──────────────────────────
    detected_type = _detect_image_type(header)
    if detected_type is None or detected_type not in settings.allowed_content_types:
        raise HTTPException(
            status_code=415,
            detail=(
                f"Unsupported file type. Allowed types: "
                f"{', '.join(sorted(settings.allowed_content_types))}."
            ),
        )

    # ── Step 3: Build destination path ─────────────────────────────────────
    original_name = _secure_filename(file.filename or "image")
    ext = os.path.splitext(original_name)[1] or _ext_for_mime(detected_type)
    safe_name = f"{job_id}{ext}"
    os.makedirs(settings.upload_dir, exist_ok=True)
    dest_path = os.path.join(settings.upload_dir, safe_name)

    # ── Step 4: Stream remainder to disk, enforcing size limit ─────────────
    total_bytes = len(header)
    try:
        with open(dest_path, "wb") as fh:
            fh.write(header)
            while True:
                chunk: bytes = await file.read(CHUNK_SIZE)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > settings.max_file_size_bytes:
                    # Close before removing to avoid Windows file-lock issues.
                    fh.close()
                    try:
                        os.remove(dest_path)
                    except OSError:
                        pass
                    raise HTTPException(
                        status_code=413,
                        detail=(
                            f"File too large. Maximum allowed size is "
                            f"{settings.max_file_size_mb} MB."
                        ),
                    )
                fh.write(chunk)
    except HTTPException:
        raise
    except OSError as exc:
        logger.error("Failed to write file %s: %s", dest_path, exc)
        raise HTTPException(status_code=500, detail="Could not save uploaded file.") from exc

    logger.info("Saved upload: job=%s path=%s bytes=%d", job_id, dest_path, total_bytes)
    return dest_path


def _ext_for_mime(mime: str) -> str:
    return {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/gif": ".gif",
        "image/webp": ".webp",
    }.get(mime, ".bin")
