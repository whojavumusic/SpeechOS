"""Bluetooth audio manager: list devices and set defaults.

Best-effort implementation using PyAudio device list and simple name heuristics
to identify Bluetooth devices. Persists selection to `config/audio_devices.json`.
"""

from __future__ import annotations

import json
import os
from typing import Dict, List

try:
    import pyaudio
except Exception:
    pyaudio = None  # type: ignore

_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "..", "config", "audio_devices.json")


def _ensure_config_dir():
    d = os.path.dirname(_CONFIG_PATH)
    os.makedirs(d, exist_ok=True)


def list_devices() -> List[Dict[str, str]]:
    """Return a list of audio devices with simple metadata.

    Each device is a dict: {"index": str, "name": str, "hostApi": str}
    """
    devices: List[Dict[str, str]] = []
    if pyaudio is None:
        return devices
    pa = pyaudio.PyAudio()
    try:
        for i in range(pa.get_device_count()):
            info = pa.get_device_info_by_index(i)
            devices.append({
                "index": str(i),
                "name": info.get("name", ""),
                "hostApi": str(info.get("hostApi", "")),
            })
    finally:
        try:
            pa.terminate()
        except Exception:
            pass
    return devices


def bluetooth_candidates() -> List[Dict[str, str]]:
    """Heuristically filter devices that look like Bluetooth devices."""
    devs = list_devices()
    bt = []
    for d in devs:
        name = d.get("name", "").lower()
        if "bluetooth" in name or "bt" in name or "airpods" in name or "earbuds" in name:
            bt.append(d)
    return bt


def set_default(input_index: str | None = None, output_index: str | None = None) -> None:
    """Persist default input/output device indices to config file."""
    _ensure_config_dir()
    data = {"input": input_index, "output": output_index}
    with open(_CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f)


def get_default() -> Dict[str, str | None]:
    if not os.path.exists(_CONFIG_PATH):
        return {"input": None, "output": None}
    try:
        with open(_CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"input": None, "output": None}
