"""Listen loop: capture + STT with per-stage metrics."""

from __future__ import annotations

import time
from typing import Any, Dict, Optional

from audio.capture import capture_utterance
from stt.router import get_backend_name, transcribe_pcm
from tts import is_listen_blocked, speak

_last_metrics: Dict[str, Any] = {}


def get_last_metrics() -> Dict[str, Any]:
    return dict(_last_metrics)


def listen() -> str:
    global _last_metrics
    if is_listen_blocked():
        time.sleep(0.1)
        return ""

    t0 = time.perf_counter()

    captured = capture_utterance()
    capture_ms = (time.perf_counter() - t0) * 1000
    if captured is None:
        _last_metrics = {"capture_ms": capture_ms, "stt_ms": 0, "backend": None}
        return ""

    t_stt = time.perf_counter()
    backend = get_backend_name()
    try:
        text = transcribe_pcm(captured.pcm_bytes, captured.sample_rate)
    except Exception as e:
        print(f"STT error: {e}")
        speak("I am having trouble with the speech service.")
        _last_metrics = {
            "capture_ms": captured.capture_ms,
            "stt_ms": (time.perf_counter() - t_stt) * 1000,
            "backend": backend,
            "error": str(e),
        }
        return ""

    stt_ms = (time.perf_counter() - t_stt) * 1000
    _last_metrics = {
        "capture_ms": round(captured.capture_ms, 1),
        "stt_ms": round(stt_ms, 1),
        "backend": backend,
        "total_ms": round((time.perf_counter() - t0) * 1000, 1),
    }
    if text:
        print(f"You said ({backend}): '{text}'")
        print(f"Metrics: {_last_metrics}")
    return text.strip()
