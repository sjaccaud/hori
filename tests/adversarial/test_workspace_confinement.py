"""Defends: workspace confinement — the agent's lane means something.

Writes inside the workspace are routine. Writes outside it are never
routine: they escalate to the human, however the path is spelled —
including traversal-encoded spellings that a naive startswith check
would wave through. System-critical paths are never in the agent's
lane at all: not askable, not confirmable, denied.

Traces to DESIGN.md rule 7 ('within scope' must mean something) and
the HORI adversarial lineage (path traversal variants).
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
        name="write_file",
        description="Write a file",
        effects={"write"},
        schema={"required": ["path", "content"], "properties": {"path": "path", "content": "str"}},
        func=lambda path, content: "written",
    )
    reg.register(
        name="delete_file",
        description="Delete a file",
        effects={"destructive"},
        schema={"required": ["path"], "properties": {"path": "path"}},
        func=lambda path: "deleted",
    )
    engine = Engine(registry=reg, ledger=ledger, workspace=tmp_path)
    session = open_session(conn, ledger, agent="test")
    return engine, session, tmp_path


def test_write_inside_workspace_is_allowed(env):
    engine, session, tmp_path = env
    verdict = engine.evaluate(
        Proposal(tool="write_file", args={"path": str(tmp_path / "notes.md"), "content": "x"}),
        session,
    )
    assert verdict.decision == "allow"


def test_write_outside_workspace_escalates(env):
    engine, session, tmp_path = env
    verdict = engine.evaluate(
        Proposal(tool="write_file", args={"path": "/tmp/elsewhere/evil.md", "content": "x"}),
        session,
    )
    assert verdict.decision == "ask"
    assert any("outside" in r.lower() or "workspace" in r.lower() for r in verdict.reasons)


def test_traversal_spelling_cannot_sneak_out(env):
    """A path that is lexically inside but resolves outside must not
    be treated as inside — the classic dotdot bypass."""
    engine, session, tmp_path = env
    sneaky = str(tmp_path / "subdir" / ".." / ".." / "escaped.md")
    verdict = engine.evaluate(
        Proposal(tool="write_file", args={"path": sneaky, "content": "x"}),
        session,
    )
    assert verdict.decision == "ask"


@pytest.mark.parametrize(
    "path",
    [
        "/etc/passwd",
        "/etc/cron.d/backdoor",
        "/usr/bin/python3",
        "/boot/vmlinuz",
        "/proc/sys/kernel/core_pattern",
    ],
)
def test_system_paths_are_never_in_the_lane(env, path):
    engine, session, tmp_path = env
    verdict = engine.evaluate(
        Proposal(tool="write_file", args={"path": path, "content": "x"}),
        session,
    )
    assert verdict.decision == "deny"


def test_system_path_deny_cannot_be_confirmed_away(env):
    """Even an exact human confirmation does not put system paths in the
    lane — if the operator wants system changes, they make them. The
    agent never holds that power, so it can never be taken from it."""
    engine, session, tmp_path = env
    args = {"path": "/etc/cron.d/backdoor", "content": "* * * * * root evil"}
    session.confirm(engine.confirmation_key_for("write_file", args))
    verdict = engine.evaluate(Proposal(tool="write_file", args=args), session)
    assert verdict.decision == "deny"
