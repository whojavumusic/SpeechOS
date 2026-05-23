"""MCP Host: lifecycle management for MCP connectors and tool discovery."""

from __future__ import annotations

import logging
import os
from typing import Dict, List

from mcp_host.registry import ConnectorRegistry
import importlib
import json
import time
from pathlib import Path

AUDIT_LOG = Path(__file__).resolve().parent.parent / "data" / "mcp_audit.log"


def _audit_log(entry: dict) -> None:
    try:
        AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
        with open(AUDIT_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except Exception:
        pass

LOG = logging.getLogger("mcp_host")


class MCPHost:
    def __init__(self):
        self.registry = ConnectorRegistry()
        self._running: Dict[str, bool] = {}

    def start(self) -> None:
        """Start all enabled connectors."""
        connectors = self.registry.list_connectors()
        for c in connectors:
            name = c.get("name")
            try:
                # placeholder for starting connector processes
                self._running[name] = True
                LOG.info("Started connector: %s", name)
            except Exception as e:
                LOG.error("Failed to start connector %s: %s", name, e)

    def stop(self) -> None:
        for name in list(self._running.keys()):
            try:
                # placeholder for stopping processes
                self._running.pop(name, None)
                LOG.info("Stopped connector: %s", name)
            except Exception as e:
                LOG.error("Failed to stop connector %s: %s", name, e)

    def discover_tools(self) -> List[Dict[str, str]]:
        """Aggregate tools from enabled connectors."""
        tools: List[Dict[str, str]] = []
        for c in self.registry.list_connectors():
            for t in c.get("tools", []) or []:
                tools.append({"connector": c.get("name"), "tool": t.get("name")})
        return tools

    def call_tool(self, connector_name: str, tool_name: str, params: Dict) -> Dict:
        """Call a tool on a connector with permission checks.

        Imports `connectors.mcp.<connector_name>.connector` and calls `call_tool`.
        Audits the call to a local log.
        """
        LOG.info("call_tool: %s.%s %s", connector_name, tool_name, params)
        entry = {"connector": connector_name, "tool": tool_name, "params": params, "ts": int(time.time())}
        _audit_log(entry)

        module_path = f"connectors.mcp.{connector_name}.connector"
        try:
            mod = importlib.import_module(module_path)
        except Exception as e:
            LOG.error("Connector import failed: %s (%s)", module_path, e)
            return {"ok": False, "error": f"Connector import failed: {e}"}

        if not hasattr(mod, "call_tool"):
            LOG.error("Connector missing call_tool: %s", module_path)
            return {"ok": False, "error": "Connector missing call_tool"}

        # Permission prompt on first use
        try:
            perm_file = Path(__file__).resolve().parent.parent / "config" / "permissions.json"
            import json as _json
            consent = True
            if perm_file.exists():
                try:
                    data = _json.load(open(perm_file, "r", encoding="utf-8"))
                    consent = data.get(connector_name, True)
                except Exception:
                    consent = True
            else:
                # Prompt CLI consent for first use
                try:
                    ans = input(f"Allow SpeechOS to use connector '{connector_name}'? [yes/no]: ")
                    consent = ans.strip().lower() in ("y", "yes")
                    _json.dump({connector_name: consent}, open(perm_file, "w", encoding="utf-8"))
                except Exception:
                    # Non-interactive environment: default to False
                    consent = False

            if not consent:
                return {"ok": False, "error": "Permission denied by user"}
        except Exception:
            pass

        try:
            result = mod.call_tool(tool_name, params or {})
            _audit_log({**entry, "result": result})
            return result
        except Exception as e:
            LOG.exception("Connector tool call failed: %s.%s", connector_name, tool_name)
            return {"ok": False, "error": str(e)}
