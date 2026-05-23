"""Normalize STT targets for open/close commands.

This module delegates alias loading to config.aliases so other modules can reuse
the same alias map (app discovery, executors).
"""

from __future__ import annotations

import re
from typing import Dict

from config.aliases import load_aliases

_FILLER_SUFFIXES = re.compile(
    r"\b(for me|for you|please|thanks|thank you|now|jarvis|right now)\b\.?$",
    re.IGNORECASE,
)
_TRAILING_PUNCT = re.compile(r"[.!?,;:]+$")


def normalize_open_target(target: str) -> str:
    """Strip fillers and punctuation; resolve first token against app aliases.

    Returns the full cleaned phrase when no alias matches (fixes truncation bug).
    """
    t = target.strip()
    t = _TRAILING_PUNCT.sub("", t).strip()
    t = _FILLER_SUFFIXES.sub("", t).strip()
    t = _TRAILING_PUNCT.sub("", t).strip()
    if not t:
        return ""

    aliases = load_aliases()
    lower = t.lower()
    # Exact alias on full phrase
    if lower in aliases:
        return aliases[lower]

    # Alias on first token (legacy shortcuts)
    first = t.split()[0] if t.split() else t
    first_lower = first.lower().rstrip(".,!?")
    if first_lower in aliases:
        return aliases[first_lower]

    # Return full cleaned phrase (do not truncate to first token)
    return t
