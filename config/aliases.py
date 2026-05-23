from __future__ import annotations

import json
from pathlib import Path
from typing import Dict

_CONFIG_DIR = Path(__file__).resolve().parent


def load_aliases() -> Dict[str, str]:
    """Load app_aliases.json and return a lowercase-keyed dict.

    Returns empty dict if the file does not exist.
    """
    path = _CONFIG_DIR / "app_aliases.json"
    if path.exists():
        with open(path, encoding="utf-8") as f:
            return {k.lower(): v for k, v in json.load(f).items()}
    return {}
