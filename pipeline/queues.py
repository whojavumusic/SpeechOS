"""Queue definitions and message types for the multi-process pipeline."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from multiprocessing import Queue
from typing import Any, Dict, Optional


class MessageType(Enum):
    """Message types for inter-process communication."""
    
    # Audio → STT
    AUDIO_PCM = "audio_pcm"
    
    # STT → Brain
    TRANSCRIPTION = "transcription"
    
    # Audio → Brain (direct commands, bypass STT)
    COMMAND = "command"
    
    # Brain → TTS
    TTS_REQUEST = "tts_request"
    
    # TTS → Audio (playback status)
    TTS_COMPLETE = "tts_complete"
    
    # Brain → Audio (command execution results)
    RESPONSE = "response"
    
    # System messages
    HEALTH_CHECK = "health_check"
    SHUTDOWN = "shutdown"
    METRICS = "metrics"
    ERROR = "error"


@dataclass
class PipelineMessage:
    """Message structure for inter-process communication.
    
    Each message includes a timestamp and optional correlation_id for
    tracking requests through the pipeline and calculating latency.
    """
    
    type: MessageType
    payload: Dict[str, Any]
    timestamp: float = field(default_factory=time.time)
    source: str = ""
    correlation_id: Optional[str] = None
    ttl_seconds: float = 30.0  # Time-to-live for message validity
    
    def is_expired(self) -> bool:
        """Check if this message has exceeded its TTL."""
        return (time.time() - self.timestamp) > self.ttl_seconds
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert message to dictionary for queue serialization."""
        return {
            "type": self.type.value,
            "payload": self.payload,
            "timestamp": self.timestamp,
            "source": self.source,
            "correlation_id": self.correlation_id,
            "ttl_seconds": self.ttl_seconds,
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PipelineMessage":
        """Create a PipelineMessage from a dictionary."""
        return cls(
            type=MessageType(data["type"]),
            payload=data["payload"],
            timestamp=data.get("timestamp", time.time()),
            source=data.get("source", "unknown"),
            correlation_id=data.get("correlation_id"),
            ttl_seconds=data.get("ttl_seconds", 30.0),
        )
    
    def with_updated_timestamp(self) -> "PipelineMessage":
        """Return a copy with updated timestamp."""
        return PipelineMessage(
            type=self.type,
            payload=self.payload,
            timestamp=time.time(),
            source=self.source,
            correlation_id=self.correlation_id,
            ttl_seconds=self.ttl_seconds,
        )


@dataclass
class QueueConfig:
    """Configuration for a single queue."""
    name: str
    max_size: int = 100
    description: str = ""


# Default queue configurations
DEFAULT_QUEUES = [
    QueueConfig("audio_to_stt", max_size=50, description="PCM audio for transcription"),
    QueueConfig("stt_to_brain", max_size=10, description="Transcribed text"),
    QueueConfig("brain_to_tts", max_size=10, description="Text to synthesize"),
    QueueConfig("tts_to_audio", max_size=10, description="TTS playback status"),
    QueueConfig("audio_to_brain", max_size=10, description="Direct commands bypass STT"),
    QueueConfig("brain_to_audio", max_size=10, description="Command execution results"),
    QueueConfig("health", max_size=100, description="Inter-process health checks"),
]


class PipelineQueues:
    """Container for all pipeline queues with helper methods."""
    
    def __init__(self, queues: Optional[Dict[str, Queue]] = None):
        self._queues = queues or {}
    
    @property
    def audio_to_stt(self) -> Queue:
        return self._queues["audio_to_stt"]
    
    @property
    def stt_to_brain(self) -> Queue:
        return self._queues["stt_to_brain"]
    
    @property
    def brain_to_tts(self) -> Queue:
        return self._queues["brain_to_tts"]
    
    @property
    def tts_to_audio(self) -> Queue:
        return self._queues["tts_to_audio"]
    
    @property
    def audio_to_brain(self) -> Queue:
        return self._queues["audio_to_brain"]
    
    @property
    def brain_to_audio(self) -> Queue:
        return self._queues["brain_to_audio"]
    
    @property
    def health(self) -> Queue:
        return self._queues["health"]
    
    def get(self, name: str) -> Queue:
        """Get a queue by name."""
        return self._queues.get(name)
    
    def put_message(self, queue_name: str, message: PipelineMessage) -> None:
        """Put a message on a queue, blocking if full."""
        queue = self._queues.get(queue_name)
        if queue:
            queue.put(message.to_dict(), block=True)
    
    def get_message(self, queue_name: str, timeout: float = 1.0) -> Optional[PipelineMessage]:
        """Get a message from a queue, with timeout.
        
        Returns None if queue is empty or message is expired.
        """
        queue = self._queues.get(queue_name)
        if not queue:
            return None
        
        try:
            data = queue.get(timeout=timeout)
            message = PipelineMessage.from_dict(data)
            
            # Discard expired messages
            if message.is_expired():
                print(f"[Queues] Discarding expired message: {message.type.value}")
                return None
            
            return message
        except:
            return None
    
    def shutdown(self) -> None:
        """Signal shutdown to all processes via health queue."""
        shutdown_msg = PipelineMessage(
            type=MessageType.SHUTDOWN,
            payload={},
            source="manager",
        )
        self.put_message("health", shutdown_msg)
    
    def close_all(self) -> None:
        """Close and join all queues."""
        for queue in self._queues.values():
            queue.close()
            queue.join_thread()


def create_queues(configs: Optional[list] = None) -> PipelineQueues:
    """Create all pipeline queues with configured sizes.
    
    Args:
        configs: Optional list of QueueConfig objects. Uses defaults if None.
    
    Returns:
        PipelineQueues instance with all queues created.
    """
    if configs is None:
        configs = DEFAULT_QUEUES
    
    queues = {}
    for config in configs:
        queues[config.name] = Queue(maxsize=config.max_size)
    
    return PipelineQueues(queues)