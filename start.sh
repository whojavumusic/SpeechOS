#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
    echo "Virtual environment not found. Run: python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements-macos.txt"
    exit 1
fi

source .venv/bin/activate

# Default to the local Apple Silicon backends. Override these env vars if needed.
export TTS_BACKEND="${TTS_BACKEND:-kokoro}"
if [ -z "${SPEECH_BACKEND:-}" ]; then
    if [ -n "${PARAKEET_WS_URL:-}" ]; then
        export SPEECH_BACKEND="parakeet"
    else
        export SPEECH_BACKEND="parakeet-mlx"
    fi
fi

python main.py
