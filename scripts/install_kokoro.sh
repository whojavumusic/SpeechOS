#!/bin/bash
set -e

# Installer for Kokoro-82M TTS
# Usage: bash scripts/install_kokoro.sh

echo "Setting up Kokoro-82M TTS environment..."
PY=${PY:-python3}

# Create virtualenv if not present
if [ ! -d .venv ]; then
  echo "Creating virtualenv .venv"
  $PY -m venv .venv
fi

source .venv/bin/activate

pip install --upgrade pip

# Install Kokoro and audio dependencies
pip install --upgrade "kokoro>=0.9.4" "misaki[en]" soundfile numpy

if command -v brew >/dev/null 2>&1 && ! command -v espeak-ng >/dev/null 2>&1; then
  echo "Installing espeak-ng with Homebrew..."
  brew install espeak-ng
fi

echo "To pre-download/test Kokoro run: python -c \"from kokoro import KPipeline; KPipeline(lang_code='a')\""

echo "Installation complete. Set TTS_BACKEND=kokoro and run start.sh to use Kokoro-82M."
