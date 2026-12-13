"""Contract tests for data portability — your data is yours.

Traces to DESIGN.md 'Data model': export/import as newline-delimited
JSON, no lock-in. The ledger is exported verbatim, hashes intact —
a copied chain must verify exactly like the original, because receipts
that can't leave the machine are hostage to it. And episode_search
because memory you can't query is a write-only diary.
"""

import pytest

from hori.export import export_jsonl, import_jsonl
from hori.ledger import Ledger
from hori.session import open_session
from hori.store import connect
from hori.threads import ThreadStore


@pytest.fixture
def populated(tmp_path):
    db = tmp_path / "hori.db"
    conn = connect(db)
    ledger = Ledger(conn)
    threads = ThreadStore(conn, ledger)
    session = open_session(conn, ledger, agent="test-agent")
    threads.create("rig-upgrade", "Rig upgrade planning", author="alice", session_id=session.id)
    threads.update_state("rig-upgrade", "GPU2 ordered", author="alice", session_id=session.id)
    threads.append_episode("rig-upgrade", "Decided on second R9700", author="alice", session_id=session.id)
    threads.append_episode("rig-upgrade", "Price-checked ASRock vs Sapphire", author="agent:devin", session_id=session.id)
    threads.create("covenant", "Covenant simulation", author="alice")
    session.close()
    conn.close()
    return db


def test_export_import_roundtrip_preserves_everything(populated, tmp_path):
    export_path = tmp_path / "export.jsonl"
    conn = connect(populated)
    n = export_jsonl(conn, export_path)
    conn.close()
    assert n > 0

    new_db = tmp_path / "restored.db"
    new_conn = connect(new_db)
    imported = import_jsonl(new_conn, export_path)
    assert imported == n

    threads = ThreadStore(new_conn, Ledger(new_conn))
    t = threads.get("rig-upgrade")
    assert t is not None
    assert t.state_md == "GPU2 ordered"
    eps = threads.episodes("rig-upgrade")
    assert len(eps) == 2
    assert eps[0].body == "Decided on second R9700"
    assert eps[1].author == "agent:devin"
    assert threads.get("covenant") is not None
    new_conn.close()


def test_imported_ledger_chain_verifies(populated, tmp_path):
    """The receipts survive the move — chain intact, hashes untouched."""
    export_path = tmp_path / "export.jsonl"
    conn = connect(populated)
    export_jsonl(conn, export_path)
    original_report = Ledger(conn).verify()
    conn.close()

    new_conn = connect(tmp_path / "restored.db")
    import_jsonl(new_conn, export_path)
    restored_report = Ledger(new_conn).verify()
    assert original_report.ok
    assert restored_report.ok
    assert restored_report.entries_checked == original_report.entries_checked
    new_conn.close()


def test_episode_search_finds_and_scopes(populated):
    conn = connect(populated)
    threads = ThreadStore(conn, Ledger(conn))
    hits = threads.episode_search("R9700")
    assert len(hits) == 1
    assert hits[0].thread_slug == "rig-upgrade"

    assert threads.episode_search("nothing like this anywhere") == []
    conn.close()
