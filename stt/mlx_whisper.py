"""MLX Whisper singleton (Mac Apple Silicon fallback)."""

from __future__ import annotations

import os
import tempfile
import wave
from typing import Optional

_model = None
_model_name = os.environ.get("WHISPER_MODEL", "mlx-community/whisper-small-mlx")


def _load():
    global _model
    if _model is None:
        import mlx_whisper

        print(f"Loading MLX Whisper: {_model_name}")
        _model = mlx_whisper
    return _model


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
