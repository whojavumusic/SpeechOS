"""Process monitoring and restart functionality for the pipeline."""

from __future__ import annotations

import time
from multiprocessing import Process
from typing import Callable, Optional


class ProcessWatchdog:
    """Monitors a process and automatically restarts it if it crashes.
    
    This implements the watchdog pattern from the design document, providing
    fault tolerance by detecting process crashes and attempting restarts
    with configurable delays and maximum restart limits.
    """
    
    def __init__(
        self,
        process: Process,
        target: Callable,
        args: tuple = (),
        name: str = "",
        restart_delay: float = 5.0,
        max_restarts: int = 3,
        on_crash_callback: Optional[Callable[[str], None]] = None,
    ):
        """Initialize a watchdog for a process.
        
        Args:
            process: The Process instance to monitor.
            target: The target function to call when restarting.
            args: Arguments to pass to the target function on restart.
            name: Human-readable name for logging.
            restart_delay: Seconds to wait before attempting restart.
            max_restarts: Maximum number of restart attempts before giving up.
            on_crash_callback: Optional callback when process crashes.
        """
        self._process = process
        self._target = target
        self._args = args
        self._name = name or process.name
        self._restart_delay = restart_delay
        self._max_restarts = max_restarts
        self._on_crash_callback = on_crash_callback
        self._restart_count = 0
        self._last_start_time = time.time()
        self._running = False
    
    @property
    def process(self) -> Process:
        return self._process
    
    @property
    def name(self) -> str:
        return self._name
    
    @property
    def restart_count(self) -> int:
        return self._restart_count
    
    @property
    def is_alive(self) -> bool:
        return self._process.is_alive()
    
    def start(self) -> None:
        """Start the monitored process."""
        self._last_start_time = time.time()
        self._running = True
        self._process.start()
        print(f"[Watchdog] Process '{self._name}' started")
    
    def stop(self) -> None:
        """Stop monitoring and terminate the process."""
        self._running = False
        if self._process.is_alive():
            self._process.join(timeout=5.0)
            if self._process.is_alive():
                self._process.terminate()
                self._process.join(timeout=1.0)
        print(f"[Watchdog] Process '{self._name}' stopped")
    
    def monitor(self) -> bool:
        """Check if the process is alive and restart if needed.
        
        Returns:
            True if the process is running or was successfully restarted.
            False if the process has exceeded max restarts and should be considered failed.
        """
        if not self._running:
            return False
        
        if self._process.is_alive():
            return True
        
        # Process has stopped - check if we should restart
        if not self._should_restart():
            print(f"[Watchdog] Process '{self._name}' crashed too many times ({self._restart_count}/{self._max_restarts})")
            if self._on_crash_callback:
                self._on_crash_callback(self._name)
            return False
        
        # Attempt restart
        self._restart()
        return True
    
    def _should_restart(self) -> bool:
        """Determine if the process should be restarted.
        
        Don't restart if:
        - Max restarts exceeded
        - Process crashed immediately (within 1 second of start)
        """
        if self._restart_count >= self._max_restarts:
            return False
        
        # Don't restart if it crashed immediately (indicates startup error)
        time_since_start = time.time() - self._last_start_time
        if time_since_start < 1.0:
            print(f"[Watchdog] Process '{self._name}' crashed immediately, not restarting")
            return False
        
        return True
    
    def _restart(self) -> None:
        """Restart the process after a delay."""
        self._restart_count += 1
        
        print(f"[Watchdog] Restarting process '{self._name}' (attempt {self._restart_count}/{self._max_restarts})")
        
        # Wait for restart delay
        time.sleep(self._restart_delay)
        
        # Create new process with same target and args
        self._process = Process(
            target=self._target,
            args=self._args,
            name=self._name,
            daemon=True,
        )
        
        # Start the new process
        self._last_start_time = time.time()
        self._process.start()
        print(f"[Watchdog] Process '{self._name}' restarted successfully")
    
    def get_stats(self) -> dict:
        """Get watchdog statistics."""
        return {
            "name": self._name,
            "is_alive": self._process.is_alive(),
            "restart_count": self._restart_count,
            "max_restarts": self._max_restarts,
            "last_start_time": self._last_start_time,
            "uptime_seconds": time.time() - self._last_start_time if self._process.is_alive() else 0,
        }