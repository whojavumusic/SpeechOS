"""Local Ollama vision support for screen understanding."""

from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import List

OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
VISION_MODEL = os.environ.get("SPEECHOS_VISION_MODEL", "qwen2.5vl:7b")
VISION_FALLBACK_MODEL = os.environ.get("SPEECHOS_VISION_FALLBACK_MODEL", "llava:7b")
SCREEN_FRAMES = int(os.environ.get("SPEECHOS_SCREEN_FRAMES", "3"))
SCREEN_CAPTURE_MS = int(os.environ.get("SPEECHOS_SCREEN_CAPTURE_MS", "1500"))
MAX_IMAGE_EDGE = int(os.environ.get("SPEECHOS_SCREEN_MAX_EDGE", "1280"))


def answer_screen(question: str, *, mode: str = "read", timeout: int = 60) -> str:
    start = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="speechos_screen_") as tmp_dir:
        frames = _capture_screen_burst(Path(tmp_dir))
        if not frames:
            raise RuntimeError("screen capture produced no frames")
        images = [_encode_image(path) for path in frames]
        capture_ms = round((time.perf_counter() - start) * 1000, 1)
        print(f"Vision capture metrics: frames={len(frames)} capture_ms={capture_ms}")
        answer = _ask_ollama(images, question, mode=mode, timeout=timeout)
        total_ms = round((time.perf_counter() - start) * 1000, 1)
        print(f"Vision metrics: total_ms={total_ms}")
        return answer


def prewarm(timeout: int = 10) -> None:
    if os.environ.get("SPEECHOS_PREWARM_VISION", "").lower() not in (
        "1",
        "true",
        "yes",
    ):
        return
    _ollama_chat(VISION_MODEL, [], "Reply with ok.", timeout=timeout)


def _capture_screen_burst(tmp_dir: Path) -> List[Path]:
    frame_count = max(1, SCREEN_FRAMES)
    interval = (max(0, SCREEN_CAPTURE_MS) / 1000.0) / frame_count
    frames: List[Path] = []
    for idx in range(frame_count):
        raw_path = tmp_dir / f"frame_{idx}.png"
        out_path = tmp_dir / f"frame_{idx}.jpg"
        subprocess.run(["screencapture", "-x", str(raw_path)], check=True, timeout=5)
        if shutil.which("sips"):
            subprocess.run(
                [
                    "sips",
                    "-s",
                    "format",
                    "jpeg",
                    "-Z",
                    str(MAX_IMAGE_EDGE),
                    str(raw_path),
                    "--out",
                    str(out_path),
                ],
                check=True,
                capture_output=True,
                timeout=5,
            )
        else:
            out_path = raw_path
        frames.append(out_path)
        if idx < frame_count - 1 and interval > 0:
            time.sleep(interval)
    return frames


def _encode_image(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode("ascii")


def _ask_ollama(
    images: List[str], question: str, *, mode: str, timeout: int
) -> str:
    prompt = _prompt(question, mode)
    errors = []
    for model in (VISION_MODEL, VISION_FALLBACK_MODEL):
        if not model:
            continue
        try:
            text = _ollama_chat(model, images, prompt, timeout=timeout)
            if text:
                return text
            errors.append(f"{model}: empty response")
        except Exception as e:
            errors.append(f"{model}: {e}")
    raise RuntimeError("; ".join(errors) or "Ollama vision unavailable")


def _ollama_chat(model: str, images: List[str], prompt: str, *, timeout: int) -> str:
    payload = {
        "model": model,
        "messages": [
            {
                "role": "user",
                "content": prompt,
                "images": images,
            }
        ],
        "stream": False,
    }
    req = urllib.request.Request(
        f"{OLLAMA_HOST}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.URLError as e:
        raise RuntimeError(f"Ollama unavailable: {e}") from e
    return (body.get("message", {}).get("content") or "").strip()


def _prompt(question: str, mode: str) -> str:
    task = {
        "read": "Read visible text and summarize what matters.",
        "describe": "Describe the visible screen.",
        "summarize": "Summarize the visible screen.",
        "extract_text": "Extract visible text from the screen.",
        "answer": "Answer the user's question using the screen.",
    }.get(mode, "Answer using the visible screen.")
    return (
        f"{task}\n"
        f"User question: {question}\n"
        "Answer concisely in one or two sentences. Do not mention internal steps."
    )
