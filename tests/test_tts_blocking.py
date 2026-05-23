import threading

import tts


def test_listen_blocked_by_cooldown(monkeypatch):
    # Freeze time via monkeypatch on the tts.time module
    fake = {"t": 1_000_000.0}
    monkeypatch.setattr(tts.time, "time", lambda: fake["t"])

    # Start cooldown and assert blocked
    tts._start_cooldown()
    assert tts.is_listen_blocked()

    # Advance time beyond cooldown and assert not blocked
    fake["t"] += tts._COOLDOWN_SEC + 0.01
    assert not tts.is_listen_blocked()


def test_listen_blocked_by_speak_lock():
    lock: threading.Lock = tts._SPEAK_LOCK

    # Acquire lock and verify listen is blocked
    acquired = lock.acquire(blocking=False)
    try:
        assert lock.locked()
        assert tts.is_listen_blocked()
    finally:
        if acquired:
            lock.release()

    # After release, should not be blocked (assuming no cooldown)
    assert not tts.is_listen_blocked()
