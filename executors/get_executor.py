from __future__ import annotations

import sys

from executors.mac import MacExecutor

try:
    from executors.linux import LinuxExecutor
except Exception:
    LinuxExecutor = None  # type: ignore


def get_executor():
    """Return an executor instance appropriate for the current platform."""
    if sys.platform == "darwin":
        return MacExecutor()
    if sys.platform.startswith("linux") and LinuxExecutor is not None:
        return LinuxExecutor()
    # Fallback to MacExecutor to avoid None in environments where platform
    # detection may vary; callers should handle unsupported actions gracefully.
    return MacExecutor()
