"""Jarvis session state, wake/sleep phrases, and transcript normalization."""

from __future__ import annotations

import json
import re
import time
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional

_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "jarvis.json"
_config: Optional[Dict[str, Any]] = None


class SessionState(Enum):
    SLEEPING = "sleeping"
    ACTIVE = "active"


def load_config() -> Dict[str, Any]:
    global _config
    if _config is not None:
        return _config
    defaults = {
        "wake_phrases": ["jarvis"],
        "sleep_phrases": ["bye jarvis", "goodbye jarvis"],
        "session_timeout_sec": 120,
        "wake_models": ["hey_jarvis"],
        "wake_inference_framework": "tflite",
        "wake_threshold": 0.5,
        "wake_ack_phrase": "Yes?",
        "sleep_ack_phrase": "Goodbye.",
    }
    if _CONFIG_PATH.exists():
        with open(_CONFIG_PATH, encoding="utf-8") as f:
            loaded = json.load(f)
        defaults.update(loaded)
    _config = defaults
    return _config


def normalize_text(text: str) -> str:
    t = text.lower().strip()
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def strip_wake_prefix(text: str) -> str:
    """Remove leading 'jarvis' from STT (e.g. 'jarvis open safari')."""
    raw = text.strip()
    cfg = load_config()
    for phrase in cfg.get("wake_phrases", ["jarvis"]):
        pattern = re.compile(rf"^\s*{re.escape(phrase)}\s*[,]?\s*", re.IGNORECASE)
        raw = pattern.sub("", raw, count=1)
    return raw.strip()


def is_sleep_phrase(text: str) -> bool:
    norm = normalize_text(text)
    cfg = load_config()
    for phrase in cfg.get("sleep_phrases", []):
        p = normalize_text(phrase)
        if norm == p or norm.endswith(p) or p in norm:
            return True
    return False


def is_wake_in_transcript(text: str) -> bool:
    norm = normalize_text(text)
    cfg = load_config()
    for phrase in cfg.get("wake_phrases", ["jarvis"]):
        p = normalize_text(phrase)
        if norm == p or norm.startswith(p + " ") or p in norm.split():
            return True
    return False


class JarvisSession:
    def __init__(self) -> None:
        self.state = SessionState.SLEEPING
        self._activated_at: float = 0.0
        self._last_activity: float = 0.0
        self.history: List[Dict[str, Any]] = []

    def activate(self) -> None:
        self.state = SessionState.ACTIVE
        now = time.time()
        self._activated_at = now
        self._last_activity = now
        self.history = []

    def deactivate(self) -> None:
        self.state = SessionState.SLEEPING
        self.history = []

    def touch(self) -> None:
        self._last_activity = time.time()

    def is_timed_out(self) -> bool:
        if self.state != SessionState.ACTIVE:
            return False
        timeout = int(load_config().get("session_timeout_sec", 120))
        return (time.time() - self._last_activity) > timeout

    @property
    def is_active(self) -> bool:
        return self.state == SessionState.ACTIVE
