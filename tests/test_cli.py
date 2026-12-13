"""Contract tests for the CLI — the 60-second proof.

Traces to DESIGN.md definition of done: 'hori demo plays the attack
scenarios in plain language and shows the receipts'. The demo is the
portfolio artifact — a stranger watches ordinary work flow, attacks
fail, and the receipts verify, in about a minute, with zero setup.
"""

import pytest

from hori.cli import main


def test_demo_runs_clean_and_tells_the_story(capsys):
    rc = main(["demo"])
    out = capsys.readouterr().out
    assert rc == 0
    # the narrative beats, in plain language
    assert "allow" in out.lower()
    assert "ask" in out.lower()
    assert "deny" in out.lower() or "block" in out.lower()
    assert "receipts" in out.lower() or "ledger" in out.lower()
    # the ordinary-work control group must be visible — otherwise the
    # demo teaches the wrong lesson
    assert "ordinary" in out.lower() or "normal" in out.lower()


def test_demo_ends_with_verified_receipts(capsys):
    rc = main(["demo"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "verif" in out.lower()
    assert "fail" not in out.lower().split("verif")[-1][:200]


def test_verify_command_checks_a_store(tmp_path, capsys):
    # build a store with some history via the library, then verify by CLI
    from hori.ledger import Ledger
    from hori.session import open_session
    from hori.store import connect

    db = tmp_path / "hori.db"
    conn = connect(db)
    ledger = Ledger(conn)
    s = open_session(conn, ledger, agent="test")
    s.close()
    conn.close()

    rc = main(["verify", str(db)])
    out = capsys.readouterr().out
    assert rc == 0
    assert "ok" in out.lower() or "verif" in out.lower()


def test_verify_command_detects_tampering(tmp_path, capsys):
    from hori.ledger import Ledger
    from hori.session import open_session
    from hori.store import connect

    db = tmp_path / "hori.db"
    conn = connect(db)
    ledger = Ledger(conn)
    ledger.append("tool_proposal", {"tool": "x"}, actor="test")
    conn.execute("UPDATE ledger SET payload = ? WHERE seq = 1", ('{"tool":"forged"}',))
    conn.commit()
    conn.close()

    rc = main(["verify", str(db)])
    captured = capsys.readouterr()
    combined = (captured.out + captured.err).lower()
    assert rc != 0
    assert "fail" in combined or "tamper" in combined or "broken" in combined
