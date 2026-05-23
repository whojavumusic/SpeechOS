"""Action registry — dispatches parsed intents to executors."""

from __future__ import annotations

from typing import Any, Dict

from actions.catalog import canonical_action
from executors.get_executor import get_executor

_executor = get_executor()


def execute_command(intent: Dict[str, Any]) -> bool:
    intent = dict(intent)
    intent["action"] = canonical_action(str(intent.get("action", "unknown")))
    return _executor.execute(intent)
