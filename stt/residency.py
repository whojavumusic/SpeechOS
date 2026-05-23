"""Model residency manager for STT backends with idle timeout unloading."""

from __future__ import annotations

import os
import threading
import time
from typing import Any, Callable, Dict, Optional


class ModelResidencyManager:
    """Manages model loading/unloading with idle timeout to control memory usage.
    
    When multiple STT models are available, they can consume significant memory.
    This manager tracks usage and unloads models after a configurable idle period,
    allowing them to be garbage collected and freeing memory.
    """

    def __init__(self, idle_timeout_sec: int = 300):
        """
        Args:
            idle_timeout_sec: Seconds of inactivity before unloading a model.
        """
        self._idle_timeout_sec = idle_timeout_sec
        self._models: Dict[str, Any] = {}
        self._last_used: Dict[str, float] = {}
        self._lock = threading.Lock()
        self._cleanup_thread: Optional[threading.Thread] = None
        self._running = False

    def start(self) -> None:
        """Start the background cleanup thread."""
        if self._running:
            return
        self._running = True
        self._cleanup_thread = threading.Thread(target=self._cleanup_loop, daemon=True)
        self._cleanup_thread.start()

    def stop(self) -> None:
        """Stop the background cleanup thread."""
        self._running = False
        if self._cleanup_thread:
            self._cleanup_thread.join(timeout=5)

    def get_or_load(
        self,
        model_key: str,
        loader_fn: Callable[[], Any],
    ) -> Any:
        """Get a model, loading it if necessary, and update last-used time.
        
        Args:
            model_key: Unique identifier for the model.
            loader_fn: Function that loads and returns the model.
            
        Returns:
            The loaded model instance.
        """
        with self._lock:
            if model_key not in self._models:
                print(f"Residency: loading model '{model_key}'")
                self._models[model_key] = loader_fn()
            self._last_used[model_key] = time.time()
            return self._models[model_key]

    def unload(self, model_key: str) -> bool:
        """Unload a specific model.
        
        Args:
            model_key: Unique identifier for the model.
            
        Returns:
            True if the model was unloaded, False if it wasn't loaded.
        """
        with self._lock:
            if model_key in self._models:
                print(f"Residency: unloading model '{model_key}'")
                del self._models[model_key]
                if model_key in self._last_used:
                    del self._last_used[model_key]
                return True
            return False

    def unload_all(self) -> None:
        """Unload all managed models."""
        with self._lock:
            keys = list(self._models.keys())
            for key in keys:
                print(f"Residency: unloading model '{key}'")
                del self._models[key]
            self._last_used.clear()

    def touch(self, model_key: str) -> None:
        """Update the last-used time for a model without loading it."""
        with self._lock:
            if model_key in self._models:
                self._last_used[model_key] = time.time()

    def is_loaded(self, model_key: str) -> bool:
        """Check if a model is currently loaded."""
        with self._lock:
            return model_key in self._models

    def get_loaded_models(self) -> list[str]:
        """Get list of currently loaded model keys."""
        with self._lock:
            return list(self._models.keys())

    def _cleanup_loop(self) -> None:
        """Background thread that periodically checks for idle models to unload."""
        while self._running:
            time.sleep(60)  # Check every minute
            self._cleanup_idle_models()

    def _cleanup_idle_models(self) -> None:
        """Unload models that haven't been used recently."""
        now = time.time()
        with self._lock:
            to_unload = []
            for key, last_used in self._last_used.items():
                if now - last_used > self._idle_timeout_sec:
                    to_unload.append(key)
            
            for key in to_unload:
                print(f"Residency: unloading idle model '{key}'")
                del self._models[key]
                del self._last_used[key]


# Global residency manager instance
_residency_manager: Optional[ModelResidencyManager] = None
_manager_lock = threading.Lock()


def get_residency_manager() -> ModelResidencyManager:
    """Get or create the global residency manager instance."""
    global _residency_manager
    with _manager_lock:
        if _residency_manager is None:
            idle_timeout = int(
                os.environ.get("SPEECHOS_STT_IDLE_TIMEOUT_SEC", "300")
            )
            _residency_manager = ModelResidencyManager(idle_timeout_sec=idle_timeout)
            _residency_manager.start()
        return _residency_manager


def shutdown_residency_manager() -> None:
    """Shutdown and cleanup the global residency manager."""
    global _residency_manager
    with _manager_lock:
        if _residency_manager is not None:
            _residency_manager.stop()
            _residency_manager.unload_all()
            _residency_manager = None