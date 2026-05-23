"""Preload STT backend at startup so first command is not delayed."""

from __future__ import annotations

import os
import struct
import tempfile
import wave

from stt.router import get_backend_name


def _silent_wav_bytes(duration_sec: float = 0.5, sample_rate: int = 16000) -> bytes:
    n_samples = int(sample_rate * duration_sec)
    return struct.pack(f"<{n_samples}h", *([0] * n_samples))


def preload_stt() -> None:
    """Load/download STT model once before the listen loop."""
    backend = get_backend_name()
    print(f"Preloading STT backend ({backend}, one-time)...")

    pcm = _silent_wav_bytes()

    if backend == "parakeet":
        try:
            from bridge import parakeet_ws

            parakeet_ws.transcribe_pcm(pcm)
            print("STT preload complete.")
        except Exception as e:
            print(f"Parakeet preload warning (will retry on first command): {e}")
        return

    if backend == "parakeet-mlx":
        try:
            from stt import parakeet_mlx

            parakeet_mlx._load()
            parakeet_mlx.transcribe_pcm(pcm)
            print("STT preload complete.")
        except Exception as e:
            print(f"Parakeet MLX preload warning (will retry on first command): {e}")
        return

    try:
        if backend == "mlx":
            from stt import mlx_whisper

            mlx_whisper._load()
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                path = tmp.name
            try:
                with wave.open(path, "wb") as wf:
                    wf.setnchannels(1)
                    wf.setsampwidth(2)
                    wf.setframerate(16000)
                    wf.writeframes(pcm)
                mlx_whisper.transcribe_pcm(pcm)
            finally:
                try:
                    os.unlink(path)
                except OSError:
                    pass
        elif backend == "faster":
            from stt import faster_whisper_stt

            faster_whisper_stt._get_model()
            faster_whisper_stt.transcribe_pcm(pcm)
        print("STT preload complete.")
    except Exception as e:
        print(f"STT preload warning (will retry on first command): {e}")
