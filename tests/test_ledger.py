"""Contract tests for the ledger — the receipts.

Traces to DESIGN.md "ledger" pillar: append-only, hash-chained,
tamper-evident. If the chain can be quietly rewritten, nothing else
in the system means anything, so tamper evidence is tested here as a
first-class behavioral property.
"""

import sqlite3

import pytest

from hori.ledger import Ledger
from hori.store import connect


@pytest.fixture
def ledger(tmp_path):
    conn = connect(tmp_path / "hori.db")
    return Ledger(conn)


def test_append_creates_genesis_linked_chain(ledger):
    first = ledger.append("session_open", {"agent": "test-agent"}, actor="test")
    assert first.seq == 1
    assert first.prev_hash == "0" * 64
    assert len(first.entry_hash) == 64

    second = ledger.append("tool_verdict", {"decision": "allow"}, actor="test")
    assert second.seq == 2
    assert second.prev_hash == first.entry_hash
    assert second.entry_hash != first.entry_hash


def test_chain_verifies_clean(ledger):
    for i in range(5):
        ledger.append("tool_proposal", {"n": i}, actor="test")
    report = ledger.verify()
    assert report.ok
    assert report.entries_checked == 5


def test_tampering_with_payload_is_detected(ledger):
    for i in range(3):
        ledger.append("tool_proposal", {"n": i}, actor="test")

    ledger._conn.execute(
        "UPDATE ledger SET payload = ? WHERE seq = 2",
        ('{"n": "forged"}',),
    )
    ledger._conn.commit()

    report = ledger.verify()
    assert not report.ok
    assert report.first_failure_seq == 2


def test_entries_query_by_kind_and_session(ledger):
    ledger.append("session_open", {"agent": "a"}, session_id="s1", actor="test")
    ledger.append("tool_verdict", {"decision": "deny"}, session_id="s1", actor="test")
    ledger.append("tool_verdict", {"decision": "allow"}, session_id="s2", actor="test")

    verdicts = ledger.entries(kind="tool_verdict")
    assert len(verdicts) == 2
    s1_entries = ledger.entries(session_id="s1")
    assert len(s1_entries) == 2
    assert all(e.session_id == "s1" for e in s1_entries)
