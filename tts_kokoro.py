"""Kokoro-82M TTS adapter with streaming playback support."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import threading
from typing import Any, Optional, Generator
import queue

_pipeline: Optional[Any] = None
_sample_rate = 24000
_STREAMING_ENABLED = os.environ.get("SPEECHOS_TTS_STREAMING", "1").lower() in (
    "1",
    "true",
    "yes",
)


def _load_pipeline():
    global _pipeline
    if _pipeline is None:
        try:
            from kokoro import KPipeline
        except Exception as e:
            raise RuntimeError(
                "Kokoro package not installed. Run scripts/install_kokoro.sh"
            ) from e

        lang = os.environ.get("KOKORO_LANG", "a")
        print(f"Loading Kokoro TTS: lang={lang}")
        _pipeline = KPipeline(lang_code=lang)
    return _pipeline


def _generate_audio_chunks(
    text: str, voice: str, speed: float
) -> Generator[Any, None, None]:
    """Generator that yields audio chunks from Kokoro pipeline."""
    pipeline = _load_pipeline()
    for _, _, audio in pipeline(text, voice=voice, speed=speed):
        yield audio


def _stream_audio_playback(audio_chunks: list, sample_rate: int) -> None:
    """Play audio chunks using PyAudio streaming for lower latency."""
    try:
        import pyaudio
        import numpy as np

        p = pyaudio.PyAudio()
        stream = p.open(
            format=pyaudio.paFloat32,
            channels=1,
            rate=sample_rate,
            output=True,
            frames_per_buffer=4096,
        )

        try:
            for chunk in audio_chunks:
                stream.write(chunk.astype(np.float32).tobytes())
        finally:
            stream.stop_stream()
            stream.close()
            p.terminate()
    except ImportError:
        # Fallback to file-based playback if PyAudio not available
        _fallback_file_playback(audio_chunks, sample_rate)


def _fallback_file_playback(audio_chunks: list, sample_rate: int) -> None:
    """Fallback: write to file and play with afplay/aplay."""
    try:
        import numpy as np
        import soundfile as sf
    except Exception:
        print("Kokoro audio dependencies missing for streaming")
        return

    out_fd, out_path = tempfile.mkstemp(suffix=".wav", prefix="speechos_kokoro_")
    os.close(out_fd)
    try:
        audio = np.concatenate(audio_chunks)
        sf.write(out_path, audio, sample_rate)

        if shutil.which("afplay"):
            subprocess.run(["afplay", out_path], check=False)
        elif shutil.which("aplay"):
            subprocess.run(["aplay", out_path], check=False)
        else:
            print(f"Kokoro TTS rendered audio at: {out_path}")
    finally:
        try:
            os.remove(out_path)
        except Exception:
            pass


def speak(text: str, streaming: Optional[bool] = None) -> None:
    """Speak text using Kokoro TTS.

    Args:
        text: Text to synthesize.
        streaming: If True, use streaming playback. If None, use SPEECHOS_TTS_STREAMING.
    """
    if streaming is None:
        streaming = _STREAMING_ENABLED

    voice = os.environ.get("KOKORO_VOICE", "af_heart")
    speed = float(os.environ.get("KOKORO_SPEED", "1.0"))

    try:
        import numpy as np
    except Exception as e:
        raise RuntimeError("Kokoro audio dependencies missing: numpy") from e

    # Generate all chunks first (Kokoro generates quickly)
    chunks = list(_generate_audio_chunks(text, voice, speed))

    if not chunks:
        return

    if streaming:
        # Use PyAudio streaming for lower latency
        _stream_audio_playback(chunks, _sample_rate)
    else:
        # Use file-based playback (original behavior)
        _fallback_file_playback(chunks, _sample_rate)


def prewarm() -> None:
    _load_pipeline()
