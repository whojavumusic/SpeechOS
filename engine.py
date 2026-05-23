"""Backward-compatible dispatcher — prefer actions.registry."""

from actions.registry import execute_command

__all__ = ["execute_command"]
