"""faster-whisper singleton (Mac CPU fallback)."""

from __future__ import annotations

import os
import tempfile
import wave

_model = None
_model_size = os.environ.get("WHISPER_MODEL", "base.en")


def _get_model():
    global _model
    if _model is None:
        from faster_whisper import WhisperModel

        print(f"Loading faster-whisper: {_model_size}")
        _model = WhisperModel(_model_size, device="cpu", compute_type="int8")
    return _model


def transcribe_pcm(pcm_bytes: bytes, sample_rate: int = 16000) -> str:
    model = _get_model()
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        path = tmp.name
    try:
        with wave.open(path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(pcm_bytes)
        segments, _ = model.transcribe(path, beam_size=1)
        return " ".join(s.text.strip() for s in segments).strip()
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass


def available() -> bool:
    try:
        from faster_whisper import WhisperModel  # noqa: F401

        return True
    except ImportError:
        return False
