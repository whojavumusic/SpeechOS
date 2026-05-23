"""macOS command execution via subprocess and osascript."""

from __future__ import annotations

import json
import os
import shlex
import subprocess
import time
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any, Callable, Dict

from actions.catalog import canonical_action
from tts import speak

_CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"
DRY_RUN = os.environ.get("SPEECHOS_DRY_RUN", "").lower() in ("1", "true", "yes")
CONFIRM_DESTRUCTIVE = os.environ.get("CONFIRM_DESTRUCTIVE", "").lower() in (
    "1",
    "true",
    "yes",
)
SUBPROCESS_TIMEOUT = int(os.environ.get("SPEECHOS_CMD_TIMEOUT", "30"))
FAST_ACTION_TIMEOUT = int(os.environ.get("SPEECHOS_FAST_ACTION_TIMEOUT", "5"))
BROWSER_ACTION_TIMEOUT = int(os.environ.get("SPEECHOS_BROWSER_ACTION_TIMEOUT", "10"))
VISION_ACTION_TIMEOUT = int(os.environ.get("SPEECHOS_VISION_TIMEOUT", "60"))


_WEB_APPS: Dict[str, str] | None = None


def _load_web_apps() -> Dict[str, str]:
    global _WEB_APPS
    if _WEB_APPS is not None:
        return _WEB_APPS
    path = _CONFIG_DIR / "web_apps.json"
    if path.exists():
        with open(path, encoding="utf-8") as f:
            _WEB_APPS = {k.lower(): v for k, v in json.load(f).items()}
    else:
        _WEB_APPS = {}
    return _WEB_APPS


def _resolve_web_url(target: str) -> str | None:
    key = target.strip().lower()
    return _load_web_apps().get(key)


def _load_allowlist() -> set:
    path = _CONFIG_DIR / "allowlist_shell.json"
    if not path.exists():
        return set()
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return {c.split()[0].lower() for c in data.get("allowed_commands", [])}


