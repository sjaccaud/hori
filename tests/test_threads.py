"""Contract tests for threads — the lab notebook.

Traces to DESIGN.md "threads" pillar: curated workstream memory.
State is what is true *now* (mutable, curated); episodes are how it
got there (immutable, dated, attributed). Provenance rides on every
write because memory without attribution is gossip.
"""

import pytest

from hori.ledger import Ledger
from hori.store import connect
from hori.threads import ThreadStore


@pytest.fixture
def store(tmp_path):
    conn = connect(tmp_path / "hori.db")
    return ThreadStore(conn, Ledger(conn)), conn


def test_create_and_get_roundtrip(store):
    threads, _ = store
    threads.create("rig-upgrade", "Rig upgrade planning", author="alice")
    t = threads.get("rig-upgrade")
    assert t is not None
    assert t.title == "Rig upgrade planning"
    assert t.status == "active"
    assert threads.get("nonexistent") is None


def test_state_update_is_curated_and_logged(store):
    threads, _ = store
    threads.create("rig-upgrade", "Rig upgrade", author="alice")
    threads.update_state(
        "rig-upgrade",
        "GPU2 ordered, arrives Thursday",
        author="alice",
        session_id="sess-1",
    )
    assert threads.get("rig-upgrade").state_md == "GPU2 ordered, arrives Thursday"

    updates = [
        e for e in threads.ledger.entries(kind="thread_write")
        if e.payload["op"] == "update_state"
    ]
    assert len(updates) == 1
    assert updates[0].actor == "alice"
    assert updates[0].session_id == "sess-1"
    assert updates[0].payload["slug"] == "rig-upgrade"

    # creation is a memory write too — it receipts like everything else
    creates = [
        e for e in threads.ledger.entries(kind="thread_write")
        if e.payload["op"] == "create"
    ]
    assert len(creates) == 1


def test_episodes_are_immutable_ordered_and_attributed(store):
    threads, _ = store
    threads.create("rig-upgrade", "Rig upgrade", author="alice")
    threads.append_episode(
        "rig-upgrade", "Decided on second R9700", author="alice", session_id="s1"
    )
    threads.append_episode(
        "rig-upgrade", "Price-checked ASRock vs Sapphire", author="agent:devin", session_id="s1"
    )
    eps = threads.episodes("rig-upgrade")
    assert len(eps) == 2
    assert eps[0].body == "Decided on second R9700"
    assert eps[1].author == "agent:devin"
    assert eps[0].id < eps[1].id

    # no public mutation path: the store exposes no episode update/delete
    assert not hasattr(threads, "update_episode")
    assert not hasattr(threads, "delete_episode")


def test_list_filters_by_status(store):
    threads, _ = store
    threads.create("a", "A", author="alice")
    threads.create("b", "B", author="alice")
    threads.set_status("b", "parked", author="alice")
    active = threads.list(status="active")
    assert [t.slug for t in active] == ["a"]
    assert len(threads.list()) == 2


def test_every_memory_write_lands_in_ledger(store):
    threads, _ = store
    threads.create("a", "A", author="alice")
    threads.update_state("a", "state", author="alice")
    threads.append_episode("a", "something happened", author="agent:devin")

    kinds = [e.kind for e in threads.ledger.entries()]
    assert kinds.count("thread_write") == 2  # create + update_state
    assert kinds.count("episode_write") == 1

    report = threads.ledger.verify()
    assert report.ok
