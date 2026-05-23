"""Route utterances to fast rules or local agent planner."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Literal

from intent.rules import parse_intent

AGENT_ENABLED = os.environ.get("SPEECHOS_AGENT_ENABLED", "1").lower() in (
    "1",
    "true",
    "yes",
)

ECHO_OR_STATUS = re.compile(
    r"^(failed|error|unable|could not|couldn't|opening|closing|speechos)\b",
    re.IGNORECASE,
)

VAGUE_CUES = re.compile(
    r"\b(that|the one|something like|goes|with the|play|video|song|music|"
    r"listen to|watch|remember|find me|show me)\b",
    re.IGNORECASE,
)

QUESTION_CUES = re.compile(
    r"(\?$)|^(what|who|when|where|why|how|tell me|explain|define)\b|"
    r"^(is|are|was|were|do|does|did|should|can|could|would)\b",
    re.IGNORECASE,
)

RULE_PREFIXES = (
    "open ",
    "close ",
    "run ",
    "search for ",
    "search ",
    "look up ",
    "find ",
    "screenshot",
    "take screenshot",
    "volume",
    "set volume",
    "focus ",
    "show desktop",
    "hide app",
    "minimize",
    "maximize",
    "switch app",
    "list running apps",
    "list installed apps",
    "battery",
    "get battery",
    "get volume",
    "mute",
    "unmute",
    "read clipboard",
    "set clipboard ",
    "copy selected text",
    "open downloads",
    "open desktop",
    "reveal ",
    "find file ",
    "search files ",
    "maps ",
    "search maps ",
    "docs ",
    "search docs ",
    "play pause",
    "next track",
    "previous track",
    "volume up",
    "volume down",
)


@dataclass
class RouteResult:
    mode: Literal["rule", "agent", "unknown"]
    text: str
    reason: str = ""


def _rule_intent_known(text: str) -> bool:
    intent = parse_intent(text)
    return intent.get("action") != "unknown"


def _has_rule_prefix(text_lower: str) -> bool:
    if text_lower in ("screenshot", "take screenshot", "take a screenshot"):
        return True
    return any(text_lower.startswith(p) for p in RULE_PREFIXES) or bool(
        re.match(r"^(set )?volume (to )?\d+$", text_lower)
    )


def is_echo_or_status(text: str) -> bool:
    """TTS echo or system status — should not run agent or commands."""
    return bool(ECHO_OR_STATUS.search(text.strip()))


def route(text: str) -> RouteResult:
    raw = text.strip()
    if not raw:
        return RouteResult("unknown", raw, "empty")

    if is_echo_or_status(raw):
        return RouteResult("unknown", raw, "echo_or_status")

    text_lower = raw.lower()

    if not AGENT_ENABLED:
        return RouteResult("rule" if _rule_intent_known(raw) else "unknown", raw)

    rule_unknown = not _rule_intent_known(raw)
    word_count = len(raw.split())

    if _rule_intent_known(raw) and parse_intent(raw).get("action") == "screen_vision":
        return RouteResult("rule", raw, "screen_vision_fast_path")

    # Vague phrasing overrides shallow rule match (e.g. "open that video...")
    if VAGUE_CUES.search(raw) and (
        rule_unknown or re.search(r"\b(that|the)\b", text_lower)
    ):
        return RouteResult("agent", raw, "vague_cues")

    if _has_rule_prefix(text_lower) and _rule_intent_known(raw):
        return RouteResult("rule", raw, "explicit_prefix")

    if rule_unknown and QUESTION_CUES.search(raw):
        return RouteResult("agent", raw, "question_or_conversation")

    if rule_unknown and word_count >= 8 and VAGUE_CUES.search(raw):
        return RouteResult("agent", raw, "long_unknown")

    if _rule_intent_known(raw):
        return RouteResult("rule", raw, "rule_match")

    return RouteResult("unknown", raw, "no_match")
