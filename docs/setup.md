# SpeechOS Setup Guide

This document provides detailed setup instructions for SpeechOS, including
all dependencies, configuration options, and troubleshooting steps.

## Prerequisites

- macOS (Apple Silicon recommended for MLX backends)
- Python 3.10+
- [Ollama](https://ollama.ai) for agent planning and vision
- PortAudio (for PyAudio)

## Installation

### 1. Clone and Virtual Environment

```bash
git clone https://github.com/yourusername/SpeechOS.git
cd SpeechOS
python3 -m venv .venv
source .venv/bin/activate
```

### 2. Install Dependencies

For macOS (Apple Silicon):
```bash
pip install -r requirements-macos.txt
```

For other platforms:
```bash
pip install -r requirements.txt
```

### 3. Download Wake Word Models

```bash
python scripts/download_wake_model.py
```

This downloads the "hey_jarvis" openWakeWord model.

### 4. Pull Ollama Models

```bash
# Agent planner (lightweight, fast)
ollama pull llama3.2:3b

# Screen vision (for screen reading)
ollama pull qwen2.5vl:7b

# Fallback vision model
ollama pull llava:7b

# Ensure Ollama is running
ollama serve
```

### 5. Configure Environment

```bash
# Required
export OLLAMA_MODEL=llama3.2:3b

# Optional - performance tuning
export SPEECHOS_PREWARM_TTS=1
export SPEECHOS_PREWARM_PLANNER=1
```

### 6. Run

Standard mode:
```bash
python main.py
```

Multi-process mode (experimental):
```bash
python main_multiprocessing.py
```

## Development Mode

Without wake word (auto-wake):
```bash
export SPEECHOS_SKIP_WAKE=1
python main.py
```

Rules only (no agent):
```bash
export SPEECHOS_AGENT_ENABLED=0
python main.py
```

## Configuration

### Environment Variables

All configuration is done via environment variables. See the README for the
full list. Key variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `OLLAMA_MODEL` | `llama3.2:3b` | Agent planner model |
| `SPEECH_BACKEND` | `auto` | STT backend selection |
| `TTS_BACKEND` | `kokoro` | TTS backend selection |
| `SPEECHOS_SKIP_WAKE` | - | Dev: auto-wake |

### Config Files

- `config/jarvis.json` - Wake/sleep phrases, session timeout
- `config/app_aliases.json` - Application name aliases
- `config/web_apps.json` - Web application URLs
- `config/pipeline.json` - Multi-process pipeline configuration

## Running Tests

```bash
# Run all tests
python -m unittest discover -s tests -v

# Run specific test file
python -m unittest tests.test_planner -v

# Run with coverage
pip install coverage
coverage run -m unittest discover -s tests
coverage report
```

## Troubleshooting

### PyAudio Installation

If you get PyAudio errors:
```bash
brew install portaudio
pip install pyaudio
```

### Kokoro TTS

If Kokoro is not available:
```bash
bash scripts/install_kokoro.sh
```

### STT Backend Selection

Set `SPEECH_BACKEND` explicitly:
```bash
export SPEECH_BACKEND=parakeet-mlx  # Default on Mac
export SPEECH_BACKEND=mlx           # Fallback Whisper
export SPEECH_BACKEND=parakeet      # Remote GPU server
```

### Disable Voice Confirmation

For development, you can disable voice confirmation for destructive actions:
```bash
export SPEECHOS_CONFIRMATION_ENABLED=0
python main.py
```

### Reset Session

If the assistant gets stuck, you can force a session timeout:
```bash
export SPEECHOS_SESSION_TIMEOUT_SEC=10
python main.py  # Session will timeout quickly