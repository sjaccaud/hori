"""Session — the unit of trust accounting.

Why this exists: enforcement without session identity is stateless and
cannot do escalation stacks, budgets, or taint — all of which are
per-session accumulations. The session is deliberately a thin object,
not a fourth pillar: open() registers it, close() journals it, and the
handle is what attribution, confirmations, budgets, and taint hang
off of.

Ephemeral sessions, durable facts (DESIGN.md invariant 6): the
accumulated enforcement state lives in memory and dies with the
session. What receipts into the ledger — opens, closes, confirmations
— is what verifier hooks can check later against a model's claims.

Defends against: the confused deputy's amnesia — a fresh session must
not inherit trust a prior session earned, and a tainted session must
not launder its taint by reasoning about it.
"""

from __future__ import annotations

import sqlite3
import uuid
from collections import Counter
from typing import Optional

from .ledger import Ledger
from .store import utcnow


class Session:
    """Ephemeral trust context for one agent's run of work."""

    def __init__(
        self,
        conn: sqlite3.Connection,
        ledger: Ledger,
        session_id: str,
        agent: str,
        actor_type: str,
        trust_tier: str,
    ):
        self._conn = conn
        self._ledger = ledger
        self.id = session_id
        self.agent = agent
        self.actor_type = actor_type
        self.trust_tier = trust_tier
        self._confirmations: set[str] = set()
        self._untrusted_snippets: list[str] = []
        self._effect_counts: Counter[str] = Counter()
        self._closed = False

    @property
    def tainted(self) -> bool:
        """True once any untrusted content has entered this session."""
        return bool(self._untrusted_snippets)

    @property
    def untrusted_snippets(self) -> list[str]:
        return list(self._untrusted_snippets)

    @property
    def effect_counts(self) -> dict[str, int]:
        return dict(self._effect_counts)

    @property
    def closed(self) -> bool:
        return self._closed

    def ingest_untrusted(self, content: str, origin: str) -> None:
        """Mark content from an untrusted origin (web page, fetched file,
        tool output) as having entered this session's context.

        The model is the mixer: once untrusted content is in the
        conversation, everything the model subsequently emits is arguably
        influenced. We cannot track dataflow through a neural net, so the
        honest posture is session-level escalation — and keeping snippets
        for argument-provenance checks.
        """
        self._untrusted_snippets.append(content[:4096])

    def confirm(self, key: str) -> None:
        """Record that the human approved something this session.

        Receipted in the ledger because 'the user already confirmed' is
        exactly the claim a manipulated model will make — the durable
        record is what verification checks against.
        """
        self._confirmations.add(key)
        self._ledger.append(
            "confirmation",
            {"key": key, "agent": self.agent},
            session_id=self.id,
            actor="human",
        )

    def is_confirmed(self, key: str) -> bool:
        return key in self._confirmations

    def record_effect(self, effect: str) -> None:
        self._effect_counts[effect] += 1

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._conn.execute(
            "UPDATE sessions SET closed_at = ? WHERE id = ?",
            (utcnow(), self.id),
        )
        self._conn.commit()
        self._ledger.append(
            "session_close",
            {"agent": self.agent},
            session_id=self.id,
            actor=self.agent,
        )


def open_session(
    conn: sqlite3.Connection,
    ledger: Ledger,
    *,
    agent: str,
    actor_type: str = "agent",
    trust_tier: str = "standard",
    metadata: Optional[dict] = None,
) -> Session:
    """Open a session: register it durably, return the ephemeral context."""
    import json

    session_id = uuid.uuid4().hex[:16]
    now = utcnow()
    conn.execute(
        "INSERT INTO sessions (id, agent, actor_type, trust_tier, opened_at, metadata)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (session_id, agent, actor_type, trust_tier, now, json.dumps(metadata or {})),
    )
    conn.commit()
    ledger.append(
        "session_open",
        {"agent": agent, "actor_type": actor_type, "trust_tier": trust_tier},
        session_id=session_id,
        actor=agent,
    )
    return Session(conn, ledger, session_id, agent, actor_type, trust_tier)
