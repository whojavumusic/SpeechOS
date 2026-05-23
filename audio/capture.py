"""Microphone capture with WebRTC VAD end-of-utterance detection."""

from __future__ import annotations

from collections import deque
import os
import time
from dataclasses import dataclass
from typing import Optional

import pyaudio
import webrtcvad

SAMPLE_RATE = 16000
FRAME_MS = 30
FRAME_BYTES = int(SAMPLE_RATE * FRAME_MS / 1000) * 2
SILENCE_MS = int(os.environ.get("SPEECHOS_SILENCE_MS", "360"))
MAX_UTTERANCE_MS = int(os.environ.get("SPEECHOS_MAX_UTTERANCE_MS", "4000"))
LISTEN_TIMEOUT_MS = int(os.environ.get("SPEECHOS_LISTEN_TIMEOUT_MS", "2500"))
PRE_ROLL_MS = int(os.environ.get("SPEECHOS_PRE_ROLL_MS", "240"))
MIN_SPEECH_MS = int(os.environ.get("SPEECHOS_MIN_SPEECH_MS", "120"))
VAD_AGGRESSIVENESS = int(os.environ.get("SPEECHOS_VAD_AGGRESSIVENESS", "2"))


@dataclass
class CaptureResult:
    pcm_bytes: bytes
    sample_rate: int
    capture_ms: float
    had_speech: bool


def has_speech_in_pcm(pcm_bytes: bytes, sample_rate: int = SAMPLE_RATE) -> bool:
    vad = webrtcvad.Vad(VAD_AGGRESSIVENESS)
    frame_size = int(sample_rate * FRAME_MS / 1000) * 2
    for start in range(0, len(pcm_bytes) - frame_size + 1, frame_size):
        frame = pcm_bytes[start : start + frame_size]
        if vad.is_speech(frame, sample_rate):
            return True
    return False


def capture_utterance(timeout: float = 5.0) -> Optional[CaptureResult]:
    """
    Record until silence after speech or max duration.
    Returns PCM int16 mono 16 kHz or None on timeout/no speech.
    """
    start = time.perf_counter()
    vad = webrtcvad.Vad(VAD_AGGRESSIVENESS)
    frame_samples = int(SAMPLE_RATE * FRAME_MS / 1000)
    silence_frames_needed = max(1, SILENCE_MS // FRAME_MS)
    max_frames = max(1, MAX_UTTERANCE_MS // FRAME_MS)
    timeout_frames = max(1, int((timeout * 1000) // FRAME_MS))
    timeout_frames = min(timeout_frames, max(1, LISTEN_TIMEOUT_MS // FRAME_MS))
    pre_roll_frames = max(0, PRE_ROLL_MS // FRAME_MS)
    min_speech_frames = max(1, MIN_SPEECH_MS // FRAME_MS)

    audio = pyaudio.PyAudio()
    stream = None
    frames: list[bytes] = []
    pre_roll: deque[bytes] = deque(maxlen=pre_roll_frames)
    silence_frames = 0
    speech_frames = 0
    total_frames = 0
    triggered = False

    print("Listening...")
    try:
        stream = audio.open(
            format=pyaudio.paInt16,
            channels=1,
            rate=SAMPLE_RATE,
            input=True,
            frames_per_buffer=frame_samples,
        )

        while total_frames < max_frames:
            frame = stream.read(frame_samples, exception_on_overflow=False)
            total_frames += 1
            is_speech = vad.is_speech(frame, SAMPLE_RATE)

            if not triggered:
                if is_speech:
                    triggered = True
                    frames.extend(pre_roll)
                    frames.append(frame)
                    speech_frames = 1
                    silence_frames = 0
                else:
                    pre_roll.append(frame)
                    if total_frames >= timeout_frames:
                        return None
                continue

            frames.append(frame)
            if is_speech:
                speech_frames += 1
                silence_frames = 0
            else:
                silence_frames += 1

            if (
                speech_frames >= min_speech_frames
                and silence_frames >= silence_frames_needed
            ):
                break
    finally:
        if stream is not None:
            stream.stop_stream()
            stream.close()
        audio.terminate()

    if speech_frames < min_speech_frames:
        print("VAD: no speech detected; ignoring.")
        return None

    return CaptureResult(
        pcm_bytes=b"".join(frames),
        sample_rate=SAMPLE_RATE,
        capture_ms=(time.perf_counter() - start) * 1000,
        had_speech=True,
    )
