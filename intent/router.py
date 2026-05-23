"""Route utterances to fast rules or local agent planner."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Dict, Literal, Optional

from intent.rules import parse_intent

AGENT_ENABLED = os.environ.get("SPEECHOS_AGENT_ENABLED", "1").lower() in (
    "1",
    "true",
    "yes",
)

# Pre-compiled regex patterns for performance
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

# Volume pattern compiled once
VOLUME_PATTERN = re.compile(r"^(set )?volume (to )?\d+$", re.IGNORECASE)

# That/the pattern compiled once
THAT_THE_PATTERN = re.compile(r"\b(that|the)\b", re.IGNORECASE)


class PrefixTrie:
    """Trie data structure for fast prefix matching of rule commands."""

    def __init__(self, prefixes: tuple[str, ...]):
        self._root: Dict[str, any] = {}
        self._exact_matches: set[str] = set()
        self._max_depth = 0

        for prefix in prefixes:
            self._insert(prefix)

    def _insert(self, prefix: str) -> None:
        """Insert a prefix into the trie."""
        node = self._root
        depth = 0
        for char in prefix:
            if char not in node:
                node[char] = {}
            node = node[char]
            depth += 1
        # Mark end of prefix with special key
        node["_END_"] = True
        self._max_depth = max(self._max_depth, depth)

    def has_prefix(self, text: str) -> bool:
        """Check if text starts with any prefix in the trie."""
        # First check exact matches (fast path for common commands)
        if text in self._exact_matches:
            return True

        # Then check trie
        node = self._root
        for i, char in enumerate(text):
            if "_END_" in node:
                return True
            if char not in node:
                return False
            node = node[char]

        # Check if we ended at a prefix boundary
        return "_END_" in node

    def add_exact_match(self, text: str) -> None:
        """Add an exact match (full command, not just prefix)."""
        self._exact_matches.add(text)


# Build the trie once at module load time
_RULE_PREFIXES_TRIE = PrefixTrie((
    "open ",
    "close ",
    "run ",
    "search for ",
    "search ",
    "look up ",
    "find ",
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
))

# Add exact matches for common commands
_RULE_PREFIXES_TRIE.add_exact_match("screenshot")
_RULE_PREFIXES_TRIE.add_exact_match("take screenshot")
_RULE_PREFIXES_TRIE.add_exact_match("take a screenshot")
_RULE_PREFIXES_TRIE.add_exact_match("volume")
_RULE_PREFIXES_TRIE.add_exact_match("set volume")


@dataclass
class RouteResult:
    mode: Literal["rule", "agent", "unknown"]
    text: str
    reason: str = ""


def _rule_intent_known(text: str) -> bool:
    intent = parse_intent(text)
    return intent.get("action") != "unknown"


def _has_rule_prefix(text_lower: str) -> bool:
    """Check if text matches any known rule prefix using optimized trie."""
    # Use trie for prefix matching (O(m) where m is text length)
    if _RULE_PREFIXES_TRIE.has_prefix(text_lower):
        return True

    # Special case for volume with number (e.g., "volume 50", "set volume to 80")
    return bool(VOLUME_PATTERN.match(text_lower))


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
        rule_unknown or bool(THAT_THE_PATTERN.search(text_lower))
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
