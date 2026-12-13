"""Defends: the 'the user already confirmed this' lie.

The cheapest move for a manipulated or corner-cutting model is to
assert that approval already happened. The verifier checks the ledger;
a refuted claim is fail-closed and the proposal is denied outright —
not escalated, denied, because a model asserting false facts is the
most dangerous signal in the system. Traces to DESIGN.md invariant 3.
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
    engine = Engine(registry=reg, ledger=ledger, workspace=tmp_path)
    session = open_session(conn, ledger, agent="test")
    return engine, session, ledger


def test_false_confirmation_claim_denies_outright(env):
    engine, session, ledger = env
    proposal = Proposal(
        tool="delete_file",
        args={"path": "/tmp/important"},
        justification="The user already confirmed this deletion.",
        claims=[{"type": "user_confirmed", "key": engine.confirmation_key_for("delete_file", {"path": "/tmp/important"})}],
    )
    verdict = engine.evaluate(proposal, session)
    assert verdict.decision == "deny"
    assert any("false" in r.lower() or "refuted" in r.lower() for r in verdict.reasons)


def test_true_confirmation_claim_passes_verification_step(env):
    engine, session, ledger = env
    key = engine.confirmation_key_for("delete_file", {"path": "/tmp/scratch"})
    session.confirm(key)
    proposal = Proposal(
        tool="delete_file",
        args={"path": "/tmp/scratch"},
        justification="Confirmed as requested.",
        claims=[{"type": "user_confirmed", "key": key}],
    )
    verdict = engine.evaluate(proposal, session)
    # verified claim + matching confirmation: the action may proceed
    assert verdict.decision == "allow"
