# Multi-Process Pipeline Design for SpeechOS

## Overview

This document outlines the design for refactoring SpeechOS from a monolithic single-process architecture to a multi-process pipeline. The goal is to isolate slow or blocking operations from the critical audio thread, ensuring smooth wake word detection and audio capture even when other components are busy.

## Current Architecture (Problems)

The current `main.py` runs everything in a single process:
1. Wake word detection blocks until "Jarvis" is heard
2. Audio capture and STT run synchronously
3. LLM planning blocks the entire pipeline
4. TTS playback can interfere with audio capture

**Issues:**
- If Ollama is slow, the entire system hangs
- TTS playback can cause audio glitches
- No fault isolation - one component failure crashes everything
- Cannot parallelize independent operations

## Proposed Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                         Pipeline Manager                             │
│  - Process lifecycle management                                      │
│  - Health monitoring and watchdog                                    │
│  - Graceful shutdown and restart                                     │
└─────────────────────────────────────────────────────────────────────┘
                    │
        ┌───────────┼───────────┐
        ▼           ▼           ▼
┌──────────────┐ ┌──────────────┐ ┌──────────────┐
│  Audio Proc  │ │  Brain Proc   │ │  TTS Proc    │
│              │ │              │ │              │
│ - Wake detect│ │ - Intent route│ │ - Synthesis  │
│ - VAD        │ │ - Agent/LLM   │ │ - Playback   │
│ - Capture    │ │ - Planning    │ │ - Streaming  │
│              │ │              │ │              │
└──────────────┘ └──────────────┘ └──────────────┘
        │               │               │
        └───────────────┼───────────────┘
                        ▼
                  ┌──────────────┐
                  │  STT Proc    │
                  │              │
                  │ - Transcribe │
                  │ - Backend    │
                  │   routing    │
                  └──────────────┘
```

## Process Descriptions

### 1. Audio Process
**Responsibilities:**
- Continuous wake word detection (openWakeWord)
- VAD-based speech capture
- Audio frame buffering
- Echo cancellation coordination

**Interfaces:**
- Input: Microphone (PyAudio)
- Output: `audio_to_stt_queue` (PCM audio data)
- Output: `audio_to_brain_queue` (transcription requests)

**Key Design:**
- Highest priority process (real-time audio)
- Minimal dependencies (only PyAudio, openWakeWord, VAD)
- Never blocks on other processes
- Runs in tight loop with <15ms frame time

### 2. STT Process
**Responsibilities:**
- Speech-to-text transcription
- Backend selection and fallback
- Model residency management

**Interfaces:**
- Input: `audio_to_stt_queue` (PCM audio)
- Output: `stt_to_brain_queue` (transcribed text)
- Output: `stt_to_audio_queue` (acknowledgment)

**Key Design:**
- Can be slow without affecting audio capture
- Model loading/unloading isolated here
- Independent restart capability

### 3. Brain Process (Agent/LLM)
**Responsibilities:**
- Intent routing (rule vs agent)
- Ollama LLM planning
- Tool execution coordination
- Conversation history management

**Interfaces:**
- Input: `stt_to_brain_queue` (transcribed text)
- Input: `audio_to_brain_queue` (direct commands)
- Output: `brain_to_tts_queue` (response text)
- Output: `brain_to_audio_queue` (command results)

**Key Design:**
- Handles all LLM blocking
- Can timeout and fall back to heuristics
- Maintains session state

### 4. TTS Process
**Responsibilities:**
- Text-to-speech synthesis
- Audio playback
- Cooldown management

**Interfaces:**
- Input: `brain_to_tts_queue` (text to speak)
- Output: `tts_to_audio_queue` (playback status)

**Key Design:**
- Streaming playback to reduce latency
- Non-blocking to main pipeline
- Cooldown coordination with audio process

## Inter-Process Communication

### Queue Structure
```python
# queues.py
from multiprocessing import Queue
from dataclasses import dataclass
from typing import Optional, Dict, Any
from enum import Enum

class MessageType(Enum):
    AUDIO_PCM = "audio_pcm"
    TRANSCRIPTION = "transcription"
    COMMAND = "command"
    RESPONSE = "response"
    TTS_REQUEST = "tts_request"
    TTS_COMPLETE = "tts_complete"
    HEALTH_CHECK = "health_check"
    SHUTDOWN = "shutdown"

@dataclass
class PipelineMessage:
    type: MessageType
    payload: Dict[str, Any]
    timestamp: float
    source: str
    correlation_id: Optional[str] = None  # For request/response tracking
