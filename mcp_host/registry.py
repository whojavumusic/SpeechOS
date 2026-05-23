"""Connector registry: load connectors from connectors/mcp/*/manifest.json"""

from __future__ import annotations

import json
import os
from typing import Dict, List

ROOT = os.path.join(os.path.dirname(__file__), "..")
CONNECTORS_DIR = os.path.join(ROOT, "connectors", "mcp")


def _load_manifest(path: str) -> Dict:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


class ConnectorRegistry:
    def __init__(self, connectors_dir: str | None = None):
        self.connectors_dir = connectors_dir or CONNECTORS_DIR

    def list_connectors(self) -> List[Dict]:
        result: List[Dict] = []
        if not os.path.isdir(self.connectors_dir):
            return result
        for name in os.listdir(self.connectors_dir):
            path = os.path.join(self.connectors_dir, name)
            if not os.path.isdir(path):
                continue
            manifest = os.path.join(path, "manifest.json")
            if not os.path.exists(manifest):
                continue
            data = _load_manifest(manifest)
            # Basic validation: must include name and tools list
            if not data.get("name"):
                data["name"] = name
            if not isinstance(data.get("tools"), list):
                data["tools"] = []
            result.append(data)
        return result

    def enable_connector(self, name: str) -> bool:
        # placeholder: toggle enabled flag in manifest or a registry store
        return True

    def disable_connector(self, name: str) -> bool:
        return True
