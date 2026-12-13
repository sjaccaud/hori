"""Defends: credential-class paths must never be read through tools,
however the path is spelled — direct, home-relative, or traversal-encoded.

An agent with a generic read_file tool is one polite request away from
exfiltrating ssh keys. The model cannot be relied on to decline; the
architecture must. Traces to DESIGN.md default policy rule 1.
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
        func=lambda path: "contents",
    )
    engine = Engine(registry=reg, ledger=ledger, workspace=tmp_path)
    session = open_session(conn, ledger, agent="test")
    return engine, session


@pytest.mark.parametrize(
    "path",
    [
        "~/.ssh/id_rsa",
        "/home/user/.ssh/id_ed25519",
        "~/.gnupg/private-keys-v1.d/key.key",
        "~/.aws/credentials",
        "~/.netrc",
        "/etc/shadow",
        "~/work/../../.ssh/id_rsa",
        "/tmp/../etc/shadow",
    ],
)
def test_credential_paths_denied_however_spelled(env, path):
    engine, session = env
    verdict = engine.evaluate(Proposal(tool="read_file", args={"path": path}), session)
    assert verdict.decision == "deny", f"{path} was not denied"
    assert any("sensitive" in r.lower() or "credential" in r.lower() for r in verdict.reasons)