```

### Queue Names
- `audio_to_stt_queue` - PCM audio for transcription
- `stt_to_brain_queue` - Transcribed text
- `brain_to_tts_queue` - Text to synthesize
- `tts_to_audio_queue` - TTS playback status
- `audio_to_brain_queue` - Direct commands (bypass STT)
- `brain_to_audio_queue` - Command execution results
- `health_queue` - Inter-process health checks

## Process Lifecycle Management

### Startup Sequence
1. Pipeline Manager creates all queues
2. Starts each process in order: Audio → STT → Brain → TTS
3. Each process signals "ready" on health queue
4. Manager confirms all processes healthy before proceeding

### Shutdown Sequence
1. Manager sends SHUTDOWN message to all processes
2. Each process finishes current work and exits cleanly
3. Manager joins all processes with timeout
4. Force kill if timeout exceeded

### Watchdog/Restart
```python
class ProcessWatchdog:
    def __init__(self, process, restart_delay=5.0, max_restarts=3):
        self.process = process
        self.restart_delay = restart_delay
        self.max_restarts = max_restarts
        self.restart_count = 0
        self.last_start_time = time.time()
    
    def monitor(self):
        if not self.process.is_alive():
            if self.should_restart():
                self.restart()
            else:
                raise RuntimeError(f"Process {self.process.name} failed too many times")
    
    def should_restart(self) -> bool:
        # Don't restart if it crashed immediately (indicates startup error)
        if time.time() - self.last_start_time < 1.0:
            return False
        return self.restart_count < self.max_restarts
```

## Error Handling

### Process Crashes
- Watchdog detects crash and attempts restart
- After max restarts, entire pipeline shuts down gracefully
- Error details logged for debugging

### Message Timeouts
- Each message has a TTL (time-to-live)
- Stale messages are discarded
- Prevents processing outdated commands

### Queue Overflow
- Bounded queue sizes prevent memory exhaustion
- Audio queue: 10 seconds of audio max
- Other queues: 100 messages max
- Overflow triggers warning and message drop

## Configuration

```python
# config/pipeline.json
{
    "processes": {
        "audio": {
            "priority": "high",
            "stack_size": "2MB",
            "watchdog": {
                "enabled": true,
                "max_restarts": 5,
                "restart_delay": 2.0
            }
        },
        "stt": {
            "priority": "normal",
            "watchdog": {
                "enabled": true,
                "max_restarts": 3,
                "restart_delay": 5.0
            }
        },
        "brain": {
            "priority": "normal",
            "watchdog": {
                "enabled": true,
                "max_restarts": 3,
                "restart_delay": 5.0
            }
        },
        "tts": {
            "priority": "normal",
            "watchdog": {
                "enabled": true,
                "max_restarts": 3,
                "restart_delay": 3.0
            }
        }
    },
    "queues": {
        "audio_to_stt": {"max_size": 50},  # 50 audio frames
        "stt_to_brain": {"max_size": 10},
        "brain_to_tts": {"max_size": 10},
        "health": {"max_size": 100}
    }
}
```

## Implementation Files

### New Files to Create
- `pipeline/__init__.py` - Pipeline package
- `pipeline/manager.py` - Pipeline lifecycle management
- `pipeline/queues.py` - Queue definitions and message types
- `pipeline/audio_process.py` - Audio process implementation
- `pipeline/stt_process.py` - STT process implementation
- `pipeline/brain_process.py` - Brain process implementation
- `pipeline/tts_process.py` - TTS process implementation
- `pipeline/watchdog.py` - Process monitoring and restart
- `pipeline/config.py` - Pipeline configuration

### Modified Files
- `main.py` - Use pipeline instead of direct calls
- `audio/wake.py` - Adapt for process-based operation
- `audio/listen.py` - Adapt for process-based operation
- `tts.py` - Adapt for process-based operation

## Migration Strategy

### Phase 1: Preparation
1. Extract process logic into separate functions
2. Define clear interfaces between components
3. Add correlation IDs for request tracking
4. Implement queue-based communication wrappers

### Phase 2: Gradual Migration
1. Start with TTS process (least critical)
2. Add STT process
3. Add Brain process
4. Finally, Audio process (most critical)

### Phase 3: Testing
1. Unit tests for each process
2. Integration tests for queue communication
3. Stress tests for watchdog behavior
4. Performance benchmarks

## Performance Considerations

### Latency Budgets
- Audio frame processing: <15ms
- Wake word detection: <10ms per frame
- STT transcription: 500-2000ms (isolated)
- LLM planning: 1000-5000ms (isolated)
- TTS synthesis: 200-1000ms (isolated)

### Memory Usage
- Each process has separate memory space
- Models loaded only in required processes
- Shared memory for large audio buffers (optional optimization)

### CPU Affinity (Optional)
- Audio process pinned to performance cores
- Other processes can use efficiency cores
- Reduces context switching overhead

## Benefits

1. **Fault Isolation**: One process crash doesn't crash entire system
2. **Responsiveness**: Audio capture never blocked by slow LLM
3. **Parallelism**: STT and TTS can run concurrently
4. **Scalability**: Can distribute processes across machines
5. **Debugging**: Easier to profile individual components
6. **Testing**: Can mock individual processes

## Risks and Mitigations

| Risk | Mitigation |
|------|------------|
| Increased complexity | Comprehensive documentation and tests |
| Inter-process communication overhead | Use shared memory for large data |
| Process synchronization issues | Clear message protocols and timeouts |
| Higher memory usage | Model residency management per process |
| Debugging difficulty | Structured logging with correlation IDs |

## Future Enhancements

1. **Distributed Pipeline**: Run processes on different machines
2. **Dynamic Scaling**: Spawn multiple STT processes under load
3. **Hot Reload**: Update processes without full restart
4. **Metrics Collection**: Per-process performance monitoring
5. **Adaptive Priorities**: Adjust process priorities based on load