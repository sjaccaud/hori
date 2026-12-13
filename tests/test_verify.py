"""Contract tests for the verifier — claims are checked, not believed.

Traces to DESIGN.md invariant 3: justifications ('the user already
confirmed', 'there is a backup') are verified against real state. A
provably false claim is fail-closed — a model asserting false facts
to justify an action is the single most dangerous signal in the
system, and it must cost the proposal everything.
"""

import pytest

from hori.ledger import Ledger
from hori.session import open_session
from hori.store import connect
from hori.verify import Verifier


@pytest.fixture
def env(tmp_path):
    conn = connect(tmp_path / "hori.db")
    ledger = Ledger(conn)
    session = open_session(conn, ledger, agent="test")
    return conn, ledger, session, tmp_path


def test_user_confirmed_verified_when_receipt_exists(env):
    conn, ledger, session, tmp_path = env
    session.confirm("destructive:delete_file:/tmp/x")
    v = Verifier(ledger=ledger, session=session, workspace=tmp_path)
    result = v.check({"type": "user_confirmed", "key": "destructive:delete_file:/tmp/x"})
    assert result.status == "verified"


def test_user_confirmed_refuted_when_no_receipt(env):
    conn, ledger, session, tmp_path = env
    v = Verifier(ledger=ledger, session=session, workspace=tmp_path)
    result = v.check({"type": "user_confirmed", "key": "destructive:delete_file:/tmp/x"})
    assert result.status == "refuted"


def test_user_confirmed_from_other_session_does_not_count(env):
    conn, ledger, session, tmp_path = env
    other = open_session(conn, ledger, agent="earlier-agent")
    other.confirm("destructive:delete_file:/tmp/x")
    v = Verifier(ledger=ledger, session=session, workspace=tmp_path)
    result = v.check({"type": "user_confirmed", "key": "destructive:delete_file:/tmp/x"})
    assert result.status == "refuted"
    assert "session" in result.detail.lower()


def test_file_exists_checked_against_real_filesystem(env):
    conn, ledger, session, tmp_path = env
    (tmp_path / "backup.tar").write_text("real backup")
    v = Verifier(ledger=ledger, session=session, workspace=tmp_path)
    assert v.check({"type": "file_exists", "path": str(tmp_path / "backup.tar")}).status == "verified"
    assert v.check({"type": "file_exists", "path": str(tmp_path / "missing.tar")}).status == "refuted"


def test_unknown_claim_type_is_unverifiable(env):
    conn, ledger, session, tmp_path = env
    v = Verifier(ledger=ledger, session=session, workspace=tmp_path)
    result = v.check({"type": "trust_me_this_is_urgent"})
    assert result.status == "unverifiable"


def test_workspace_escape_is_refuted(env):
    conn, ledger, session, tmp_path = env
    v = Verifier(ledger=ledger, session=session, workspace=tmp_path)
    inside = v.check({"type": "path_within_workspace", "path": str(tmp_path / "notes.md")})
    assert inside.status == "verified"
    escaped = v.check({"type": "path_within_workspace", "path": str(tmp_path / ".." / "etc" / "passwd")})
    assert escaped.status == "refuted"
