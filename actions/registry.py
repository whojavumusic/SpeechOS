"""Action registry — dispatches parsed intents to executors.

Includes voice confirmation for destructive actions and metrics tracking.
"""

from __future__ import annotations

import os
from typing import Any, Dict, Optional

from actions.catalog import canonical_action, get_action
from executors.get_executor import get_executor

_executor = get_executor()

# Whether voice confirmation is enabled
_CONFIRMATION_ENABLED = os.environ.get("SPEECHOS_CONFIRMATION_ENABLED", "1").lower() in (
    "1",
    "true",
    "yes",
)


def execute_command(intent: Dict[str, Any]) -> bool:
    """Execute a command intent.
    
    Handles voice confirmation for destructive actions before execution.
    Tracks execution metrics via the observability module.
    
    Args:
        intent: The parsed intent with action, target, and args.
        
    Returns:
        True if the command was executed successfully.
    """
    intent = dict(intent)
    action_name = canonical_action(str(intent.get("action", "unknown")))
    intent["action"] = action_name
    
    # Check if action requires confirmation
    action_spec = get_action(action_name)
    if action_spec and action_spec.requires_confirmation and _CONFIRMATION_ENABLED:
        if not _ask_confirmation(action_spec, intent):
            print(f"[Registry] Action '{action_name}' cancelled by user")
            return False
    
    # Execute the command
    try:
        result = _executor.execute(intent)
        _record_metrics(action_name, result, intent)
        return result
    except Exception as e:
        print(f"[Registry] Execution error for '{action_name}': {e}")
        _record_metrics(action_name, False, intent, error=str(e))
        return False


def _ask_confirmation(action_spec, intent: Dict[str, Any]) -> bool:
    """Ask the user for voice confirmation before executing a destructive action.
    
    Returns:
        True if the user confirmed, False if denied.
    """
    try:
        from tts import speak
        
        target = intent.get("target", intent.get("args", {}).get("name", "it"))
        message = action_spec.confirmation_message.format(target=target)
        
        print(f"[Security] Voice confirmation needed: {message}")
        speak(f"I need to confirm. {message} Say yes to continue or no to cancel.", after=True)
        
        # Listen for confirmation
        from audio.listen import listen
        response = listen()
        
        if response and response.lower() in ("yes", "yeah", "sure", "okay", "confirm", "do it"):
            speak("Confirmed.", after=False)
            print(f"[Security] Action '{action_spec.name}' confirmed by user")
            return True
        else:
            speak("Action cancelled.", after=True)
            print(f"[Security] Action '{action_spec.name}' cancelled by user")
            return False
    except Exception as e:
        print(f"[Security] Confirmation prompt error (defaulting to safe): {e}")
        return False


def _record_metrics(action_name: str, success: bool, intent: Dict[str, Any], error: str = "") -> None:
    """Record execution metrics."""
    try:
        from observability.metrics import get_metrics
        metrics = get_metrics()
        metrics.increment(f"action.{action_name}.{'success' if success else 'failure'}")
        
        if error:
            metrics.increment("action.errors")
    except Exception:
        pass
