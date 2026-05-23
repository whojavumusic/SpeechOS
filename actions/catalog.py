"""Central safe action catalog for SpeechOS."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List


@dataclass(frozen=True)
class ActionSpec:
    name: str
    description: str
    args: Dict[str, str] = field(default_factory=dict)
    aliases: tuple[str, ...] = ()
    safety: str = "safe"  # "safe", "confirm", "restricted"
    planner_visible: bool = True
    mcp_visible: bool = True
    timeout_sec: int = 5
    executor: str | None = None
    requires_confirmation: bool = False  # Voice confirmation before execution
    confirmation_message: str = ""  # Custom message for confirmation prompt

    def tool_schema(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "args": dict(self.args),
        }


_ACTIONS: tuple[ActionSpec, ...] = (
    ActionSpec(
        "open_app",
        "Open or focus a macOS application by name",
        {"name": "string"},
        aliases=("open", "launch_app", "focus_app"),
        timeout_sec=10,
    ),
    ActionSpec(
        "close_app",
        "Quit a macOS application by name",
        {"name": "string"},
        aliases=("quit_app",),
        requires_confirmation=True,
        confirmation_message="Are you sure you want to close {target}?",
    ),
    ActionSpec(
        "focus_app",
        "Bring a running macOS application to the foreground",
        {"name": "string"},
        aliases=("activate_app",),
    ),
    ActionSpec(
        "list_running_apps",
        "List currently running visible macOS applications",
        {},
    ),
    ActionSpec(
        "list_installed_apps",
        "List installed macOS applications",
        {},
        planner_visible=False,
    ),
    ActionSpec(
        "web_search",
        "Search Google in the default browser",
        {"query": "string"},
        aliases=("search_web", "search"),
        timeout_sec=10,
    ),
    ActionSpec(
        "youtube_search",
        "Open YouTube search results for a query",
        {"query": "string"},
        timeout_sec=10,
    ),
    ActionSpec(
        "music_search",
        "Open Apple Music search for a song, album, or artist",
        {"query": "string"},
        timeout_sec=10,
    ),
    ActionSpec(
        "maps_search",
        "Open Apple Maps search for a place or address",
        {"query": "string"},
        timeout_sec=10,
    ),
    ActionSpec(
        "docs_search",
        "Search documentation or technical references in the browser",
        {"query": "string"},
        timeout_sec=10,
    ),
    ActionSpec(
        "open_url",
        "Open a URL in the default browser",
        {"url": "string"},
        timeout_sec=10,
    ),
    ActionSpec("show_desktop", "Show the macOS desktop", {}),
    ActionSpec("hide_app", "Hide a macOS application by name", {"name": "string"}),
    ActionSpec("minimize_front_window", "Minimize the front window", {}),
    ActionSpec("maximize_front_window", "Zoom or maximize the front window", {}),
    ActionSpec("switch_app", "Switch to the next application", {}),
    ActionSpec(
        "screenshot",
        "Take a screenshot and save it to the Desktop",
        {},
        aliases=("take_screenshot",),
    ),
    ActionSpec("get_battery", "Report the current battery status", {}),
    ActionSpec("get_volume", "Report current output volume", {}),
    ActionSpec("set_volume", "Set output volume from 0 to 100", {"level": "number"}),
    ActionSpec("mute", "Mute system output audio", {}),
    ActionSpec("unmute", "Unmute system output audio", {}),
    ActionSpec("get_datetime", "Report the current date and time", {}),
    ActionSpec("get_wifi", "Report the current Wi-Fi network name", {}),
    ActionSpec("read_clipboard", "Read text from the clipboard", {}),
    ActionSpec("set_clipboard", "Set clipboard text", {"text": "string"}),
    ActionSpec("paste_text", "Paste text into the active app", {"text": "string"}),
    ActionSpec("copy_selected_text", "Copy selected text and return it", {}),
    ActionSpec("open_downloads", "Open the Downloads folder", {}, timeout_sec=10),
    ActionSpec("open_desktop", "Open the Desktop folder", {}, timeout_sec=10),
    ActionSpec(
        "reveal_path",
        "Reveal a file or folder path in Finder",
        {"path": "string"},
        timeout_sec=10,
    ),
    ActionSpec(
        "search_files",
        "Search local files by name with Spotlight",
        {"query": "string"},
        timeout_sec=10,
    ),
    ActionSpec("media_play_pause", "Toggle media play/pause", {}),
    ActionSpec("media_next", "Skip to the next media item", {}),
    ActionSpec("media_previous", "Go to the previous media item", {}),
    ActionSpec("volume_up", "Increase system output volume", {}),
    ActionSpec("volume_down", "Decrease system output volume", {}),
    ActionSpec(
        "screen_vision",
        "Capture the screen and answer a question about visible content",
        {"question": "string", "mode": "string"},
        aliases=(
            "read_screen",
            "describe_screen",
            "summarize_screen",
            "extract_screen_text",
            "answer_screen_question",
        ),
        timeout_sec=60,
    ),
    ActionSpec(
        "ask_user",
        "Ask the user a clarifying question",
        {"question": "string"},
        safety="conversation",
        mcp_visible=False,
    ),
)

_BY_NAME = {a.name: a for a in _ACTIONS}
_ALIASES = {alias: a.name for a in _ACTIONS for alias in a.aliases}


def all_actions() -> List[ActionSpec]:
    return list(_ACTIONS)


def planner_actions() -> List[ActionSpec]:
    return [a for a in _ACTIONS if a.planner_visible]


def mcp_actions() -> List[ActionSpec]:
    return [a for a in _ACTIONS if a.mcp_visible]


def get_action(name: str) -> ActionSpec | None:
    canonical = canonical_action(name)
    return _BY_NAME.get(canonical)


def canonical_action(name: str) -> str:
    normalized = (name or "").strip().lower()
    return _ALIASES.get(normalized, normalized)


def tool_schemas(actions: Iterable[ActionSpec]) -> List[Dict[str, Any]]:
    return [action.tool_schema() for action in actions]


def action_names(actions: Iterable[ActionSpec] | None = None) -> set[str]:
    source = actions if actions is not None else _ACTIONS
    return {action.name for action in source}
