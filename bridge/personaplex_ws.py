"""
PersonaPlex converse-mode bridge (GPU moshi.server).

PersonaPlex uses HTTPS WebSocket on port 8998 with Opus audio — not suitable
for the command hot path. This module provides a minimal placeholder for
converse mode; wire to moshi.client when running full duplex.

Environment:
  PERSONAPLEX_WS_URL — e.g. wss://gpu-host:8998
  SPEECHOS_MODE — command (default) | converse
"""

from __future__ import annotations

import os

PERSONAPLEX_WS_URL = os.environ.get("PERSONAPLEX_WS_URL", "wss://127.0.0.1:8998")


def converse_mode_enabled() -> bool:
    return os.environ.get("SPEECHOS_MODE", "command").lower() == "converse"


def connect_converse() -> None:
    """Start converse session (stub — integrate moshi Web UI client later)."""
    if not converse_mode_enabled():
        return
    print(
        f"Converse mode: connect to PersonaPlex at {PERSONAPLEX_WS_URL} "
        "(open Web UI or implement moshi WebSocket client)."
    )
