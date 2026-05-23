"""Local Parakeet MLX STT backend with residency management for Apple Silicon."""

from __future__ import annotations

import os
import tempfile
import wave
from importlib.util import find_spec
from typing import Optional

_model_name = os.environ.get(
    "PARAKEET_MLX_MODEL", "mlx-community/parakeet-tdt-0.6b-v3"
)
_MODEL_KEY = f"parakeet_mlx:{_model_name}"

# If residency is disabled, use simple singleton
_USE_RESIDENCY = os.environ.get("SPEECHOS_STT_USE_RESIDENCY", "1").lower() in (
    "1",
    "true",
    "yes",
)

# Simple singleton fallback (no residency)
_simple_model = None


def _load_simple():
    """Load Parakeet MLX without residency management."""
    global _simple_model
    if _simple_model is None:
        from parakeet_mlx import from_pretrained

        print(f"Loading Parakeet MLX: {_model_name}")
        _simple_model = from_pretrained(_model_name)
    return _simple_model


def _load_with_residency():
    """Load Parakeet MLX with residency management."""
    from stt.residency import get_residency_manager

    manager = get_residency_manager()

    def loader():
        from parakeet_mlx import from_pretrained

        print(f"Loading Parakeet MLX: {_model_name}")
        return from_pretrained(_model_name)

    return manager.get_or_load(_MODEL_KEY, loader)


def _load():
    """Load Parakeet MLX using configured residency mode."""
    if _USE_RESIDENCY:
        return _load_with_residency()
    return _load_simple()


def transcribe_pcm(pcm_bytes: bytes, sample_rate: int = 16000) -> str:
    model = _load()
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        path = tmp.name
    try:
        with wave.open(path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(pcm_bytes)
        result = model.transcribe(path)
        return _result_text(result)
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def _result_text(result: object) -> str:
    text: Optional[str]
    if isinstance(result, dict):
        text = result.get("text")
    else:
        text = getattr(result, "text", None)
    return (text or "").strip()


def available() -> bool:
    return find_spec("parakeet_mlx") is not None


def is_loaded() -> bool:
    """Check if the Parakeet MLX model is currently loaded in memory."""
    if _USE_RESIDENCY:
        from stt.residency import get_residency_manager

        manager = get_residency_manager()
        return manager.is_loaded(_MODEL_KEY)
    return _simple_model is not None


def unload() -> bool:
    """Unload the Parakeet MLX model from memory."""
    if _USE_RESIDENCY:
        from stt.residency import get_residency_manager

        manager = get_residency_manager()
        return manager.unload(_MODEL_KEY)
    else:
        global _simple_model
        if _simple_model is not None:
            _simple_model = None
            return True
        return False
