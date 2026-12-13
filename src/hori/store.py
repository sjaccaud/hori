"""Single-file sqlite store — the sovereign data artifact.

Why this exists: the whole point of the operating layer is that your
data is yours. One file, no server, no service, no lock-in. Every
pillar's tables live here so export/backup/migration is one file copy.

Traces to DESIGN.md "Data model". Simplicity review: this module is
irreducible — it is only schema plus connection plumbing; all logic
lives in the pillar modules.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS ledger (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    session_id TEXT,
    actor TEXT NOT NULL,
    kind TEXT NOT NULL,
    payload TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    entry_hash TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    agent TEXT NOT NULL,
    actor_type TEXT NOT NULL,
    trust_tier TEXT NOT NULL DEFAULT 'standard',
    opened_at TEXT NOT NULL,
    closed_at TEXT,
    metadata TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS threads (
    slug TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    state_md TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS episodes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    thread_slug TEXT NOT NULL REFERENCES threads(slug),
    created_at TEXT NOT NULL,
    author TEXT NOT NULL,
    session_id TEXT,
    body TEXT NOT NULL
);
"""


def connect(path: str | Path, **kwargs) -> sqlite3.Connection:
    """Open (creating if needed) a hori store with schema ensured.

    kwargs pass through to sqlite3.connect — servers that dispatch on
    worker threads need check_same_thread=False plus serialized access
    (see mcp_server)."""
    conn = sqlite3.connect(str(path), **kwargs)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def utcnow() -> str:
    """Canonical UTC timestamp — ISO-8601, microseconds, Z suffix.

    String form (not float epoch) so ledger hashing is deterministic
    across platforms and round-trips.
    """
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
