"""Windows executor scaffold using PowerShell and built-in utilities."""

from __future__ import annotations

import subprocess
import webbrowser
from typing import Any, Dict

from actions.catalog import canonical_action
from tts import speak


class WindowsExecutor:
    def _should_speak(self, intent: Dict[str, Any]) -> bool:
        return not bool(intent.get("suppress_tts"))

    def _speak_status(self, intent: Dict[str, Any], text: str, *, after: bool = True) -> None:
        if self._should_speak(intent):
            try:
                speak(text, after=after)
            except Exception:
                pass

    def execute(self, intent: Dict[str, Any]) -> bool:
        action = canonical_action(str(intent.get("action", "unknown")))
        target = intent.get("target", "")

        handlers = {
            "open_app": self._open_app,
            "open_url": self._open_url,
            "web_search": self._web_search,
            "say": self._say,
            "run_shell": self._run_shell,
            "read_clipboard": self._read_clipboard,
            "set_clipboard": self._set_clipboard,
            "unknown": self._unknown,
            "error": self._error,
        }
        handler = handlers.get(action, self._unknown)
        return handler(target, intent)

    def _open_app(self, target: str, intent: Dict[str, Any]) -> bool:
        try:
            # Use start to open applications or files
            subprocess.run(["powershell", "Start-Process", target], check=False)
            self._speak_status(intent, f"Opening {target}", after=True)
            return True
        except Exception as e:
            print(f"Open app failed: {e}")
            self._speak_status(intent, "Failed to open app.", after=True)
            return False

    def _open_url(self, target: str, intent: Dict[str, Any]) -> bool:
        url = target.strip()
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        try:
            webbrowser.open(url)
            return True
        except Exception as e:
            print(f"Open URL failed: {e}")
            self._speak_status(intent, "Failed to open URL.", after=True)
            return False

    def _web_search(self, target: str, intent: Dict[str, Any]) -> bool:
        self._speak_status(intent, f"Searching the web for {target}", after=True)
        url = f"https://www.bing.com/search?q={target}"
        return self._open_url(url, intent)

    def _say(self, target: str, intent: Dict[str, Any]) -> bool:
        # Use PowerShell SAPI for TTS (best-effort)
        text = target or ""
        try:
            ps = (
                "Add-Type -AssemblyName System.Speech;"
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer;"
                f"$s.Speak([Console]::In.ReadToEnd())"
            )
            p = subprocess.Popen(["powershell", "-Command", ps], stdin=subprocess.PIPE, text=True)
            p.communicate(text)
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

    def _read_clipboard(self, target: str, intent: Dict[str, Any]) -> bool:
        try:
            out = subprocess.check_output(["powershell", "-Command", "Get-Clipboard"], text=True)
            self._speak_status(intent, out.strip() or "The clipboard is empty.", after=True)
            return True
        except Exception as e:
            print(f"Clipboard read failed: {e}")
            self._speak_status(intent, "Could not read clipboard.", after=True)
            return False

    def _set_clipboard(self, target: str, intent: Dict[str, Any]) -> bool:
        text = str(intent.get("args", {}).get("text") or target)
        try:
            p = subprocess.Popen(["powershell", "-Command", "Set-Clipboard -Value -"], stdin=subprocess.PIPE, text=True)
            p.communicate(text)
            self._speak_status(intent, "Copied to clipboard.", after=True)
            return True
        except Exception as e:
            print(f"Clipboard write failed: {e}")
            self._speak_status(intent, "Could not set clipboard.", after=True)
            return False

    def _unknown(self, target: str, intent: Dict[str, Any]) -> bool:
        self._speak_status(intent, "I didn't understand the command.", after=True)
        return False

    def _error(self, target: str, intent: Dict[str, Any]) -> bool:
        self._speak_status(intent, "There was an error parsing the command.", after=True)
        return False
