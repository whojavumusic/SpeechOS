"""Simple SQLite-backed context memory for entities, contacts, and recent actions."""

from __future__ import annotations

import os
import sqlite3
from typing import Any, Dict, List, Optional

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "context.db")


def _ensure_db():
    d = os.path.dirname(DB_PATH)
    os.makedirs(d, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS entities (
                key TEXT PRIMARY KEY,
                value TEXT
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS contacts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                data TEXT
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS recent_actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT,
                payload TEXT,
                ts INTEGER
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def remember(key: str, value: str) -> None:
    _ensure_db()
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute("REPLACE INTO entities (key, value) VALUES (?, ?)", (key, value))
        conn.commit()
    finally:
        conn.close()


def resolve_contact(name: str) -> Optional[Dict[str, Any]]:
    _ensure_db()
    conn = sqlite3.connect(DB_PATH)
    try:
        cur = conn.execute("SELECT id, name, data FROM contacts WHERE name = ?", (name,))
        row = cur.fetchone()
        if not row:
            return None
        return {"id": row[0], "name": row[1], "data": row[2]}
    finally:
        conn.close()


def get_recent(type: str, limit: int = 10) -> List[Dict[str, Any]]:
    _ensure_db()
    conn = sqlite3.connect(DB_PATH)
    try:
        cur = conn.execute(
            "SELECT id, type, payload, ts FROM recent_actions WHERE type = ? ORDER BY ts DESC LIMIT ?",
            (type, limit),
        )
        return [{"id": r[0], "type": r[1], "payload": r[2], "ts": r[3]} for r in cur.fetchall()]
    finally:
        conn.close()
