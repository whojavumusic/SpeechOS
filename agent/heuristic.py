"""Rule-based fallback plans when Ollama is unavailable."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional


def try_heuristic_plan(user_text: str) -> Optional[Dict[str, Any]]:
    t = user_text.lower()
    steps: List[Dict[str, Any]] = []

    if re.search(r"\b(video|watch|youtube)\b", t) or "that video" in t:
        q = _extract_after_that(user_text) or user_text
        steps = [{"tool": "youtube_search", "args": {"query": q}}]
        return {"status": "plan", "steps": steps, "question": "", "summary": ""}

    if re.search(r"\b(song|music|play)\b", t) or "goes" in t:
        q = _extract_song_query(user_text) or user_text
        steps = [{"tool": "music_search", "args": {"query": q}}]
        return {"status": "plan", "steps": steps, "question": "", "summary": ""}

    if re.search(r"\b(search|find|look up)\b", t):
        steps = [{"tool": "web_search", "args": {"query": user_text}}]
        return {"status": "plan", "steps": steps, "question": "", "summary": ""}

    return None


def _extract_after_that(text: str) -> str:
    m = re.search(r"that\s+(.+)", text, re.IGNORECASE)
    return m.group(1).strip() if m else ""


def _extract_song_query(text: str) -> str:
    m = re.search(r"goes\s+(.+)", text, re.IGNORECASE)
    if m:
        return m.group(1).strip()
    m = re.search(r"play\s+(.+)", text, re.IGNORECASE)
    return m.group(1).strip() if m else ""
