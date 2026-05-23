#!/usr/bin/env python3
"""SpeechOS MCP-compatible stdio server plus legacy JSON-lines mode."""

from __future__ import annotations

import json
import sys
from typing import Any, Dict

from actions.catalog import canonical_action, mcp_actions
from actions.registry import execute_command


def main() -> None:
    print("SpeechOS MCP server ready (JSON-RPC or legacy JSON lines).", file=sys.stderr)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            if "jsonrpc" in req or "method" in req:
                resp = _handle_jsonrpc(req)
            else:
                resp = _handle_legacy(req)
            if resp is not None:
                print(json.dumps(resp), flush=True)
        except Exception as e:
            print(json.dumps({"ok": False, "error": str(e)}), flush=True)


def _handle_jsonrpc(req: Dict[str, Any]) -> Dict[str, Any] | None:
    method = req.get("method")
    req_id = req.get("id")
    params = req.get("params") or {}

    if method and method.startswith("notifications/"):
        return None

    if method == "initialize":
        return _result(
            req_id,
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "speechos", "version": "0.1.0"},
            },
        )

    if method == "tools/list":
        return _result(req_id, {"tools": [_mcp_tool(action) for action in mcp_actions()]})

    if method == "tools/call":
        name = canonical_action(str(params.get("name", "")))
        args = params.get("arguments") or {}
        ok = _execute_tool(name, args)
        return _result(
            req_id,
            {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps({"ok": ok, "action": name}),
                    }
                ],
                "isError": not ok,
            },
        )

    return _error(req_id, -32601, f"Unknown method: {method}")


def _handle_legacy(req: Dict[str, Any]) -> Dict[str, Any]:
    action = canonical_action(str(req.get("action", "unknown")))
    intent = {
        "action": action,
        "target": req.get("target", ""),
        "args": req.get("args") or {},
        "suppress_tts": bool(req.get("suppress_tts", True)),
    }
    ok = execute_command(intent)
    return {"ok": ok, "intent": intent}


def _execute_tool(name: str, args: Dict[str, Any]) -> bool:
    intent = {
        "action": name,
        "target": _target_from_args(name, args),
        "args": dict(args),
        "suppress_tts": True,
    }
    return execute_command(intent)


def _mcp_tool(action) -> Dict[str, Any]:
    properties = {
        key: {"type": _json_schema_type(value)}
        for key, value in action.args.items()
    }
    return {
        "name": action.name,
        "description": action.description,
        "inputSchema": {
            "type": "object",
            "properties": properties,
            "additionalProperties": False,
        },
    }


def _json_schema_type(value: str) -> str:
    if value == "number":
        return "number"
    if value == "boolean":
        return "boolean"
    return "string"


def _target_from_args(name: str, args: Dict[str, Any]) -> str:
    for key in ("query", "name", "url", "path", "text", "level", "question"):
        if key in args:
            return str(args.get(key, ""))
    return ""


def _result(req_id: Any, result: Dict[str, Any]) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _error(req_id: Any, code: int, message: str) -> Dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": code, "message": message},
    }


if __name__ == "__main__":
    main()
