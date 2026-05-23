import os
import sys
import time

from audio import get_last_metrics, listen
from audio.session import (
    JarvisSession,
    SessionState,
    is_sleep_phrase,
    load_config,
    strip_wake_prefix,
)
from audio.wake import wait_for_wake_once
from agent import run_agent_loop
from agent.history import AgentHistory
from agent.planner import prewarm as prewarm_planner
from bridge.personaplex_ws import connect_converse, converse_mode_enabled
from intent import parse_intent
from intent.router import is_echo_or_status, route
from stt.preload import preload_stt
from actions.registry import execute_command
from tts import prewarm as prewarm_tts
from tts import speak


def _wake_ack_enabled() -> bool:
    return os.environ.get("SPEECHOS_WAKE_ACK", "1").lower() not in (
        "0",
        "false",
        "no",
    )


def _handle_command(text: str, session: JarvisSession, round_trip_start: float = None) -> None:
    """Handle a user command with full metrics tracking.
    
    Args:
        text: The command text to process.
        session: The current user session.
        round_trip_start: Timestamp when the round-trip started (for latency calculation).
    """
    session.touch()
    text = strip_wake_prefix(text)
    if not text:
        return

    if is_echo_or_status(text):
        print(f"Ignoring echo/status: {text!r}")
        return

    if is_sleep_phrase(text):
        cfg = load_config()
        speak(cfg.get("sleep_ack_phrase", "Goodbye."))
        session.deactivate()
        return

    t0 = time.perf_counter()
    t_route = time.perf_counter()
    routed = route(text)
    route_ms = round((time.perf_counter() - t_route) * 1000, 1)
    print(f"Route: {routed.mode} ({routed.reason})")

    t_intent = time.perf_counter()
    if routed.mode == "rule":
        intent = parse_intent(text)
        print(f"Parsed Intent: {intent}")
        execute_command(intent)
    elif routed.mode == "agent":
        history = AgentHistory()
        history.user_requests = list(session.history) if session.history else []
        run_agent_loop(text, history, listen_fn=listen)
        session.history = history.snapshot().get("user_requests", [])
    else:
        speak("I didn't understand the command.", after=True)

    metrics = get_last_metrics()
    metrics["route_ms"] = route_ms
    metrics["intent_ms"] = round((time.perf_counter() - t_intent) * 1000, 1)
    metrics["turn_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    
    # Calculate round-trip latency from audio capture start
    if round_trip_start is not None:
        round_trip_ms = round((time.perf_counter() - round_trip_start) * 1000, 1)
        metrics["round_trip_ms"] = round_trip_ms
        print(f"Round-trip latency: {round_trip_ms}ms")
    
    print(f"Turn metrics: {metrics}")


def _prewarm_providers() -> None:
    preload_stt()
    if os.environ.get("SPEECHOS_PREWARM_TTS", "1").lower() in ("1", "true", "yes"):
        prewarm_tts()
    if os.environ.get("SPEECHOS_PREWARM_PLANNER", "1").lower() in (
        "1",
        "true",
        "yes",
    ):
        prewarm_planner()
    try:
        from vision.ollama_vision import prewarm as prewarm_vision

        prewarm_vision()
    except Exception as e:
        print(f"Vision prewarm skipped: {e}")


def main():
    mode = os.environ.get("SPEECHOS_MODE", "command")
    backend_hint = os.environ.get("SPEECH_BACKEND") or (
        "parakeet" if os.environ.get("PARAKEET_WS_URL") else "parakeet-mlx"
    )
    print(f"SpeechOS mode={mode} STT={backend_hint}")

    if converse_mode_enabled():
        connect_converse()

    session = JarvisSession()
    cfg = load_config()
    speak("Jarvis is ready. Say Jarvis to begin.")
    _prewarm_providers()

    while True:
        try:
            if session.state == SessionState.SLEEPING:
                if not wait_for_wake_once():
                    continue
                session.activate()
                if _wake_ack_enabled():
                    speak(cfg.get("wake_ack_phrase", "Yes?"))

            if session.is_timed_out():
                speak("Session timed out. Goodbye.")
                session.deactivate()
                continue

            t_round_trip_start = time.perf_counter()
            text = listen()
            if not text:
                if session.is_timed_out():
                    speak("Session timed out. Goodbye.")
                    session.deactivate()
                continue

            if is_sleep_phrase(text):
                speak(cfg.get("sleep_ack_phrase", "Goodbye."))
                session.deactivate()
                continue

            _handle_command(text, session, round_trip_start=t_round_trip_start)

            if session.state == SessionState.SLEEPING:
                continue

        except KeyboardInterrupt:
            print("\nExiting...")
            break
        except Exception as e:
            print(f"Unexpected error: {e}")


if __name__ == "__main__":
    main()
