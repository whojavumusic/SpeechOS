"""Pipeline lifecycle management for the multi-process pipeline."""

from __future__ import annotations

import time
from multiprocessing import Process
from typing import Any, Callable, Dict, List, Optional

from pipeline.config import PipelineConfig, load_config
from pipeline.queues import PipelineQueues, create_queues, PipelineMessage, MessageType
from pipeline.watchdog import ProcessWatchdog


class PipelineManager:
    """Manages the lifecycle of the multi-process pipeline.
    
    This is the main entry point for starting, monitoring, and shutting down
    the pipeline. It handles:
    - Creating and starting all processes
    - Health monitoring via watchdog
    - Graceful shutdown
    - Process restart on failure
    """
    
    def __init__(self, config: Optional[PipelineConfig] = None):
        """Initialize the pipeline manager.
        
        Args:
            config: Pipeline configuration. Uses defaults if None.
        """
        self._config = config or load_config()
        self._queues: Optional[PipelineQueues] = None
        self._watchdogs: Dict[str, ProcessWatchdog] = {}
        self._running = False
        self._start_time: Optional[float] = None
    
    @property
    def config(self) -> PipelineConfig:
        return self._config
    
    @property
    def queues(self) -> Optional[PipelineQueues]:
        return self._queues
    
    @property
    def is_running(self) -> bool:
        return self._running
    
    @property
    def uptime(self) -> float:
        """Get pipeline uptime in seconds."""
        if self._start_time is None:
            return 0.0
        return time.time() - self._start_time
    
    def create_queues(self) -> PipelineQueues:
        """Create all pipeline queues based on configuration."""
        self._queues = create_queues([
            queue_config for queue_config in self._config.queues.values()
        ])
        return self._queues
    
    def register_process(
        self,
        name: str,
        target: Callable,
        args: tuple = (),
    ) -> ProcessWatchdog:
        """Register a process with the pipeline manager.
        
        Args:
            name: Process name (must match a process config).
            target: Target function for the process.
            args: Arguments to pass to the target function.
        
        Returns:
            ProcessWatchdog instance for the registered process.
        """
        proc_config = self._config.processes.get(name)
        if not proc_config:
            raise ValueError(f"No configuration found for process '{name}'")
        
        # Create the process
        process = Process(
            target=target,
            args=args,
            name=name,
            daemon=True,
        )
        
        # Create watchdog if enabled
        if proc_config.watchdog_enabled:
            watchdog = ProcessWatchdog(
                process=process,
                target=target,
                args=args,
                name=name,
                restart_delay=proc_config.watchdog_restart_delay,
                max_restarts=proc_config.watchdog_max_restarts,
                on_crash_callback=self._on_process_crash,
            )
        else:
            watchdog = ProcessWatchdog(
                process=process,
                target=target,
                args=args,
                name=name,
                restart_delay=0,
                max_restarts=0,
            )
        
        self._watchdogs[name] = watchdog
        return watchdog
    
    def start(self) -> None:
        """Start the pipeline.
        
        Creates queues, starts all registered processes, and waits for them
        to signal readiness before returning.
        """
        if self._running:
            raise RuntimeError("Pipeline is already running")
        
        print("[Manager] Starting pipeline...")
        
        # Create queues
        self.create_queues()
        
        # Start all watchdogs
        for watchdog in self._watchdogs.values():
            watchdog.start()
        
        # Wait for all processes to be ready
        self._wait_for_ready()
        
        self._running = True
        self._start_time = time.time()
        print(f"[Manager] Pipeline started successfully (uptime: {self.uptime:.1f}s)")
    
    def stop(self, timeout: float = 10.0) -> None:
        """Stop the pipeline gracefully.
        
        Args:
            timeout: Maximum time to wait for processes to stop.
        """
        if not self._running:
            return
        
        print("[Manager] Stopping pipeline...")
        self._running = False
        
        # Send shutdown message to all processes
        if self._queues:
            self._queues.shutdown()
        
        # Stop all watchdogs
        for watchdog in self._watchdogs.values():
            watchdog.stop()
        
        # Close queues
        if self._queues:
            self._queues.close_all()
        
        print(f"[Manager] Pipeline stopped (uptime: {self.uptime:.1f}s)")
    
    def monitor(self) -> bool:
        """Monitor all processes and restart any that have crashed.
        
        Should be called periodically (e.g., in a loop) to check process health.
        
        Returns:
            True if all processes are healthy, False if any have failed permanently.
        """
        if not self._running:
            return False
        
        all_healthy = True
        for name, watchdog in self._watchdogs.items():
            if not watchdog.monitor():
                print(f"[Manager] Process '{name}' has failed permanently")
                all_healthy = False
        
        return all_healthy
    
    def get_stats(self) -> Dict[str, Any]:
        """Get pipeline statistics."""
        stats = {
            "running": self._running,
            "uptime_seconds": self.uptime,
            "processes": {},
        }
        
        for name, watchdog in self._watchdogs.items():
            stats["processes"][name] = watchdog.get_stats()
        
        return stats
    
    def _wait_for_ready(self, timeout: float = 30.0) -> None:
        """Wait for all processes to signal they are ready.
        
        Args:
            timeout: Maximum time to wait for all processes.
        """
        if not self._queues:
            raise RuntimeError("Queues not created")
        
        start = time.time()
        ready_count = 0
        expected_ready = len(self._watchdogs)
        
        print(f"[Manager] Waiting for {expected_ready} processes to be ready...")
        
        while ready_count < expected_ready and (time.time() - start) < timeout:
            try:
                msg = self._queues.get_message("health", timeout=1.0)
                if msg and msg.type == MessageType.HEALTH_CHECK:
                    print(f"[Manager]   {msg.source} process ready")
                    ready_count += 1
            except:
                pass
        
        if ready_count < expected_ready:
            raise RuntimeError(
                f"Only {ready_count}/{expected_ready} processes ready after {timeout}s"
            )
        
        print(f"[Manager] All {expected_ready} processes ready")
    
    def _on_process_crash(self, process_name: str) -> None:
        """Callback when a process crashes permanently."""
        print(f"[Manager] Process '{process_name}' has crashed permanently")
        # Could trigger alerts, logging, or cleanup here
    
    def send_message(self, queue_name: str, message: PipelineMessage) -> None:
        """Send a message to a specific queue.
        
        Args:
            queue_name: Name of the queue to send to.
            message: Message to send.
        """
        if not self._queues:
            raise RuntimeError("Queues not created")
        self._queues.put_message(queue_name, message)
    
    def get_message(self, queue_name: str, timeout: float = 1.0) -> Optional[PipelineMessage]:
        """Get a message from a specific queue.
        
        Args:
            queue_name: Name of the queue to get from.
            timeout: Maximum time to wait for a message.
        
        Returns:
            Message if available and not expired, None otherwise.
        """
        if not self._queues:
            return None
        return self._queues.get_message(queue_name, timeout)


def create_pipeline_manager(
    config: Optional[PipelineConfig] = None,
    process_funcs: Optional[Dict[str, Callable]] = None,
) -> PipelineManager:
    """Factory function to create and configure a pipeline manager.
    
    Args:
        config: Pipeline configuration.
        process_funcs: Dictionary mapping process names to their target functions.
    
    Returns:
        Configured PipelineManager ready to start.
    """
    manager = PipelineManager(config)
    
    if process_funcs:
        for name, func in process_funcs.items():
            manager.register_process(name, func)
    
    return manager