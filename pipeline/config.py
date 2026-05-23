"""Configuration management for the multi-process pipeline."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ProcessConfig:
    """Configuration for a single process."""
    name: str
    priority: str = "normal"  # "high", "normal", "low"
    stack_size: str = "2MB"
    watchdog_enabled: bool = True
    watchdog_max_restarts: int = 3
    watchdog_restart_delay: float = 5.0
    
    @classmethod
    def from_dict(cls, name: str, data: Dict[str, Any]) -> "ProcessConfig":
        watchdog = data.get("watchdog", {})
        return cls(
            name=name,
            priority=data.get("priority", "normal"),
            stack_size=data.get("stack_size", "2MB"),
            watchdog_enabled=watchdog.get("enabled", True),
            watchdog_max_restarts=watchdog.get("max_restarts", 3),
            watchdog_restart_delay=watchdog.get("restart_delay", 5.0),
        )


@dataclass
class QueueConfig:
    """Configuration for a single queue."""
    name: str
    max_size: int = 100
    
    @classmethod
    def from_dict(cls, name: str, data: Dict[str, Any]) -> "QueueConfig":
        return cls(
            name=name,
            max_size=data.get("max_size", 100),
        )


@dataclass
class PipelineConfig:
    """Top-level pipeline configuration."""
    processes: Dict[str, ProcessConfig] = field(default_factory=dict)
    queues: Dict[str, QueueConfig] = field(default_factory=dict)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PipelineConfig":
        config = cls()
        
        # Parse process configs
        for name, proc_data in data.get("processes", {}).items():
            config.processes[name] = ProcessConfig.from_dict(name, proc_data)
        
        # Parse queue configs
        for name, queue_data in data.get("queues", {}).items():
            config.queues[name] = QueueConfig.from_dict(name, queue_data)
        
        return config
    
    @classmethod
    def from_file(cls, path: str) -> "PipelineConfig":
        """Load configuration from a JSON file."""
        if not os.path.exists(path):
            return cls.default()
        
        with open(path, "r") as f:
            data = json.load(f)
        
        return cls.from_dict(data)
    
    @classmethod
    def default(cls) -> "PipelineConfig":
        """Return default configuration matching the design document."""
        return cls(
            processes={
                "audio": ProcessConfig(
                    name="audio",
                    priority="high",
                    stack_size="2MB",
                    watchdog_enabled=True,
                    watchdog_max_restarts=5,
                    watchdog_restart_delay=2.0,
                ),
                "stt": ProcessConfig(
                    name="stt",
                    priority="normal",
                    stack_size="2MB",
                    watchdog_enabled=True,
                    watchdog_max_restarts=3,
                    watchdog_restart_delay=5.0,
                ),
                "brain": ProcessConfig(
                    name="brain",
                    priority="normal",
                    stack_size="2MB",
                    watchdog_enabled=True,
                    watchdog_max_restarts=3,
                    watchdog_restart_delay=5.0,
                ),
                "tts": ProcessConfig(
                    name="tts",
                    priority="normal",
                    stack_size="2MB",
                    watchdog_enabled=True,
                    watchdog_max_restarts=3,
                    watchdog_restart_delay=3.0,
                ),
            },
            queues={
                "audio_to_stt": QueueConfig(name="audio_to_stt", max_size=50),
                "stt_to_brain": QueueConfig(name="stt_to_brain", max_size=10),
                "brain_to_tts": QueueConfig(name="brain_to_tts", max_size=10),
                "tts_to_audio": QueueConfig(name="tts_to_audio", max_size=10),
                "audio_to_brain": QueueConfig(name="audio_to_brain", max_size=10),
                "brain_to_audio": QueueConfig(name="brain_to_audio", max_size=10),
                "health": QueueConfig(name="health", max_size=100),
            },
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert configuration to dictionary."""
        return {
            "processes": {
                name: {
                    "priority": proc.priority,
                    "stack_size": proc.stack_size,
                    "watchdog": {
                        "enabled": proc.watchdog_enabled,
                        "max_restarts": proc.watchdog_max_restarts,
                        "restart_delay": proc.watchdog_restart_delay,
                    },
                }
                for name, proc in self.processes.items()
            },
            "queues": {
                name: {"max_size": queue.max_size}
                for name, queue in self.queues.items()
            },
        }
    
    def save(self, path: str) -> None:
        """Save configuration to a JSON file."""
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            json.dump(self.to_dict(), f, indent=4)


# Default config file path
DEFAULT_CONFIG_PATH = "config/pipeline.json"


def load_config(path: Optional[str] = None) -> PipelineConfig:
    """Load pipeline configuration from file or return defaults."""
    if path is None:
        path = os.environ.get("SPEECHOS_PIPELINE_CONFIG", DEFAULT_CONFIG_PATH)
    
    return PipelineConfig.from_file(path)


def ensure_config_exists(path: Optional[str] = None) -> str:
    """Ensure the config file exists, creating with defaults if needed."""
    if path is None:
        path = os.environ.get("SPEECHOS_PIPELINE_CONFIG", DEFAULT_CONFIG_PATH)
    
    if not os.path.exists(path):
        config = PipelineConfig.default()
        config.save(path)
        print(f"[Config] Created default pipeline config at {path}")
    
    return path