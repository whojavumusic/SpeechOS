"""Action registry — dispatches parsed intents to executors."""

from __future__ import annotations

import sys
from typing import Any, Dict

from actions.catalog import canonical_action
from executors.mac import MacExecutor

_executor = MacExecutor()


def execute_command(intent: Dict[str, Any]) -> bool:
    if sys.platform != "darwin":
        print("SpeechOS executors currently support macOS only.")
        return False
    intent = dict(intent)
    intent["action"] = canonical_action(str(intent.get("action", "unknown")))
    return _executor.execute(intent)
