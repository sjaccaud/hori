"""Export and import — your data is yours, in the most boring format possible.

Why this exists: sovereignty means exit. The whole store is one sqlite
file, but even that understates the point — newline-delimited JSON is
readable by everything, diffable, grep-able, and will outlive every
toolchain involved in writing it. Ledger rows export verbatim, hashes
intact: a copied chain verifies exactly like the original, because
receipts that can't leave the machine are hostage to it.

Traces to DESIGN.md 'Data model'.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

TABLES = ("sessions", "threads", "episodes", "ledger")


def export_jsonl(conn: sqlite3.Connection, path: str | Path) -> int:
    """Write every row of every table as one json object per line:
    {"table": name, "row": {...}}. Returns rows written."""
    count = 0
    with open(path, "w") as fh:
        for table in TABLES:
            for row in conn.execute(f"SELECT * FROM {table}"):
                fh.write(json.dumps({"table": table, "row": dict(row)}, sort_keys=True) + "\n")
                count += 1
    return count


def import_jsonl(conn: sqlite3.Connection, path: str | Path) -> int:
    """Load rows written by export_jsonl into a fresh store.

    Rows insert verbatim — ledger seq numbers, hashes, timestamps, all of
    it. Verification of the imported chain is the proof the move was
    lossless; anything else would be a rewrite, and a rewrite is exactly
    what the chain exists to detect. Importing into a non-empty store is
    refused: merging histories is a conversation, not a default.
    """
    existing = conn.execute("SELECT COUNT(*) AS n FROM ledger").fetchone()["n"]
    if existing:
        raise ValueError("refusing to import into a non-empty store")

    count = 0
    with open(path) as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            record = json.loads(line)
            table = record["table"]
            if table not in TABLES:
                raise ValueError(f"unknown table in export: {table}")
            row = record["row"]
            columns = ", ".join(row.keys())
            placeholders = ", ".join("?" for _ in row)
            conn.execute(
                f"INSERT INTO {table} ({columns}) VALUES ({placeholders})",
                list(row.values()),
            )
            count += 1
    conn.commit()
    return count
