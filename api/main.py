from __future__ import annotations

import os
from typing import Optional

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

from intent.router import route as route_utterance

API_TOKEN = os.environ.get("SPEECHOS_API_TOKEN", "")

app = FastAPI(title="SpeechOS API")


class ExecuteRequest(BaseModel):
    utterance: str
    audio_device_id: Optional[str] = None


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/execute")
def execute(req: ExecuteRequest, authorization: Optional[str] = Header(None)):
    """Execute an utterance and return routing + placeholder action/result.

    Auth: if `SPEECHOS_API_TOKEN` is set, require header `Authorization: Bearer <token>`.
    """
    if API_TOKEN:
        if not authorization or authorization != f"Bearer {API_TOKEN}":
            raise HTTPException(status_code=401, detail="Unauthorized")

    route = route_utterance(req.utterance)
    return {
        "intent": {"mode": route.mode, "text": route.text, "reason": route.reason},
        "action": None,
        "result": None,
        "spoken_response": None,
    }
