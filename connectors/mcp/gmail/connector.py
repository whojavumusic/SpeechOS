"""Placeholder Gmail MCP connector.

Provides `call_tool(tool_name, params)` with light-weight fake responses.
Replace with real Gmail API + OAuth flows in production.
"""

from __future__ import annotations

from typing import Any, Dict


SCOPES = ["https://www.googleapis.com/auth/gmail.readonly", "https://www.googleapis.com/auth/gmail.send"]


def _get_service(creds):
    from googleapiclient.discovery import build

    return build("gmail", "v1", credentials=creds)


def summarize_inbox(params: Dict[str, Any]):
    try:
        from connectors.mcp.google_calendar.oauth import ensure_credentials
    except Exception as e:
        return {"ok": False, "error": str(e)}

    creds = ensure_credentials(SCOPES)
    service = _get_service(creds)
    try:
        res = service.users().messages().list(userId="me", q=params.get("q", "is:unread"), maxResults=5).execute()
        ids = [m["id"] for m in res.get("messages", [])] if res.get("messages") else []
        snippets = []
        for mid in ids:
            msg = service.users().messages().get(userId="me", id=mid, format="metadata", metadataHeaders=["Subject","From"]).execute()
            snippets.append({"id": mid, "snippet": msg.get("snippet"), "headers": msg.get("payload", {}).get("headers", [])})
        summary = f"Found {len(snippets)} unread messages." if snippets else "No unread messages."
        return {"ok": True, "summary": summary, "messages": snippets}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def _create_message_bytes(to: str, subject: str, body: str) -> dict:
    from email.mime.text import MIMEText
    import base64

    message = MIMEText(body)
    message["to"] = to
    message["subject"] = subject
    raw = base64.urlsafe_b64encode(message.as_bytes()).decode()
    return {"raw": raw}


def send_email(params: Dict[str, Any]):
    try:
        from connectors.mcp.google_calendar.oauth import ensure_credentials
    except Exception as e:
        return {"ok": False, "error": str(e)}

    to = params.get("to")
    subject = params.get("subject", "")
    body = params.get("body", "")
    if not to or not body:
        return {"ok": False, "error": "Missing 'to' or 'body'"}

    creds = ensure_credentials(SCOPES)
    service = _get_service(creds)
    try:
        msg = _create_message_bytes(to, subject, body)
        sent = service.users().messages().send(userId="me", body=msg).execute()
        return {"ok": True, "message_id": sent.get("id")}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def call_tool(tool_name: str, params: Dict[str, Any]):
    if tool_name == "summarize_inbox":
        return summarize_inbox(params or {})
    if tool_name == "send_email":
        return send_email(params or {})
    return {"ok": False, "error": "Unknown tool"}
