"""WebSocket client for GPU Parakeet STT service."""

from __future__ import annotations

import asyncio
import json
import os
from typing import Optional

PARAKEET_WS_URL = os.environ.get("PARAKEET_WS_URL", "ws://127.0.0.1:8765")
WS_TIMEOUT = float(os.environ.get("PARAKEET_WS_TIMEOUT", "30"))


def transcribe_pcm(pcm_bytes: bytes, sample_rate: int = 16000) -> str:
    """Send one utterance (int16 mono PCM) and return final transcript."""
    if sample_rate != 16000:
        raise ValueError("Parakeet bridge expects 16 kHz PCM")
    try:
        return asyncio.run(_transcribe_async(pcm_bytes))
    except RuntimeError:
        # Already inside an event loop (unlikely in SpeechOS main)
        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(_transcribe_async(pcm_bytes))
        finally:
            loop.close()


async def _transcribe_async(pcm_bytes: bytes) -> str:
    import websockets

    final_text = ""
    async with websockets.connect(
        PARAKEET_WS_URL, open_timeout=5, close_timeout=5
    ) as ws:
        await ws.send(json.dumps({"type": "session_start"}))
        chunk_size = 3200  # 100 ms at 16 kHz int16
        for i in range(0, len(pcm_bytes), chunk_size):
            await ws.send(pcm_bytes[i : i + chunk_size])
        await ws.send(json.dumps({"type": "session_end"}))

        try:
            async with asyncio.timeout(WS_TIMEOUT):
                async for message in ws:
                    if not isinstance(message, str):
                        continue
                    data = json.loads(message)
                    if data.get("type") in ("partial", "final"):
                        text = (data.get("text") or "").strip()
                        if text:
                            final_text = text
                    if data.get("type") == "final":
                        break
        except AttributeError:
            # Python < 3.11
            while True:
                message = await asyncio.wait_for(ws.recv(), timeout=WS_TIMEOUT)
                if not isinstance(message, str):
                    continue
                data = json.loads(message)
                if data.get("type") in ("partial", "final"):
                    text = (data.get("text") or "").strip()
                    if text:
                        final_text = text
                if data.get("type") == "final":
                    break
    return final_text


def is_available() -> bool:
    url = os.environ.get("PARAKEET_WS_URL")
    return bool(url)
