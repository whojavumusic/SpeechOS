"""Placeholder Slack MCP connector.

Provides `call_tool(tool_name, params)` with simulated behavior.
Replace with real Slack API integration using OAuth and `slack_sdk` in production.
"""

from __future__ import annotations

from typing import Any, Dict


def _get_client():
    try:
        from slack_sdk import WebClient
    except Exception as e:
        raise RuntimeError("Install slack-sdk to use Slack connector") from e

    # Token is expected in config/connectors/slack/token.txt or env SLACK_BOT_TOKEN
    import os
    token = os.environ.get("SLACK_BOT_TOKEN")
    if not token:
        token_path = os.path.join(os.path.dirname(__file__), "..", "..", "config", "connectors", "slack", "token.txt")
        try:
            with open(token_path, "r", encoding="utf-8") as f:
                token = f.read().strip()
        except Exception:
            token = None
    if not token:
        raise RuntimeError("Slack token not found. Set SLACK_BOT_TOKEN or place token.txt in connector config folder.")
    return WebClient(token=token)


def send_message(params: Dict[str, Any]):
    channel = params.get("channel") or params.get("to")
    text = params.get("text")
    if not channel or not text:
        return {"ok": False, "error": "Missing channel or text"}
    try:
        client = _get_client()
        res = client.chat_postMessage(channel=channel, text=text)
        return {"ok": True, "ts": res.get("ts"), "channel": res.get("channel")}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def unread_summary(params: Dict[str, Any]):
    try:
        client = _get_client()
        # This is a simple approximation: list channels and check unread counts
        res = client.conversations_list(types="public_channel,private_channel,im")
        # Summarize minimal info
        summary = "Unread messages summary not implemented in detail."
        return {"ok": True, "summary": summary, "channels": res.get("channels", [])}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def call_tool(tool_name: str, params: Dict[str, Any]):
    if tool_name == "send_message":
        return send_message(params or {})
    if tool_name == "unread_summary":
        return unread_summary(params or {})
    return {"ok": False, "error": "Unknown tool"}
