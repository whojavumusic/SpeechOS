import os
import subprocess
import threading
import time
from typing import Optional

_QUIET = os.environ.get("SPEECHOS_QUIET", "").lower() in ("1", "true", "yes")
_process: Optional[subprocess.Popen] = None
_listen_blocked_until: float = 0.0
_COOLDOWN_SEC = int(os.environ.get("SPEECHOS_TTS_COOLDOWN_MS", "1500")) / 1000.0
_SPEAK_LOCK = threading.Lock()


def is_listen_blocked() -> bool:
    """True while mic should ignore input (TTS echo window)."""
    return time.time() < _listen_blocked_until or _SPEAK_LOCK.locked()


def _start_cooldown() -> None:
    global _listen_blocked_until
    _listen_blocked_until = time.time() + _COOLDOWN_SEC


def _play_with_say(text: str, blocking: bool = False) -> None:
    """Play using macOS 'say'. Non-blocking by default unless `blocking=True`."""

    def run() -> None:
        global _process
        with _SPEAK_LOCK:
            try:
                _process = subprocess.Popen(["say", text])
                _process.wait()
                _start_cooldown()
            except Exception as e:
                print(f"TTS Error: {e}")

    if blocking:
        run()
    else:
        threading.Thread(target=run, daemon=True).start()


def _speak_kokoro(kokoro_speak, text: str, streaming: bool = True) -> None:
    global _process
    with _SPEAK_LOCK:
        try:
            kokoro_speak(text, streaming=streaming)
            _start_cooldown()
        except Exception as e:
            print(f"Kokoro TTS failed: {e}")
            if os.environ.get("TTS_ALLOW_SAY_FALLBACK", "").lower() in (
                "1",
                "true",
                "yes",
            ):
                _process = subprocess.Popen(["say", text])
                _process.wait()
                _start_cooldown()


def speak(text: str, after: bool = False, streaming: Optional[bool] = None) -> None:
    """Speak text using configured backend.

    Defaults to Kokoro-82M. Set TTS_BACKEND=say for the macOS voice, or set
    TTS_ALLOW_SAY_FALLBACK=1 to use say if Kokoro is unavailable.

    Args:
        text: Text to speak.
        after: If True, block until speech is complete.
        streaming: If True, use streaming playback for Kokoro. If None, use SPEECHOS_TTS_STREAMING.
    """
    print(f"SpeechOS: {text}")
    if _QUIET:
        return
    # Decide whether the caller expects blocking behavior.
    blocking_env = os.environ.get("TTS_BLOCKING", "0").lower() in ("1", "true", "yes")
    blocking = blocking_env or after

    backend = os.environ.get("TTS_BACKEND", "kokoro").lower()
    if backend == "kokoro":
        try:
            from tts_kokoro import speak as kokoro_speak

            if blocking:
                _speak_kokoro(kokoro_speak, text, streaming=streaming)
                return
            else:
                threading.Thread(
                    target=_speak_kokoro,
                    args=(kokoro_speak, text, streaming if streaming is not None else True),
                    daemon=True,
                ).start()
                return
        except Exception as e:
            print(f"Kokoro TTS failed: {e}")
            if os.environ.get("TTS_ALLOW_SAY_FALLBACK", "").lower() not in (
                "1",
                "true",
                "yes",
            ):
                return

    # Fallback to macOS 'say' (non-blocking by default)
    _play_with_say(text, blocking=blocking)


def prewarm() -> None:
    if _QUIET:
        return
    backend = os.environ.get("TTS_BACKEND", "kokoro").lower()
    if backend != "kokoro":
        return
    try:
        from tts_kokoro import prewarm as kokoro_prewarm

        kokoro_prewarm()
        print("Kokoro TTS prewarm complete.")
    except Exception as e:
        print(f"Kokoro TTS prewarm skipped: {e}")
