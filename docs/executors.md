**Executor Interface (SpeechOS)**

Overview
--------
Executors implement the platform-specific actions that the voice intent layer requests. Executors should be lightweight, best-effort, and not crash the main process when system tools are unavailable.

Interface
---------
- Implement a class exposing `execute(self, intent: Dict[str, Any]) -> bool`.
- The `intent` is a dictionary with keys such as `action`, `target`, and optional `args` and `suppress_tts`.
- `execute` should return `True` on success, `False` on failure.

Common Actions
--------------
Implement handlers for commonly used action names from `actions/catalog.py`, for example:
- `open_app`, `close_app`, `focus_app`
- `open_url`, `web_search`
- `run_shell`, `say`
- `read_clipboard`, `set_clipboard`
- `get_volume`, `set_volume`, `media_play_pause`

Best Practices
--------------
- Use available system utilities (`xdg-open`, `pactl`, `playerctl` on Linux; PowerShell on Windows; `open` / `osascript` on macOS).
- Avoid hard crashes — wrap system calls in `try/except` and return `False` on errors.
- Use `speak(text, after=True)` to provide TTS status messages via the unified `tts` module.
- Keep handlers idempotent and respect `DRY_RUN` environment variable for safe development.

Registering Executors
---------------------
The factory `executors/get_executor.py` returns an appropriate executor instance based on `sys.platform`. Update that module if adding new platform executors.

Example
-------
See `executors/linux.py`, `executors/mac.py`, and `executors/windows.py` for concrete implementations.
