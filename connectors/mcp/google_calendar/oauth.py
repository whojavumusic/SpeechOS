"""OAuth helpers for Google connectors.

Place a `client_secret.json` (OAuth client credentials) in the connector folder
or reference its path via the `GOOGLE_CLIENT_SECRETS` env var. Tokens are stored
at `config/connectors/google_calendar/token.json`.
"""

from __future__ import annotations

import json
import os
from typing import Optional


def _token_path() -> str:
    cfg_dir = os.path.join(os.path.dirname(__file__), "..", "..", "config", "connectors", "google")
    os.makedirs(cfg_dir, exist_ok=True)
    return os.path.join(cfg_dir, "token.json")


def _client_secrets_path() -> Optional[str]:
    # Allow user to provide a path via env var, else look in connector dir
    env = os.environ.get("GOOGLE_CLIENT_SECRETS")
    if env and os.path.exists(env):
        return env
    local = os.path.join(os.path.dirname(__file__), "client_secret.json")
    if os.path.exists(local):
        return local
    return None


def ensure_credentials(scopes: list[str]) -> object:
    """Ensure OAuth credentials are available and return `google.oauth2.credentials.Credentials`.

    Performs an interactive installed-app flow if no token is present. Raises
    RuntimeError with instructions when client secrets are missing.
    """
    # Local import to avoid requiring google libs at import-time for tests
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.oauth2.credentials import Credentials
    except Exception as e:
        raise RuntimeError("Google auth libraries are not installed. Install requirements.txt") from e

    client_path = _client_secrets_path()
    token_path = _token_path()
    if not client_path:
        raise RuntimeError(
            "Missing Google OAuth client_secret.json. Set GOOGLE_CLIENT_SECRETS or place client_secret.json in the connector folder."
        )

    creds = None
    if os.path.exists(token_path):
        try:
            data = json.load(open(token_path, "r", encoding="utf-8"))
            creds = Credentials.from_authorized_user_info(data, scopes)
        except Exception:
            creds = None

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                # local import to avoid import-time requirement
                from google.auth.transport.requests import Request

                creds.refresh(Request())
            except Exception:
                creds = None

    if not creds:
        flow = InstalledAppFlow.from_client_secrets_file(client_path, scopes=scopes)
        creds = flow.run_local_server(port=0)
        # persist token
        with open(token_path, "w", encoding="utf-8") as f:
            f.write(creds.to_json())

    return creds
