"""Linux executor scaffold for basic actions using common Linux tools."""

from __future__ import annotations

import os
import subprocess
import webbrowser
import shutil
from typing import Any, Dict

from actions.catalog import canonical_action
from tts import speak

DRY_RUN = os.environ.get("SPEECHOS_DRY_RUN", "").lower() in ("1", "true", "yes")


class LinuxExecutor:
    def _should_speak(self, intent: Dict[str, Any]) -> bool:
        return not bool(intent.get("suppress_tts"))

    def _speak_status(self, intent: Dict[str, Any], text: str, *, after: bool = True) -> None:
        if self._should_speak(intent):
            try:
                speak(text, after=after)
            except Exception:
                # best-effort; speaking is optional
                pass

    def execute(self, intent: Dict[str, Any]) -> bool:
        action = canonical_action(str(intent.get("action", "unknown")))
        target = intent.get("target", "")

        if DRY_RUN:
            print(f"[DRY_RUN][linux] action={action} target={target}")
            return True

        handlers = {
            "open_url": self._open_url,
            "open_app": self._open_app,
            "list_installed_apps": self._list_installed_apps,
            "web_search": self._web_search,
            "say": self._say,
            "run_shell": self._run_shell,
            "read_clipboard": self._read_clipboard,
            "set_clipboard": self._set_clipboard,
            "get_volume": self._get_volume,
            "set_volume": self._set_volume,
            "media_play_pause": self._media_play_pause,
            "media_next": self._media_next,
            "media_previous": self._media_previous,
            "unknown": self._unknown,
            "error": self._error,
        }
        handler = handlers.get(action, self._unknown)
        return handler(target, intent)

    def _open_url(self, target: str, intent: Dict[str, Any]) -> bool:
        url = target.strip()
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        try:
            # xdg-open is commonly available on Linux
            subprocess.run(["xdg-open", url], check=True, timeout=10)
            return True
        except Exception:
            try:
                webbrowser.open(url)
                return True
            except Exception as e:
                print(f"Error opening URL: {e}")
                self._speak_status(intent, "Failed to open URL.", after=True)
                return False

        def _open_app(self, target: str, intent: Dict[str, Any]) -> bool:
            name = target.strip()
            if not name:
                self._speak_status(intent, "Which app should I open?", after=True)
                return False
            # Try xdg-open to open by name; many desktop environments support .desktop entries
            try:
                subprocess.run(["xdg-open", name], check=True, timeout=10)
                self._speak_status(intent, f"Opening {name}", after=True)
                return True
            except Exception:
                # Fallback: try to run the command directly
                try:
                    subprocess.run([name], check=True, timeout=10)
                    self._speak_status(intent, f"Opened {name}", after=True)
                    return True
                except Exception as e:
                    print(f"Error opening app: {e}")
                    self._speak_status(intent, f"Failed to open {name}.", after=True)
                    return False

        def _list_installed_apps(self, target: str, intent: Dict[str, Any]) -> bool:
            paths = ["/usr/share/applications", os.path.expanduser("~/.local/share/applications")]
            apps = []
            for p in paths:
                try:
                    for entry in os.listdir(p):
                        if entry.endswith(".desktop"):
                            apps.append(entry[:-8])
                except Exception:
                    continue
            apps = sorted(set(apps))
            msg = f"Found {len(apps)} apps." if apps else "No desktop apps found."
            print(msg)
            self._speak_status(intent, msg, after=True)
            return True

        def _read_clipboard(self, target: str, intent: Dict[str, Any]) -> bool:
            try:
                if shutil.which("wl-paste"):
                    out = subprocess.check_output(["wl-paste"], text=True)
                elif shutil.which("xclip"):
                    out = subprocess.check_output(["xclip", "-selection", "clipboard", "-o"], text=True)
                else:
                    out = ""
                out = out.strip()
                self._speak_status(intent, out if out else "The clipboard is empty.", after=True)
                return True
            except Exception as e:
                print(f"Clipboard read failed: {e}")
                self._speak_status(intent, "Could not read clipboard.", after=True)
                return False

        def _set_clipboard(self, target: str, intent: Dict[str, Any]) -> bool:
            text = str(intent.get("args", {}).get("text") or target)
            try:
                if shutil.which("wl-copy"):
                    p = subprocess.Popen(["wl-copy"], stdin=subprocess.PIPE, text=True)
                    p.communicate(text)
                elif shutil.which("xclip"):
                    p = subprocess.Popen(["xclip", "-selection", "clipboard"], stdin=subprocess.PIPE, text=True)
                    p.communicate(text)
                else:
                    # no clipboard tool available
                    raise RuntimeError("No clipboard utility found")
                self._speak_status(intent, "Copied to clipboard.", after=True)
                return True
            except Exception as e:
                print(f"Clipboard write failed: {e}")
                self._speak_status(intent, "Could not set clipboard.", after=True)
                return False

        def _set_volume(self, target: str, intent: Dict[str, Any]) -> bool:
            raw = intent.get("args", {}).get("level", target)
            try:
                level = int(raw)
            except Exception:
                self._speak_status(intent, "Invalid volume level.", after=True)
                return False
            try:
                if shutil.which("pactl"):
                    subprocess.run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{level}%"], check=True)
                elif shutil.which("amixer"):
                    subprocess.run(["amixer", "set", "Master", f"{level}%"], check=True)
                else:
                    raise RuntimeError("No volume control available")
                self._speak_status(intent, f"Volume set to {level}", after=True)
                return True
            except Exception as e:
                print(f"Set volume failed: {e}")
                self._speak_status(intent, "Could not set volume.", after=True)
                return False

        def _get_volume(self, target: str, intent: Dict[str, Any]) -> bool:
            try:
                if shutil.which("pactl"):
                    out = subprocess.check_output(["pactl", "get-sink-volume", "@DEFAULT_SINK@"], text=True)
                    # output parsing is rough; return a short message
                    msg = out.splitlines()[0] if out else ""
                elif shutil.which("amixer"):
                    out = subprocess.check_output(["amixer", "get", "Master"], text=True)
                    msg = out.splitlines()[-1] if out else ""
                else:
                    msg = "Volume info unavailable"
                self._speak_status(intent, msg, after=True)
                return True
            except Exception as e:
                print(f"Get volume failed: {e}")
                self._speak_status(intent, "Could not read volume.", after=True)
                return False

        def _media_play_pause(self, target: str, intent: Dict[str, Any]) -> bool:
            try:
                if shutil.which("playerctl"):
                    subprocess.run(["playerctl", "play-pause"], check=True)
                    return True
                self._speak_status(intent, "Media control not available.", after=True)
                return False
            except Exception as e:
                print(f"Media control failed: {e}")
                return False

        def _media_next(self, target: str, intent: Dict[str, Any]) -> bool:
            try:
                if shutil.which("playerctl"):
                    subprocess.run(["playerctl", "next"], check=True)
                    return True
                return False
            except Exception as e:
                print(f"Media next failed: {e}")
                return False

        def _media_previous(self, target: str, intent: Dict[str, Any]) -> bool:
            try:
                if shutil.which("playerctl"):
                    subprocess.run(["playerctl", "previous"], check=True)
                    return True
                return False
            except Exception as e:
                print(f"Media previous failed: {e}")
                return False

    def _web_search(self, target: str, intent: Dict[str, Any]) -> bool:
        self._speak_status(intent, f"Searching the web for {target}", after=True)
        url = f"https://www.google.com/search?q={target}"
        return self._open_url(url, intent)

    def _say(self, target: str, intent: Dict[str, Any]) -> bool:
        # Try to use system TTS (espeak or spd-say) as a fallback
        text = target or ""
        try:
            if shutil.which("spd-say"):
                subprocess.run(["spd-say", text], check=False)
            elif shutil.which("espeak"):  # type: ignore
                subprocess.run(["espeak", text], check=False)
            else:
                # fallback to packaged speak
                speak(text)
            return True
        except Exception as e:
            print(f"TTS failed: {e}")
            return False

    def _run_shell(self, target: str, intent: Dict[str, Any]) -> bool:
        try:
            subprocess.run(target, shell=True, check=True, timeout=30)
            self._speak_status(intent, "Command finished.", after=True)
            return True
        except Exception as e:
            print(f"Shell command failed: {e}")
            self._speak_status(intent, "Command failed.", after=True)
            return False

    def _unknown(self, target: str, intent: Dict[str, Any]) -> bool:
        self._speak_status(intent, "I didn't understand the command.", after=True)
        return False

    def _error(self, target: str, intent: Dict[str, Any]) -> bool:
        self._speak_status(intent, "There was an error parsing the command.", after=True)
        return False
