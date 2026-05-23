"""Kokoro-82M TTS adapter."""
from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from typing import Any, Optional

_pipeline: Optional[Any] = None
_sample_rate = 24000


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


def speak(text: str) -> None:
    pipeline = _load_pipeline()
    voice = os.environ.get("KOKORO_VOICE", "af_heart")
    speed = float(os.environ.get("KOKORO_SPEED", "1.0"))

    try:
        import numpy as np
        import soundfile as sf
    except Exception as e:
        raise RuntimeError("Kokoro audio dependencies missing: numpy, soundfile") from e

    out_fd, out_path = tempfile.mkstemp(suffix=".wav", prefix="speechos_kokoro_")
    os.close(out_fd)
    try:
        chunks = []
        for _, _, audio in pipeline(text, voice=voice, speed=speed):
            chunks.append(audio)

        if not chunks:
            return

        audio = np.concatenate(chunks)
        sf.write(out_path, audio, _sample_rate)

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


def prewarm() -> None:
    _load_pipeline()