class MacExecutor:
    def _should_speak(self, intent: Dict[str, Any]) -> bool:
        return not bool(intent.get("suppress_tts"))

    def _speak_status(
        self, intent: Dict[str, Any], text: str, *, after: bool = True
    ) -> None:
        if self._should_speak(intent):
            speak(text, after=after)

    def execute(self, intent: Dict[str, Any]) -> bool:
        action = canonical_action(str(intent.get("action", "unknown")))
        target = intent.get("target", "")

        if DRY_RUN:
            print(f"[DRY_RUN] action={action} target={target}")
            return True

        handlers = {
            "open_app": self._open_app,
            "close_app": self._close_app,
            "focus_app": self._focus_app,
            "list_running_apps": self._list_running_apps,
            "list_installed_apps": self._list_installed_apps,
            "web_search": self._web_search,
            "youtube_search": self._youtube_search,
            "music_search": self._music_search,
            "maps_search": self._maps_search,
            "docs_search": self._docs_search,
            "open_url": self._open_url,
            "say": self._say,
            "run_shell": self._run_shell,
            "screenshot": self._screenshot,
            "volume": self._set_volume,
            "set_volume": self._set_volume,
            "get_volume": self._get_volume,
            "mute": self._mute,
            "unmute": self._unmute,
            "get_battery": self._get_battery,
            "get_datetime": self._get_datetime,
            "get_wifi": self._get_wifi,
            "show_desktop": self._show_desktop,
            "hide_app": self._hide_app,
            "minimize_front_window": self._minimize_front_window,
            "maximize_front_window": self._maximize_front_window,
            "switch_app": self._switch_app,
            "read_clipboard": self._read_clipboard,
            "set_clipboard": self._set_clipboard,
            "paste_text": self._paste_text,
            "copy_selected_text": self._copy_selected_text,
            "open_downloads": self._open_downloads,
            "open_desktop": self._open_desktop,
            "reveal_path": self._reveal_path,
            "search_files": self._search_files,
            "media_play_pause": self._media_play_pause,
            "media_next": self._media_next,
            "media_previous": self._media_previous,
            "volume_up": self._volume_up,
            "volume_down": self._volume_down,
            "screen_vision": self._screen_vision,
            "unknown": self._unknown,
            "error": self._error,
        }
        handler = handlers.get(action, self._unknown)
        return handler(target, intent)

    def _open_app(self, target: str, intent: Dict[str, Any]) -> bool:
        web_url = _resolve_web_url(target)
        if web_url:
            self._speak_status(intent, f"Opening {target}", after=True)
            return self._open_url(web_url, intent)

        # Try to resolve installed app via discovery
        try:
            from executors.app_discovery import resolve_app
        except Exception:
            resolve_app = None

        if resolve_app is not None:
            resolved = None
            try:
                resolved = resolve_app(target)
            except Exception as e:
                print(f"App discovery error: {e}")
                resolved = None

            if resolved:
                display = resolved.get("display_name") or resolved.get("bundle_name") or target
                self._speak_status(intent, f"Opening {display}", after=True)
                # Try open -a with bundle name first
                try:
                    subprocess.run(["open", "-a", resolved.get("bundle_name")], check=True, timeout=BROWSER_ACTION_TIMEOUT)
                    return True
                except Exception:
                    # Fallback to opening by path
                    try:
                        subprocess.run(["open", resolved.get("path")], check=True, timeout=BROWSER_ACTION_TIMEOUT)
                        return True
                    except Exception as e:
                        self._speak_status(intent, f"Failed to open {display}.", after=True)
                        print(f"Error: {e}")
                        return False

        # Fallback: keep legacy behavior
        self._speak_status(intent, f"Opening {target}", after=True)
        try:
            subprocess.run(
                ["open", "-a", target],
                check=True,
                timeout=BROWSER_ACTION_TIMEOUT,
            )
            return True
        except Exception as e:
            self._speak_status(intent, f"Failed to open {target}.", after=True)
            print(f"Error: {e}")
            return False

    def _close_app(self, target: str, intent: Dict[str, Any]) -> bool:
        self._speak_status(intent, f"Closing {target}", after=True)
        script = f'quit app "{target}"'
        try:
            subprocess.run(
                ["osascript", "-e", script],
                check=True,
                timeout=FAST_ACTION_TIMEOUT,
            )
            return True
        except Exception:
            if CONFIRM_DESTRUCTIVE:
                try:
                    subprocess.run(
                        ["killall", target],
                        check=True,
                        timeout=FAST_ACTION_TIMEOUT,
                    )
                    return True
                except Exception as inner_e:
                    self._speak_status(intent, f"Failed to close {target}.", after=True)
                    print(f"Error: {inner_e}")
                    return False
            self._speak_status(intent, f"Failed to close {target}.", after=True)
            return False

    def _focus_app(self, target: str, intent: Dict[str, Any]) -> bool:
        name = str(intent.get("args", {}).get("name") or target).strip()
        if not name:
            self._speak_status(intent, "Which app should I focus?", after=True)
            return False
        script = f'tell application "{name}" to activate'
        try:
            subprocess.run(["osascript", "-e", script], check=True, timeout=FAST_ACTION_TIMEOUT)
            self._speak_status(intent, f"Focused {name}.", after=True)
            return True
        except Exception as e:
            self._speak_status(intent, f"Could not focus {name}.", after=True)
            print(f"Error: {e}")
            return False

    def _list_running_apps(self, target: str, intent: Dict[str, Any]) -> bool:
        script = (
            'tell application "System Events" to get name of '
            '(processes where background only is false)'
        )
        try:
            result = subprocess.run(
                ["osascript", "-e", script],
                check=True,
                capture_output=True,
                text=True,
                timeout=FAST_ACTION_TIMEOUT,
            )
            apps = result.stdout.strip()
            print(f"Running apps: {apps}")
            self._speak_status(intent, f"Running apps: {apps}", after=True)
            return True
        except Exception as e:
            self._speak_status(intent, "Could not list running apps.", after=True)
            print(f"Error: {e}")
            return False

    def _list_installed_apps(self, target: str, intent: Dict[str, Any]) -> bool:
        app_dirs = [Path("/Applications"), Path.home() / "Applications"]
        apps = []
        for directory in app_dirs:
            if directory.exists():
                apps.extend(p.stem for p in directory.glob("*.app"))
        apps = sorted(set(apps), key=str.lower)
        print(f"Installed apps ({len(apps)}): {', '.join(apps)}")
        self._speak_status(intent, f"I found {len(apps)} installed Mac apps.", after=True)
        return True

    def _web_search(self, target: str, intent: Dict[str, Any]) -> bool:
        self._speak_status(intent, f"Searching the web for {target}", after=True)
        url = f"https://www.google.com/search?q={urllib.parse.quote(target)}"
        webbrowser.open(url)
        return True

    def _youtube_search(self, target: str, intent: Dict[str, Any]) -> bool:
        self._speak_status(intent, f"Searching YouTube for {target}", after=True)
        url = (
            "https://www.youtube.com/results?search_query="
            + urllib.parse.quote(target)
        )
        webbrowser.open(url)
        return True

    def _music_search(self, target: str, intent: Dict[str, Any]) -> bool:
        self._speak_status(intent, f"Searching Apple Music for {target}", after=True)
        url = (
            "https://music.apple.com/us/search?term="
            + urllib.parse.quote(target)
        )
        webbrowser.open(url)
        return True

    def _maps_search(self, target: str, intent: Dict[str, Any]) -> bool:
        query = str(intent.get("args", {}).get("query") or target)
        self._speak_status(intent, f"Searching Maps for {query}", after=True)
        webbrowser.open("http://maps.apple.com/?q=" + urllib.parse.quote(query))
        return True

    def _docs_search(self, target: str, intent: Dict[str, Any]) -> bool:
        query = str(intent.get("args", {}).get("query") or target)
        self._speak_status(intent, f"Searching docs for {query}", after=True)
        url = "https://www.google.com/search?q=" + urllib.parse.quote(
            query + " documentation"
        )
        webbrowser.open(url)
        return True

    def _open_url(self, target: str, intent: Dict[str, Any]) -> bool:
        url = target.strip()
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        try:
            subprocess.run(["open", url], check=True, timeout=BROWSER_ACTION_TIMEOUT)
            return True
        except Exception as e:
            self._speak_status(intent, "Failed to open URL.", after=True)
            print(f"Error: {e}")
            return False

    def _say(self, target: str, intent: Dict[str, Any]) -> bool:
        self._speak_status(intent, target, after=True)
        return True

    def ask_user(self, question: str, listen_fn: Callable[[], str]) -> str:
        speak(question)
        return listen_fn().strip()

    def _run_shell(self, target: str, intent: Dict[str, Any]) -> bool:
        allowlist = _load_allowlist()
        parts = shlex.split(target)
        if not parts:
            self._speak_status(intent, "Empty command.", after=True)
            return False
        if parts[0].lower() not in allowlist:
            self._speak_status(intent, f"Command not allowed: {parts[0]}", after=True)
            return False
        self._speak_status(intent, f"Running {parts[0]}", after=True)
        try:
            subprocess.run(
                parts,
                check=True,
                timeout=SUBPROCESS_TIMEOUT,
            )
            return True
        except Exception as e:
            self._speak_status(intent, "Command failed.", after=True)
            print(f"Error: {e}")
            return False

    def _screenshot(self, target: str, intent: Dict[str, Any]) -> bool:
        self._speak_status(intent, "Taking screenshot", after=True)
        path = os.path.expanduser(f"~/Desktop/speechos_{int(__import__('time').time())}.png")
        try:
            subprocess.run(
                ["screencapture", "-x", path],
                check=True,
                timeout=SUBPROCESS_TIMEOUT,
            )
            print(f"Screenshot saved: {path}")
            return True
        except Exception as e:
            self._speak_status(intent, "Screenshot failed.", after=True)
            print(f"Error: {e}")
            return False

    def _set_volume(self, target: str, intent: Dict[str, Any]) -> bool:
        raw = intent.get("args", {}).get("level", target)
        level = max(0, min(100, int(raw)))
        script = f"set volume output volume {level}"
        try:
            subprocess.run(
                ["osascript", "-e", script],
                check=True,
                timeout=FAST_ACTION_TIMEOUT,
            )
            self._speak_status(intent, f"Volume set to {level}", after=True)
            return True
        except Exception as e:
            self._speak_status(intent, "Could not set volume.", after=True)
            print(f"Error: {e}")
            return False

    def _get_volume(self, target: str, intent: Dict[str, Any]) -> bool:
        try:
            result = subprocess.run(
                ["osascript", "-e", "output volume of (get volume settings)"],
                check=True,
                capture_output=True,
                text=True,
                timeout=FAST_ACTION_TIMEOUT,
            )
            level = result.stdout.strip()
            print(f"Volume: {level}")
            self._speak_status(intent, f"Volume is {level}.", after=True)
            return True
        except Exception as e:
            self._speak_status(intent, "Could not read volume.", after=True)
            print(f"Error: {e}")
            return False

    def _mute(self, target: str, intent: Dict[str, Any]) -> bool:
        return self._run_osascript("set volume with output muted", intent, "Muted.")

    def _unmute(self, target: str, intent: Dict[str, Any]) -> bool:
        return self._run_osascript("set volume without output muted", intent, "Unmuted.")

    def _get_battery(self, target: str, intent: Dict[str, Any]) -> bool:
        try:
            result = subprocess.run(
                ["pmset", "-g", "batt"],
                check=True,
                capture_output=True,
                text=True,
                timeout=FAST_ACTION_TIMEOUT,
            )
            text = " ".join(result.stdout.split())
            print(f"Battery: {text}")
            self._speak_status(intent, text, after=True)
            return True
        except Exception as e:
            self._speak_status(intent, "Could not read battery status.", after=True)
            print(f"Error: {e}")
            return False

    def _get_datetime(self, target: str, intent: Dict[str, Any]) -> bool:
        text = time.strftime("%A, %B %d at %I:%M %p")
        print(f"Date/time: {text}")
        self._speak_status(intent, text, after=True)
        return True

    def _get_wifi(self, target: str, intent: Dict[str, Any]) -> bool:
        cmd = [
            "/System/Library/PrivateFrameworks/Apple80211.framework/Versions/Current/Resources/airport",
            "-I",
        ]
        try:
            result = subprocess.run(
                cmd,
                check=True,
                capture_output=True,
                text=True,
                timeout=FAST_ACTION_TIMEOUT,
            )
            ssid = ""
            for line in result.stdout.splitlines():
                if " SSID:" in line:
                    ssid = line.split("SSID:", 1)[1].strip()
                    break
            msg = f"Wi-Fi network is {ssid}." if ssid else "No Wi-Fi network found."
            print(msg)
            self._speak_status(intent, msg, after=True)
            return True
        except Exception as e:
            self._speak_status(intent, "Could not read Wi-Fi status.", after=True)
            print(f"Error: {e}")
            return False

    def _show_desktop(self, target: str, intent: Dict[str, Any]) -> bool:
        script = 'tell application "System Events" to key code 103'
        return self._run_osascript(script, intent, "Showing desktop.")

    def _hide_app(self, target: str, intent: Dict[str, Any]) -> bool:
        name = str(intent.get("args", {}).get("name") or target).strip()
        if not name:
            script = 'tell application "System Events" to keystroke "h" using command down'
            return self._run_osascript(script, intent, "Hiding current app.")
        script = f'tell application "System Events" to set visible of process "{name}" to false'
        return self._run_osascript(script, intent, f"Hiding {name}.")

    def _minimize_front_window(self, target: str, intent: Dict[str, Any]) -> bool:
        script = 'tell application "System Events" to keystroke "m" using command down'
        return self._run_osascript(script, intent, "Minimized.")

    def _maximize_front_window(self, target: str, intent: Dict[str, Any]) -> bool:
        script = (
            'tell application "System Events" to tell (first application process '
            'whose frontmost is true) to click button 2 of window 1'
        )
        return self._run_osascript(script, intent, "Maximized.")

    def _switch_app(self, target: str, intent: Dict[str, Any]) -> bool:
        script = 'tell application "System Events" to keystroke tab using command down'
        return self._run_osascript(script, intent, "Switched apps.")

    def _read_clipboard(self, target: str, intent: Dict[str, Any]) -> bool:
        try:
            result = subprocess.run(
                ["pbpaste"],
                check=True,
                capture_output=True,
                text=True,
                timeout=FAST_ACTION_TIMEOUT,
            )
            text = result.stdout.strip()
            print(f"Clipboard: {text}")
            self._speak_status(
                intent,
                text if text else "The clipboard is empty.",
                after=True,
            )
            return True
        except Exception as e:
            self._speak_status(intent, "Could not read clipboard.", after=True)
            print(f"Error: {e}")
            return False

    def _set_clipboard(self, target: str, intent: Dict[str, Any]) -> bool:
        text = str(intent.get("args", {}).get("text") or target)
        try:
            subprocess.run(
                ["pbcopy"],
                input=text,
                text=True,
                check=True,
                timeout=FAST_ACTION_TIMEOUT,
            )
            self._speak_status(intent, "Copied to clipboard.", after=True)
            return True
        except Exception as e:
            self._speak_status(intent, "Could not set clipboard.", after=True)
            print(f"Error: {e}")
            return False

    def _paste_text(self, target: str, intent: Dict[str, Any]) -> bool:
        text = str(intent.get("args", {}).get("text") or target)
        if not self._set_clipboard(text, {**intent, "suppress_tts": True}):
            return False
        script = 'tell application "System Events" to keystroke "v" using command down'
        return self._run_osascript(script, intent, "Pasted.")

    def _copy_selected_text(self, target: str, intent: Dict[str, Any]) -> bool:
        script = 'tell application "System Events" to keystroke "c" using command down'
        if not self._run_osascript(script, {**intent, "suppress_tts": True}, ""):
            return False
        time.sleep(0.1)
        return self._read_clipboard(target, intent)

    def _open_downloads(self, target: str, intent: Dict[str, Any]) -> bool:
        return self._open_path(str(Path.home() / "Downloads"), intent, "Opening Downloads.")

    def _open_desktop(self, target: str, intent: Dict[str, Any]) -> bool:
        return self._open_path(str(Path.home() / "Desktop"), intent, "Opening Desktop.")

    def _reveal_path(self, target: str, intent: Dict[str, Any]) -> bool:
        path = str(intent.get("args", {}).get("path") or target)
        try:
            subprocess.run(["open", "-R", path], check=True, timeout=BROWSER_ACTION_TIMEOUT)
            self._speak_status(intent, "Revealed in Finder.", after=True)
            return True
        except Exception as e:
            self._speak_status(intent, "Could not reveal that path.", after=True)
            print(f"Error: {e}")
            return False

    def _search_files(self, target: str, intent: Dict[str, Any]) -> bool:
        query = str(intent.get("args", {}).get("query") or target)
        if not query:
            self._speak_status(intent, "What file should I search for?", after=True)
            return False
        url = "x-apple.systempreferences:com.apple.Spotlight"
        print(f"File search query: {query}")
        try:
            subprocess.run(["open", url], check=False, timeout=BROWSER_ACTION_TIMEOUT)
        except Exception:
            pass
        self._speak_status(intent, f"Use Spotlight to search for {query}.", after=True)
        return True

    def _media_play_pause(self, target: str, intent: Dict[str, Any]) -> bool:
        return self._media_key(16, intent, "Toggled playback.")

    def _media_next(self, target: str, intent: Dict[str, Any]) -> bool:
        return self._media_key(17, intent, "Skipped forward.")

    def _media_previous(self, target: str, intent: Dict[str, Any]) -> bool:
        return self._media_key(18, intent, "Skipped back.")

    def _volume_up(self, target: str, intent: Dict[str, Any]) -> bool:
        return self._media_key(0, intent, "Volume up.")

    def _volume_down(self, target: str, intent: Dict[str, Any]) -> bool:
        return self._media_key(1, intent, "Volume down.")

    def _screen_vision(self, target: str, intent: Dict[str, Any]) -> bool:
        question = str(
            intent.get("args", {}).get("question")
            or target
            or "Read what is visible on the screen."
        )
        mode = str(intent.get("args", {}).get("mode") or "read")
        try:
            from vision.ollama_vision import answer_screen

            answer = answer_screen(question, mode=mode, timeout=VISION_ACTION_TIMEOUT)
            print(f"Screen vision: {answer}")
            self._speak_status(intent, answer, after=True)
            return True
        except Exception as e:
            msg = f"I could not read the screen: {e}"
            self._speak_status(intent, msg, after=True)
            print(f"Error: {e}")
            return False

    def _unknown(self, target: str, intent: Dict[str, Any]) -> bool:
        self._speak_status(intent, "I didn't understand the command.", after=True)
        return False

    def _error(self, target: str, intent: Dict[str, Any]) -> bool:
        self._speak_status(intent, "There was an error parsing the command.", after=True)
        return False

    def _run_osascript(self, script: str, intent: Dict[str, Any], ok_message: str) -> bool:
        try:
            subprocess.run(
                ["osascript", "-e", script],
                check=True,
                timeout=FAST_ACTION_TIMEOUT,
            )
            if ok_message:
                self._speak_status(intent, ok_message, after=True)
            return True
        except Exception as e:
            self._speak_status(intent, "That action failed.", after=True)
            print(f"Error: {e}")
            return False

    def _open_path(self, path: str, intent: Dict[str, Any], ok_message: str) -> bool:
        try:
            subprocess.run(["open", path], check=True, timeout=BROWSER_ACTION_TIMEOUT)
            self._speak_status(intent, ok_message, after=True)
            return True
        except Exception as e:
            self._speak_status(intent, "Could not open that folder.", after=True)
            print(f"Error: {e}")
            return False

    def _media_key(self, key_code: int, intent: Dict[str, Any], ok_message: str) -> bool:
        script = f'tell application "System Events" to key code {key_code}'
        return self._run_osascript(script, intent, ok_message)
