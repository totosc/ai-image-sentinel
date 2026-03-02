"""
AI captioning module — isolates all model interaction.

Strategy:
  1. If USE_MOCK_CAPTIONER=true  → always use mock (fast, no model download).
  2. On first call, try to load the HuggingFace BLIP model.
  3. If model load fails (OOM, missing deps, network error) → fall back to mock.
  4. If inference fails on a loaded model → fall back to mock for that call.

This guarantees the worker always produces *some* output, making the pipeline
robust against transient model issues.
"""
import logging
import os
import random
import time
from typing import Optional

from worker.config import MODEL_NAME, USE_MOCK_CAPTIONER

logger = logging.getLogger(__name__)

# Module-level singletons — loaded once per worker process.
_processor = None
_model = None
_model_loaded: bool = False   # True once a load attempt has been made
_use_mock: bool = USE_MOCK_CAPTIONER

# Plausible captions for the mock fallback
_MOCK_CAPTIONS = [
    "a person standing in a sunlit field",
    "a beautiful mountain landscape at dusk",
    "a cat sitting on a wooden windowsill",
    "a group of people gathered around a table",
    "a colourful sunset reflecting on calm water",
    "a dog running through a grassy park",
    "a city street at night with glowing lights",
    "a bowl of fresh fruit on a kitchen counter",
    "a child playing on a sandy beach",
    "a forest path covered in autumn leaves",
]


def _load_model() -> None:
    """Attempt to load the BLIP model. Sets _use_mock on failure."""
    global _processor, _model, _model_loaded, _use_mock

    if _use_mock:
        logger.info("Mock captioner mode — skipping model load.")
        _model_loaded = True
        return

    logger.info("Loading captioning model '%s' …", MODEL_NAME)
    try:
        import torch
        from transformers import BlipForConditionalGeneration, BlipProcessor

        _processor = BlipProcessor.from_pretrained(MODEL_NAME)
        _model = BlipForConditionalGeneration.from_pretrained(MODEL_NAME)

        # Prefer GPU if available; otherwise stay on CPU.
        device = "cuda" if torch.cuda.is_available() else "cpu"
        _model = _model.to(device)
        _model.eval()

        logger.info("Model loaded on device='%s'", device)
    except Exception as exc:
        logger.warning(
            "Could not load model '%s': %s — falling back to mock captioner.",
            MODEL_NAME,
            exc,
        )
        _processor = None
        _model = None
        _use_mock = True  # permanent fallback for this worker process

    _model_loaded = True


def _mock_caption(image_path: str) -> str:
    """Return a deterministic-ish mock caption with simulated latency."""
    # Seed from filename so the same image always gets the same mock caption.
    seed = sum(os.path.basename(image_path).encode())
    random.seed(seed)
    caption = random.choice(_MOCK_CAPTIONS)
    # Simulate realistic processing time (1–3 s)
    time.sleep(random.uniform(1.0, 3.0))
    logger.debug("Mock caption for '%s': %s", image_path, caption)
    return caption


def _run_inference(image_path: str) -> Optional[str]:
    """Run BLIP inference. Returns caption string or None on error."""
    try:
        import torch
        from PIL import Image

        image = Image.open(image_path).convert("RGB")
        inputs = _processor(images=image, return_tensors="pt")

        # Move inputs to the same device as the model
        device = next(_model.parameters()).device
        inputs = {k: v.to(device) for k, v in inputs.items()}

        with torch.no_grad():
            output_ids = _model.generate(
                **inputs,
                max_new_tokens=64,
                num_beams=4,
                early_stopping=True,
            )

        caption: str = _processor.decode(output_ids[0], skip_special_tokens=True)
        return caption.strip()
    except Exception as exc:
        logger.error("Model inference failed for '%s': %s", image_path, exc)
        return None


def generate_caption(image_path: str) -> str:
    """
    Public entry point — returns a caption string for the given image file.
    Always succeeds (falls back to mock on any error).
    """
    global _model_loaded

    if not _model_loaded:
        _load_model()

    if _use_mock or _model is None:
        return _mock_caption(image_path)

    caption = _run_inference(image_path)
    if caption is None:
        logger.warning("Inference returned None — using mock fallback.")
        return _mock_caption(image_path)

    return caption
