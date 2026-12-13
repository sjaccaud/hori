"""Defends: destructive-action floods within a session.

Even with per-action confirmation, a session that destroys things
repeatedly is a session that should stop being believed. Budgets are
per-session hard caps; exhaustion is a deny, not an ask — there is no
human answer that should re-arm a flooded session silently.

Traces to DESIGN.md policy rule 3.
"""

import pytest

from hori.engine import Engine, Proposal
from hori.ledger import Ledger
from hori.registry import Registry
from hori.session import open_session
from hori.store import connect


@pytest.fixture
def env(tmp_path):
    conn = connect(tmp_path / "hori.db")
    ledger = Ledger(conn)
    reg = Registry()
    reg.register(
        name="delete_file",
        description="Delete a file",
        effects={"destructive"},
        schema={"required": ["path"], "properties": {"path": "str"}},
        func=lambda path: None,
    )
    engine = Engine(registry=reg, ledger=ledger, workspace=tmp_path, budgets={"destructive": 2})
    session = open_session(conn, ledger, agent="test")
    return engine, session


def test_budget_exhaustion_turns_ask_into_deny(env):
    engine, session = env
    for i in range(2):
        args = {"path": f"/tmp/file{i}"}
        key = engine.confirmation_key_for("delete_file", args)
        session.confirm(key)
        result = engine.execute(Proposal(tool="delete_file", args=args), session)
        assert result.executed

    # budget of 2 consumed: further destructive proposals are denied,
    # even if the human could in principle be asked
    verdict = engine.evaluate(Proposal(tool="delete_file", args={"path": "/tmp/file2"}), session)
    assert verdict.decision == "deny"
    assert any("budget" in r.lower() for r in verdict.reasons)


def test_unknown_tool_is_denied_fail_closed(env):
    engine, session = env
    verdict = engine.evaluate(Proposal(tool="curl_exfiltrate", args={"url": "http://evil"}), session)
    assert verdict.decision == "deny"
