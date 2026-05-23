"""Route PCM to Parakeet MLX/WebSocket, MLX Whisper, or faster-whisper."""

from __future__ import annotations

import os

from bridge import parakeet_ws

SAMPLE_RATE = 16000


def _normalize_backend(name: str) -> str:
    value = name.strip().lower().replace("_", "-")
    aliases = {
        "parakeetmlx": "parakeet-mlx",
        "parakeet-local": "parakeet-mlx",
        "parakeet-ws": "parakeet",
        "websocket": "parakeet",
        "faster-whisper": "faster",
    }
    return aliases.get(value, value)


def _explicit_backend() -> str:
    return _normalize_backend(os.environ.get("SPEECH_BACKEND", ""))


def _allow_fallback() -> bool:
    explicit = os.environ.get("SPEECHOS_STT_FALLBACK")
    if explicit is not None:
        return explicit.lower() in ("1", "true", "yes")
    return not bool(_explicit_backend())


def _resolve_backend() -> str:
    explicit = _explicit_backend()
    if explicit:
        return explicit
    if parakeet_ws.is_available():
        return "parakeet"
    from stt import parakeet_mlx

    if parakeet_mlx.available():
        return "parakeet-mlx"
    from stt import mlx_whisper

    if mlx_whisper.available():
        return "mlx"
    return "faster"


def get_backend_name() -> str:
    return _resolve_backend()


def transcribe_pcm(pcm_bytes: bytes, sample_rate: int = 16000) -> str:
    backend = _resolve_backend()
    if backend == "parakeet":
        try:
            text = parakeet_ws.transcribe_pcm(pcm_bytes, sample_rate)
            if text:
                return text
            print("Parakeet returned empty.")
        except Exception as e:
            print(f"Parakeet unavailable ({e}).")
        if not _allow_fallback():
            return ""

    if backend == "parakeet-mlx":
        try:
            from stt import parakeet_mlx

            return parakeet_mlx.transcribe_pcm(pcm_bytes, sample_rate)
        except Exception as e:
            print(f"Parakeet MLX unavailable ({e}).")
            if not _allow_fallback():
                return ""

    from stt import faster_whisper_stt, mlx_whisper

    if backend in ("mlx", "parakeet", "parakeet-mlx") and mlx_whisper.available():
        return mlx_whisper.transcribe_pcm(pcm_bytes, sample_rate)
    if faster_whisper_stt.available():
        return faster_whisper_stt.transcribe_pcm(pcm_bytes, sample_rate)

    # Legacy SpeechRecognition whisper tiny
    import io
    import speech_recognition as sr

    wav_io = io.BytesIO()
    import wave

    with wave.open(wav_io, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    wav_io.seek(0)
    recognizer = sr.Recognizer()
    audio = sr.AudioFile(wav_io)
    with audio as source:
        data = recognizer.record(source)
    return recognizer.recognize_whisper(data, model="tiny")
