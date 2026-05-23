"""MLX Whisper with model residency management (Mac Apple Silicon fallback)."""

from __future__ import annotations

import os
import tempfile
import wave
from typing import Optional

_model_name = os.environ.get("WHISPER_MODEL", "mlx-community/whisper-small-mlx")
_MODEL_KEY = f"mlx_whisper:{_model_name}"

# If residency is disabled, use simple singleton
_USE_RESIDENCY = os.environ.get("SPEECHOS_STT_USE_RESIDENCY", "1").lower() in (
    "1",
    "true",
    "yes",
)

# Simple singleton fallback (no residency)
_simple_model = None


def _load_simple():
    """Load MLX Whisper without residency management."""
    global _simple_model
    if _simple_model is None:
        import mlx_whisper

        print(f"Loading MLX Whisper: {_model_name}")
        _simple_model = mlx_whisper
    return _simple_model


def _load_with_residency():
    """Load MLX Whisper with residency management."""
    from stt.residency import get_residency_manager

    manager = get_residency_manager()

    def loader():
        import mlx_whisper

        print(f"Loading MLX Whisper: {_model_name}")
        return mlx_whisper

    return manager.get_or_load(_MODEL_KEY, loader)


def _load():
    """Load MLX Whisper using configured residency mode."""
    if _USE_RESIDENCY:
        return _load_with_residency()
    return _load_simple()


def transcribe_pcm(pcm_bytes: bytes, sample_rate: int = 16000) -> str:
    mlx = _load()
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        path = tmp.name
    try:
        with wave.open(path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(pcm_bytes)
        result = mlx.transcribe(path, path_or_hf_repo=_model_name)
        return (result.get("text") or "").strip()
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def available() -> bool:
    try:
        import mlx_whisper  # noqa: F401

        return True
    except ImportError:
        return False


def is_loaded() -> bool:
    """Check if the MLX Whisper model is currently loaded in memory."""
    if _USE_RESIDENCY:
        from stt.residency import get_residency_manager

        manager = get_residency_manager()
        return manager.is_loaded(_MODEL_KEY)
    return _simple_model is not None


def unload() -> bool:
    """Unload the MLX Whisper model from memory."""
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
