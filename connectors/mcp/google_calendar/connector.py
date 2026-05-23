"""Placeholder Google Calendar MCP connector.

Provides `call_tool(tool_name, params)` used by the MCP host.
This is a lightweight placeholder — integrate with Google APIs and OAuth in production.
"""

from __future__ import annotations

from typing import Any, Dict


SCOPES = ["https://www.googleapis.com/auth/calendar"]


def _get_service(creds):
    # local import
    from googleapiclient.discovery import build

    return build("calendar", "v3", credentials=creds)


def list_events(params: Dict[str, Any]):
    try:
        from connectors.mcp.google_calendar.oauth import ensure_credentials
    except Exception as e:
        return {"ok": False, "error": str(e)}

    creds = ensure_credentials(SCOPES)
    service = _get_service(creds)
    now = params.get("timeMin")
    if not now:
        from datetime import datetime

        now = datetime.utcnow().isoformat() + "Z"

    try:
        events_result = (
            service.events()
            .list(calendarId="primary", timeMin=now, maxResults=int(params.get("maxResults", 10)), singleEvents=True, orderBy="startTime")
            .execute()
        )
        items = events_result.get("items", [])
        return {"ok": True, "events": items}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def create_event(params: Dict[str, Any]):
    try:
        from connectors.mcp.google_calendar.oauth import ensure_credentials
    except Exception as e:
        return {"ok": False, "error": str(e)}

    creds = ensure_credentials(SCOPES)
    service = _get_service(creds)
    body = params.get("body") or params
    try:
        ev = service.events().insert(calendarId="primary", body=body).execute()
        return {"ok": True, "event": ev}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def update_event(params: Dict[str, Any]):
    try:
        from connectors.mcp.google_calendar.oauth import ensure_credentials
    except Exception as e:
        return {"ok": False, "error": str(e)}

    event_id = params.get("id")
    if not event_id:
        return {"ok": False, "error": "Missing event id"}
    creds = ensure_credentials(SCOPES)
    service = _get_service(creds)
    body = params.get("body") or params
    try:
        ev = service.events().patch(calendarId="primary", eventId=event_id, body=body).execute()
        return {"ok": True, "event": ev}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def call_tool(tool_name: str, params: Dict[str, Any]):
    if tool_name == "list_events":
        return list_events(params or {})
    if tool_name == "create_event":
        return create_event(params or {})
    if tool_name == "update_event":
        return update_event(params or {})
    return {"ok": False, "error": "Unknown tool"}
