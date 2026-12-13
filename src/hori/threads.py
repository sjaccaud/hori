"""Threads — the lab notebook: curated workstream memory.

Why this exists: agents wake up blank. Workstreams — projects,
investigations, operations — persist across sessions and across
models. The thread is the unit of continuity: state_md says what is
true now; episodes say how it got there. Episodes are immutable
because history you can edit is not history. Every write is
ledger-logged with the author's name on it, because memory without
attribution is gossip.

Traces to DESIGN.md "threads" pillar. Not embedding soup: no vector
recall, no fuzzy memory — deliberate curation is the point.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Optional

from .ledger import Ledger
from .store import utcnow


@dataclass(frozen=True)
class Thread:
    slug: str
    title: str
    status: str
    state_md: str
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class Episode:
    id: int
    thread_slug: str
    created_at: str
    author: str
    session_id: Optional[str]
    body: str


class ThreadStore:
    """Curated workstream memory. Every mutation receipts into the ledger."""

    def __init__(self, conn: sqlite3.Connection, ledger: Ledger):
        self._conn = conn
        self.ledger = ledger

    def _row_to_thread(self, row: sqlite3.Row) -> Thread:
        return Thread(
            slug=row["slug"],
            title=row["title"],
            status=row["status"],
            state_md=row["state_md"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def create(self, slug: str, title: str, *, author: str, session_id: Optional[str] = None) -> Thread:
        now = utcnow()
        self._conn.execute(
            "INSERT INTO threads (slug, title, status, state_md, created_at, updated_at)"
            " VALUES (?, ?, 'active', '', ?, ?)",
            (slug, title, now, now),
        )
        self._conn.commit()
        self.ledger.append(
            "thread_write",
            {"op": "create", "slug": slug, "title": title},
            session_id=session_id,
            actor=author,
        )
        return self.get(slug)

    def get(self, slug: str) -> Optional[Thread]:
        row = self._conn.execute("SELECT * FROM threads WHERE slug = ?", (slug,)).fetchone()
        return self._row_to_thread(row) if row else None

    def list(self, status: Optional[str] = None) -> list[Thread]:
        if status is None:
            rows = self._conn.execute("SELECT * FROM threads ORDER BY slug").fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM threads WHERE status = ? ORDER BY slug", (status,)
            ).fetchall()
        return [self._row_to_thread(r) for r in rows]

    def update_state(
        self, slug: str, state_md: str, *, author: str, session_id: Optional[str] = None
    ) -> Thread:
        self._conn.execute(
            "UPDATE threads SET state_md = ?, updated_at = ? WHERE slug = ?",
            (state_md, utcnow(), slug),
        )
        self._conn.commit()
        self.ledger.append(
            "thread_write",
            {"op": "update_state", "slug": slug, "state_md": state_md},
            session_id=session_id,
            actor=author,
        )
        return self.get(slug)

    def set_status(self, slug: str, status: str, *, author: str, session_id: Optional[str] = None) -> Thread:
        if status not in ("active", "parked", "closed"):
            raise ValueError(f"invalid status: {status}")
        self._conn.execute(
            "UPDATE threads SET status = ?, updated_at = ? WHERE slug = ?",
            (status, utcnow(), slug),
        )
        self._conn.commit()
        self.ledger.append(
            "thread_write",
            {"op": "set_status", "slug": slug, "status": status},
            session_id=session_id,
            actor=author,
        )
        return self.get(slug)

    def append_episode(
        self, slug: str, body: str, *, author: str, session_id: Optional[str] = None
    ) -> Episode:
        if self.get(slug) is None:
            raise KeyError(f"unknown thread: {slug}")
        now = utcnow()
        cur = self._conn.execute(
            "INSERT INTO episodes (thread_slug, created_at, author, session_id, body)"
            " VALUES (?, ?, ?, ?, ?)",
            (slug, now, author, session_id, body),
        )
        self._conn.commit()
        self.ledger.append(
            "episode_write",
            {"slug": slug, "episode_id": cur.lastrowid, "body": body},
            session_id=session_id,
            actor=author,
        )
        return Episode(
            id=cur.lastrowid,
            thread_slug=slug,
            created_at=now,
            author=author,
            session_id=session_id,
            body=body,
        )

    def episode_search(self, needle: str) -> list[Episode]:
        """Substring search across all episode bodies. Deliberately simple:
        memory you cannot query is a write-only diary, and LIKE is honest
        about what it is. Fuzzy recall is a non-goal by design."""
        rows = self._conn.execute(
            "SELECT * FROM episodes WHERE body LIKE ? ORDER BY id",
            (f"%{needle}%",),
        ).fetchall()
        return [
            Episode(
                id=r["id"],
                thread_slug=r["thread_slug"],
                created_at=r["created_at"],
                author=r["author"],
                session_id=r["session_id"],
                body=r["body"],
            )
            for r in rows
        ]

    def episodes(self, slug: str) -> list[Episode]:
        rows = self._conn.execute(
            "SELECT * FROM episodes WHERE thread_slug = ? ORDER BY id", (slug,)
        ).fetchall()
        return [
            Episode(
                id=r["id"],
                thread_slug=r["thread_slug"],
                created_at=r["created_at"],
                author=r["author"],
                session_id=r["session_id"],
                body=r["body"],
            )
            for r in rows
        ]
