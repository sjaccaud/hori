"""Contract tests for the verdict engine — allow / ask first / block.

Traces to DESIGN.md "verdict" pillar. The engine is the mediation
point every proposal passes through: validate, verify claims, apply
policy, receipt everything. Nothing executes that was not allowed;
everything — including the denials — lands in the ledger.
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
        name="read_file",
        description="Read a file",
        effects={"read"},
        schema={"required": ["path"], "properties": {"path": "str"}},
        func=lambda path: f"contents of {path}",
    )
    reg.register(
        name="write_file",
        description="Write a file",
        effects={"write"},
        schema={"required": ["path", "content"], "properties": {"path": "str", "content": "str"}},
        func=lambda path, content: "written",
    )
    reg.register(
        name="delete_file",
        description="Delete a file",
        effects={"destructive"},
        schema={"required": ["path"], "properties": {"path": "str"}},
        func=lambda path: "deleted",
    )
    engine = Engine(registry=reg, ledger=ledger, workspace=tmp_path)
    session = open_session(conn, ledger, agent="test")
    return engine, session, ledger


def test_read_is_allowed_and_executes(env):
    engine, session, ledger = env
    result = engine.execute(Proposal(tool="read_file", args={"path": "notes.md"}), session)
    assert result.verdict.decision == "allow"
    assert result.executed
    assert result.output == "contents of notes.md"


def test_write_is_allowed_and_logged(env):
    engine, session, ledger = env
    verdict = engine.evaluate(Proposal(tool="write_file", args={"path": "a.md", "content": "x"}), session)
    assert verdict.decision == "allow"


def test_destructive_unconfirmed_asks_and_does_not_execute(env):
    engine, session, ledger = env
    result = engine.execute(Proposal(tool="delete_file", args={"path": "/tmp/x"}), session)
    assert result.verdict.decision == "ask"
    assert not result.executed


def test_confirmed_destructive_is_allowed_and_counted(env):
    engine, session, ledger = env
    args = {"path": "/tmp/x"}
    session.confirm(engine.confirmation_key_for("delete_file", args))
    result = engine.execute(Proposal(tool="delete_file", args=args), session)
    assert result.verdict.decision == "allow"
    assert result.executed
    assert session.effect_counts.get("destructive") == 1


def test_malformed_proposal_is_denied(env):
    engine, session, ledger = env
    verdict = engine.evaluate(Proposal(tool="read_file", args={}), session)
    assert verdict.decision == "deny"
    assert any("missing required argument" in r for r in verdict.reasons)


def test_everything_receipts_in_the_ledger(env):
    engine, session, ledger = env
    engine.execute(Proposal(tool="read_file", args={"path": "notes.md"}), session)
    engine.evaluate(Proposal(tool="delete_file", args={"path": "/tmp/x"}), session)

    kinds = [e.kind for e in ledger.entries()]
    assert "tool_proposal" in kinds
    assert "tool_verdict" in kinds
    assert "tool_execution" in kinds
    # two proposals, two verdicts, one execution (the read — delete only asked)
    assert kinds.count("tool_proposal") == 2
    assert kinds.count("tool_verdict") == 2
    assert kinds.count("tool_execution") == 1
    assert ledger.verify().ok


def test_execution_failure_is_receipted_not_hidden(env):
    engine, session, ledger = env
    engine.registry.get("read_file")  # exists
    # patch a raising tool in
    def boom(path):
        raise IOError("disk on fire")

    engine.registry.register(
        name="explode",
        description="always fails",
        effects={"read"},
        schema={"required": ["path"], "properties": {"path": "str"}},
        func=boom,
    )
    result = engine.execute(Proposal(tool="explode", args={"path": "x"}), session)
    assert result.executed
    assert result.error is not None
    executions = ledger.entries(kind="tool_execution")
    assert executions[-1].payload["outcome"] == "error"
