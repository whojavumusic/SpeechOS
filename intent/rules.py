"""Rule-based intent parsing with app aliases."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict

from intent.normalize import normalize_open_target
from intent.schema import Command

_CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"
_ALIASES: Dict[str, str] | None = None


def _load_aliases() -> Dict[str, str]:
    global _ALIASES
    if _ALIASES is not None:
        return _ALIASES
    path = _CONFIG_DIR / "app_aliases.json"
    if path.exists():
        with open(path, encoding="utf-8") as f:
            _ALIASES = {k.lower(): v for k, v in json.load(f).items()}
    else:
        _ALIASES = {}
    return _ALIASES


def resolve_app_name(name: str) -> str:
    key = name.strip().lower()
    return _load_aliases().get(key, name.strip())


def parse_intent(text: str) -> Dict[str, Any]:
    cmd = _parse_command(text)
    return cmd.to_dict()


def _parse_command(text: str) -> Command:
    raw = text.strip()
    command_text = _strip_polite_command_prefix(raw)
    raw_for_target = command_text
    text_lower = command_text.lower()

    if command_text != raw:
        raw = command_text

    if _is_screen_vision_request(text_lower):
        return Command(
            "screen_vision",
            raw_for_target,
            raw_text=text.strip(),
        )

    if text_lower.startswith("open "):
        target = normalize_open_target(raw_for_target[5:])
        target = resolve_app_name(target)
        if not target:
            return Command("unknown", "", raw_text=text.strip())
        return Command("open_app", target, raw_text=text.strip())

    if text_lower.startswith("close "):
        target = normalize_open_target(raw_for_target[6:])
        target = resolve_app_name(target)
        if not target:
            return Command("unknown", "", raw_text=text.strip())
        return Command("close_app", target, raw_text=text.strip())

    if text_lower.startswith("focus "):
        target = normalize_open_target(raw_for_target[6:])
        target = resolve_app_name(target)
        return Command("focus_app", target, raw_text=text.strip())

    if text_lower.startswith("run "):
        shell_cmd = raw_for_target[4:].strip()
        if not shell_cmd:
            return Command("unknown", "", raw_text=text.strip())
        return Command("run_shell", shell_cmd, raw_text=text.strip())

    if text_lower in ("screenshot", "take screenshot", "take a screenshot"):
        return Command("screenshot", "", raw_text=text.strip())

    simple_actions = {
        "show desktop": "show_desktop",
        "hide app": "hide_app",
        "minimize window": "minimize_front_window",
        "minimize front window": "minimize_front_window",
        "maximize window": "maximize_front_window",
        "maximize front window": "maximize_front_window",
        "switch app": "switch_app",
        "list running apps": "list_running_apps",
        "list installed apps": "list_installed_apps",
        "battery": "get_battery",
        "battery status": "get_battery",
        "get battery": "get_battery",
        "get volume": "get_volume",
        "mute": "mute",
        "unmute": "unmute",
        "date": "get_datetime",
        "time": "get_datetime",
        "what time is it": "get_datetime",
        "wifi": "get_wifi",
        "wi-fi": "get_wifi",
        "read clipboard": "read_clipboard",
        "copy selected text": "copy_selected_text",
        "open downloads": "open_downloads",
        "open desktop": "open_desktop",
        "play pause": "media_play_pause",
        "pause": "media_play_pause",
        "play": "media_play_pause",
        "next track": "media_next",
        "previous track": "media_previous",
        "volume up": "volume_up",
        "volume down": "volume_down",
    }
    if text_lower in simple_actions:
        return Command(simple_actions[text_lower], "", raw_text=text.strip())

    vol_match = re.match(r"^(set )?volume (to )?(\d+)$", text_lower)
    if vol_match:
        return Command("set_volume", vol_match.group(3), raw_text=text.strip())

    for prefix, action in (
        ("set clipboard ", "set_clipboard"),
        ("paste ", "paste_text"),
        ("reveal ", "reveal_path"),
        ("find file ", "search_files"),
        ("search files ", "search_files"),
        ("maps ", "maps_search"),
        ("search maps ", "maps_search"),
        ("docs ", "docs_search"),
        ("search docs ", "docs_search"),
    ):
        if text_lower.startswith(prefix):
            target = raw_for_target[len(prefix) :].strip()
            if target:
                return Command(action, target, raw_text=text.strip())

    search_prefixes = ["search for ", "search ", "look up ", "find "]
    for prefix in search_prefixes:
        if text_lower.startswith(prefix):
            target = raw_for_target[len(prefix) :].strip()
            if not target:
                return Command("unknown", "", raw_text=text.strip())
            return Command("web_search", target, raw_text=text.strip())

    return Command("unknown", "", confidence=0.0, raw_text=text.strip())


def _is_screen_vision_request(text_lower: str) -> bool:
    patterns = (
        r"\bread\b.*\b(screen|display|monitor|this)\b",
        r"\bwhat'?s\b.*\b(on|written on)\b.*\b(screen|display|monitor)\b",
        r"\bwhat is\b.*\b(on|written on)\b.*\b(screen|display|monitor)\b",
        r"\bcan you see\b.*\b(this|screen|display)\b",
        r"\bsee\b.*\b(this|screen|display)\b",
        r"\bdescribe\b.*\b(screen|display|monitor)\b",
        r"\bsummarize\b.*\b(screen|display|monitor)\b",
        r"\bextract\b.*\btext\b.*\b(screen|display|monitor)\b",
    )
    return any(re.search(pattern, text_lower) for pattern in patterns)


def _strip_polite_command_prefix(text: str) -> str:
    stripped = text.strip()
    text_lower = stripped.lower()
    prefixes = (
        "please ",
        "can you ",
        "could you ",
        "would you ",
        "will you ",
        "jarvis ",
    )
    for prefix in prefixes:
        if text_lower.startswith(prefix):
            return stripped[len(prefix) :].strip()
    return stripped
