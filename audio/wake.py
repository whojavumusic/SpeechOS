"""openWakeWord listener for 'Jarvis' with STT fallback."""

from __future__ import annotations

import os
import time
from typing import Callable, List, Optional

import speech_recognition as sr

from audio.session import is_wake_in_transcript, load_config

SAMPLE_RATE = 16000
CHUNK_MS = 80
CHUNK_SAMPLES = int(SAMPLE_RATE * CHUNK_MS / 1000)


def _use_stt_fallback() -> bool:
    return os.environ.get("SPEECHOS_WAKE_FALLBACK", "").lower() in (
        "1",
        "true",
        "yes",
        "stt",
    )


def _load_oww_model():
    from openwakeword import utils as oww_utils
    from openwakeword.model import Model

    cfg = load_config()
    models: List[str] = cfg.get("wake_models") or ["hey_jarvis"]
    framework = os.environ.get(
        "SPEECHOS_WAKE_FRAMEWORK",
        cfg.get("wake_inference_framework", "tflite"),
    )
    # Normalize legacy config that used filenames instead of MODELS keys
    models = [
        m.replace("hey_jarvis_v0.1", "hey_jarvis").replace("_v0.1", "")
        for m in models
    ]

    try:
        oww_utils.download_models(model_names=models)
    except Exception as e:
        print(f"Wake model download warning: {e}")

    for fw in (framework, "onnx" if framework == "tflite" else "tflite"):
        try:
            return Model(wakeword_models=models, inference_framework=fw)
        except Exception as e:
            last_err = e
            print(f"Wake load failed ({fw}): {e}")
    fallback = ["hey_jarvis"]
    print(f"Wake models {models} unavailable; trying {fallback}")
    oww_utils.download_models(model_names=fallback)
    for fw in ("tflite", "onnx"):
        try:
            return Model(wakeword_models=fallback, inference_framework=fw)
        except Exception as e:
            last_err = e
    raise RuntimeError(f"Could not load wake word model: {last_err}")


def wait_for_wake(
    *,
    on_tick: Optional[Callable[[], None]] = None,
    poll_interval: float = 0.01,
) -> bool:
    """
    Block until wake word detected. Returns True on wake, False on KeyboardInterrupt path.
    Uses openWakeWord; set SPEECHOS_WAKE_FALLBACK=stt for transcript-based wake.
    """
    if _use_stt_fallback():
        return _wait_for_wake_stt()

    threshold = float(
        os.environ.get(
            "SPEECHOS_WAKE_THRESHOLD",
            str(load_config().get("wake_threshold", 0.5)),
        )
    )

    try:
        import pyaudio
    except ImportError:
        print("PyAudio not found; using STT wake fallback.")
        return _wait_for_wake_stt()

    try:
        oww = _load_oww_model()
    except Exception as e:
        print(f"openWakeWord init failed ({e}); using STT wake fallback.")
        return _wait_for_wake_stt()

    pa = pyaudio.PyAudio()
    stream = pa.open(
        format=pyaudio.paInt16,
        channels=1,
        rate=SAMPLE_RATE,
        input=True,
        frames_per_buffer=CHUNK_SAMPLES,
    )

    print('Sleeping — say "Jarvis" to wake...')
    try:
        while True:
            pcm = stream.read(CHUNK_SAMPLES, exception_on_overflow=False)
            scores = oww.predict(pcm)
            for name, score in scores.items():
                if score >= threshold:
                    print(f"Wake detected ({name}: {score:.2f})")
                    return True
            if on_tick:
                on_tick()
            time.sleep(poll_interval)
    finally:
        stream.stop_stream()
        stream.close()
        pa.terminate()


def _wait_for_wake_stt(timeout: float = 3.0) -> bool:
    """Short listen cycles until transcript contains wake phrase."""
    recognizer = sr.Recognizer()
    print('Sleeping (STT fallback) — say "Jarvis"...')
    with sr.Microphone(sample_rate=SAMPLE_RATE) as source:
        recognizer.adjust_for_ambient_noise(source, duration=0.3)
        while True:
            try:
                audio = recognizer.listen(source, timeout=timeout, phrase_time_limit=4)
                text = recognizer.recognize_google(audio)
                if text and is_wake_in_transcript(text):
                    print(f"Wake (STT): {text}")
                    return True
            except sr.WaitTimeoutError:
                continue
            except sr.UnknownValueError:
                continue
            except Exception as e:
                print(f"Wake STT error: {e}")
                time.sleep(0.5)


def wait_for_wake_once() -> bool:
    """Single wake wait; respects SPEECHOS_SKIP_WAKE=1 for dev/testing."""
    if os.environ.get("SPEECHOS_SKIP_WAKE", "").lower() in ("1", "true", "yes"):
        return True
    return wait_for_wake()
