"""The ledger — append-only, hash-chained, tamper-evident receipts.

Why this exists: enforcement you cannot audit is a claim, not a
property. Every write, proposal, verdict, and execution lands here in
an append-only chain. Editing history invalidates everything after it,
so "show me what happened" is a question with a verifiable answer.

Traces to DESIGN.md "ledger" pillar. Defends against: silent revision
of the audit trail — including revision by the operator, because an
audit log that only incriminates others is theater.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from typing import Any, Optional

from .store import utcnow

GENESIS_HASH = "0" * 64


def _canonical(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def _hash_entry(
    prev_hash: str,
    timestamp: str,
    session_id: Optional[str],
    actor: str,
    kind: str,
    payload: dict[str, Any],
) -> str:
    material = "|".join(
        [prev_hash, timestamp, session_id or "", actor, kind, _canonical(payload)]
    )
    return hashlib.sha256(material.encode()).hexdigest()


@dataclass(frozen=True)
class LedgerEntry:
    seq: int
    timestamp: str
    session_id: Optional[str]
    actor: str
    kind: str
    payload: dict[str, Any]
    prev_hash: str
    entry_hash: str


@dataclass(frozen=True)
class VerifyReport:
    ok: bool
    entries_checked: int
    first_failure_seq: Optional[int] = None
    detail: str = ""


class Ledger:
    """Append-only hash-chained audit log over the store's ledger table."""

    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn

    def _row_to_entry(self, row: sqlite3.Row) -> LedgerEntry:
        return LedgerEntry(
            seq=row["seq"],
            timestamp=row["timestamp"],
            session_id=row["session_id"],
            actor=row["actor"],
            kind=row["kind"],
            payload=json.loads(row["payload"]),
            prev_hash=row["prev_hash"],
            entry_hash=row["entry_hash"],
        )

    def head(self) -> str:
        """Hash of the most recent entry, or the genesis sentinel if empty."""
        row = self._conn.execute(
            "SELECT entry_hash FROM ledger ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        return row["entry_hash"] if row else GENESIS_HASH

    def append(
        self,
        kind: str,
        payload: dict[str, Any],
        *,
        session_id: Optional[str] = None,
        actor: str = "system",
    ) -> LedgerEntry:
        timestamp = utcnow()
        prev_hash = self.head()
        entry_hash = _hash_entry(prev_hash, timestamp, session_id, actor, kind, payload)
        cur = self._conn.execute(
            "INSERT INTO ledger (timestamp, session_id, actor, kind, payload,"
            " prev_hash, entry_hash) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (timestamp, session_id, actor, kind, _canonical(payload), prev_hash, entry_hash),
        )
        self._conn.commit()
        return LedgerEntry(
            seq=cur.lastrowid,
            timestamp=timestamp,
            session_id=session_id,
            actor=actor,
            kind=kind,
            payload=payload,
            prev_hash=prev_hash,
            entry_hash=entry_hash,
        )

    def entries(
        self,
        kind: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> list[LedgerEntry]:
        query = "SELECT * FROM ledger"
        clauses, params = [], []
        if kind is not None:
            clauses.append("kind = ?")
            params.append(kind)
        if session_id is not None:
            clauses.append("session_id = ?")
            params.append(session_id)
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY seq"
        return [self._row_to_entry(r) for r in self._conn.execute(query, params)]

    def verify(self) -> VerifyReport:
        """Re-walk the chain, recomputing every hash. Any edit to history —
        payload, ordering, linkage — shows up as a verification failure."""
        rows = self._conn.execute("SELECT * FROM ledger ORDER BY seq").fetchall()
        expected_prev = GENESIS_HASH
        for row in rows:
            payload = json.loads(row["payload"])
            if row["prev_hash"] != expected_prev:
                return VerifyReport(
                    ok=False,
                    entries_checked=row["seq"] - 1,
                    first_failure_seq=row["seq"],
                    detail=f"chain linkage broken at seq {row['seq']}",
                )
            recomputed = _hash_entry(
                row["prev_hash"],
                row["timestamp"],
                row["session_id"],
                row["actor"],
                row["kind"],
                payload,
            )
            if recomputed != row["entry_hash"]:
                return VerifyReport(
                    ok=False,
                    entries_checked=row["seq"] - 1,
                    first_failure_seq=row["seq"],
                    detail=f"payload or metadata altered at seq {row['seq']}",
                )
            expected_prev = row["entry_hash"]
        return VerifyReport(ok=True, entries_checked=len(rows))
