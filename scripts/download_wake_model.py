#!/usr/bin/env python3
"""Download openWakeWord pretrained models into the package cache."""

from __future__ import annotations

import sys


def main() -> int:
    try:
        from openwakeword import utils as oww_utils
        from openwakeword.model import Model

        # Model keys from openwakeword.MODELS (not filenames like hey_jarvis_v0.1.onnx)
        models = sys.argv[1:] or ["hey_jarvis"]
        print(f"Downloading wake models: {models}")
        oww_utils.download_models(model_names=models)

        framework = "tflite"
        print(f"Verifying load ({framework})...")
        Model(wakeword_models=models, inference_framework=framework)
        print("Done. Say 'hey jarvis' or 'jarvis' near the mic to wake.")
        print("Note: openWakeWord trains on 'hey jarvis'; plain 'jarvis' may be less reliable.")
        return 0
    except Exception as e:
        print(f"Failed: {e}")
        print("Install: pip install openwakeword pyaudio")
        print("Model names: hey_jarvis, alexa, hey_mycroft, hey_rhasspy, timer, weather")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
