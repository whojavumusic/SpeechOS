"""Local Parakeet MLX STT backend for Apple Silicon."""

from __future__ import annotations

import os
import tempfile
import wave
from importlib.util import find_spec
from typing import Optional

_model = None
_model_name = os.environ.get(
    "PARAKEET_MLX_MODEL", "mlx-community/parakeet-tdt-0.6b-v3"
)


def _load():
    global _model
    if _model is None:
        from parakeet_mlx import from_pretrained

        print(f"Loading Parakeet MLX: {_model_name}")
        _model = from_pretrained(_model_name)
    return _model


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
