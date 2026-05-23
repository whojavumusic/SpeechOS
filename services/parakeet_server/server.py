#!/usr/bin/env python3
"""
Parakeet STT WebSocket server for SpeechOS (GPU host).

Protocol (Mac client):
  - JSON {"type": "session_start"}
  - binary frames: int16 PCM mono 16 kHz (100 ms chunks typical)
  - JSON {"type": "session_end"}
  - server -> {"type": "partial"|"final", "text": "..."}

Environment:
  PARAKEET_HOST, PARAKEET_PORT (default 8765)
  PARAKEET_ASR_MODEL (default nvidia/multitalker-parakeet-streaming-0.6b-v1)
  PARAKEET_DIAR_MODEL (default nvidia/diar_streaming_sortformer_4spk-v2.1)
  PARAKEET_DEV_MODE=1 — use faster-whisper CPU batch when NeMo unavailable
"""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
import wave
from typing import Optional

HOST = os.environ.get("PARAKEET_HOST", "0.0.0.0")
PORT = int(os.environ.get("PARAKEET_PORT", "8765"))
SAMPLE_RATE = 16000
DEV_MODE = os.environ.get("PARAKEET_DEV_MODE", "").lower() in ("1", "true", "yes")

_asr_engine: Optional["AsrEngine"] = None


class AsrEngine:
    """Transcribe a complete utterance WAV path."""

    def transcribe_file(self, wav_path: str) -> str:
        raise NotImplementedError


class NeMoMultitalkerEngine(AsrEngine):
    def __init__(self) -> None:
        import torch
        from nemo.collections.asr.models import ASRModel
        from nemo.collections.asr.models.sortformer_diar_models import SortformerEncLabelModel

        asr_name = os.environ.get(
            "PARAKEET_ASR_MODEL", "nvidia/multitalker-parakeet-streaming-0.6b-v1"
        )
        diar_name = os.environ.get(
            "PARAKEET_DIAR_MODEL", "nvidia/diar_streaming_sortformer_4spk-v2.1"
        )
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        print(f"Loading ASR {asr_name} on {device}...")
        self.asr = ASRModel.from_pretrained(asr_name).eval().to(device)
        print(f"Loading diarization {diar_name}...")
        self.diar = SortformerEncLabelModel.from_pretrained(diar_name).eval().to(device)
        self.device = device

    def transcribe_file(self, wav_path: str) -> str:
        import torch

        hypotheses = self.asr.transcribe([wav_path], batch_size=1)
        if not hypotheses:
            return ""
        text = hypotheses[0].text if hasattr(hypotheses[0], "text") else str(hypotheses[0])
        return text.strip()


class FasterWhisperDevEngine(AsrEngine):
    def __init__(self) -> None:
        from faster_whisper import WhisperModel

        model_size = os.environ.get("PARAKEET_DEV_MODEL", "base.en")
        print(f"DEV_MODE: using faster-whisper {model_size}")
        self.model = WhisperModel(model_size, device="cpu", compute_type="int8")

    def transcribe_file(self, wav_path: str) -> str:
        segments, _ = self.model.transcribe(wav_path, beam_size=1)
        return " ".join(s.text.strip() for s in segments).strip()


def get_engine() -> AsrEngine:
    global _asr_engine
    if _asr_engine is not None:
        return _asr_engine
    if DEV_MODE:
        _asr_engine = FasterWhisperDevEngine()
        return _asr_engine
    try:
        _asr_engine = NeMoMultitalkerEngine()
        return _asr_engine
    except ImportError as e:
        print(f"NeMo not available ({e}); falling back to DEV_MODE faster-whisper.")
        _asr_engine = FasterWhisperDevEngine()
        return _asr_engine


def pcm_to_wav(pcm: bytes, path: str) -> None:
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm)


async def handle_client(websocket) -> None:
    engine = get_engine()
    pcm_buffer = bytearray()

    async for message in websocket:
        if isinstance(message, str):
            try:
                data = json.loads(message)
            except json.JSONDecodeError:
                continue
            msg_type = data.get("type")
            if msg_type == "session_start":
                pcm_buffer.clear()
                await websocket.send(json.dumps({"type": "ready"}))
            elif msg_type == "session_end":
                if len(pcm_buffer) < SAMPLE_RATE // 10:
                    await websocket.send(json.dumps({"type": "final", "text": ""}))
                    continue
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                    wav_path = tmp.name
                try:
                    pcm_to_wav(bytes(pcm_buffer), wav_path)
                    loop = asyncio.get_event_loop()
                    text = await loop.run_in_executor(
                        None, engine.transcribe_file, wav_path
                    )
                finally:
                    try:
                        os.unlink(wav_path)
                    except OSError:
                        pass
                pcm_buffer.clear()
                if text:
                    await websocket.send(
                        json.dumps({"type": "partial", "text": text})
                    )
                await websocket.send(json.dumps({"type": "final", "text": text}))
        elif isinstance(message, bytes):
            pcm_buffer.extend(message)


async def main() -> None:
    import websockets

    print(f"Parakeet STT server on ws://{HOST}:{PORT}")
    get_engine()
    async with websockets.serve(handle_client, HOST, PORT, max_size=10 * 1024 * 1024):
        await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())
