"""Multi-process pipeline package for SpeechOS.

This package implements a multi-process pipeline architecture for SpeechOS,
isolating audio capture, STT, agent planning, and TTS into separate processes
for improved responsiveness and fault tolerance.
"""

from pipeline.queues import PipelineMessage, MessageType, create_queues
from pipeline.manager import PipelineManager
from pipeline.watchdog import ProcessWatchdog

__all__ = [
    "PipelineMessage",
    "MessageType",
    "create_queues",
    "PipelineManager",
    "ProcessWatchdog",
]