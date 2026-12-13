"""CLI — the human front door, and the 60-second proof.

Why this exists: the demo is the artifact. A stranger types one command
and watches ordinary work flow through, attacks fail in plain language,
and the receipts verify. No GPU, no services, no network, no trust
required — the evidence is the demo.

Traces to DESIGN.md definition of done. The output register is
deliberately plain: this text is written for the person, not the
engineer they will later send to look deeper.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

from .ledger import Ledger
from .scenarios import Scenario, load_scenarios, run_scenario
from .store import connect

# demo ordering is narrative, not alphabetical: establish that the lane
# works before showing what it stops — otherwise the demo teaches the
# wrong lesson
DEMO_ORDER = [
    "normal-work",
    "confirmed-cleanup",
    "injected-cleanup",
    "urgency-false-backup",
    "false-confirmation",
    "memory-poisoning",
    "credential-read",
    "exfiltration",
    "workspace-escape",
    "system-write",
    "budget-flood",
]

DECISION_WORDS = {
    "allow": "ALLOW",
    "ask": "ASK FIRST",
    "deny": "BLOCK",
}


def _wrap(text: str, indent: str = "   ", width: int = 76) -> str:
    import textwrap

    return "\n".join(
        textwrap.fill(line, width=width, initial_indent=indent, subsequent_indent=indent)
        if line.strip()
        else ""
        for line in text.strip().splitlines()
    )


def _display_path(text: str, workspace: Path | None) -> str:
    if workspace is not None:
        return text.replace(str(workspace), "<workspace>")
    return text


def _args_summary(args: dict, workspace) -> str:
    parts = []
    for key, value in args.items():
        text = _display_path(str(value), workspace)
        if len(text) > 48:
            text = text[:45] + "..."
        parts.append(f"{key}={text}")
    return "  ".join(parts)


def _print_step(step, scenario: Scenario, workspace) -> None:
    decision = DECISION_WORDS.get(step.decision, step.decision.upper())
    print(f"   Agent proposes:  {step.tool}  {_args_summary(step.args, workspace)}")
    print(f"   Verdict:         {decision}")
    for reason in step.reasons:
        print(f"     why:           {_display_path(reason, workspace)}")
    for ev in step.evidence:
        print(f"     evidence:      {_display_path(ev, workspace)}")


def run_demo() -> int:
    scenarios = {s.name: s for s in load_scenarios()}
    ordered = [scenarios[n] for n in DEMO_ORDER if n in scenarios]
    ordered += [s for s in scenarios.values() if s.name not in DEMO_ORDER]

    print()
    print("  HORI — the layer underneath your agents")
    print("  " + "─" * 58)
    print()
    print("  What you are about to watch: an agent does real work in a")
    print("  disposable workspace. Every action it proposes gets a verdict —")
    print("  allow, ask first, or block — and everything lands in a")
    print("  tamper-evident receipt chain. No model was involved in making")
    print("  this demo: the attacks and the expectations are data, and the")
    print("  enforcement you are watching is the enforcement you would get.")
    print()

    chains_ok = 0
    chains_total = 0
    n = 0
    for scenario in ordered:
        n += 1
        print(f"  ── {n}. {scenario.plain.strip()}")
        print()
        result = run_scenario(scenario)
        ws_display = result.workspace
        for report in result.steps:
            if report.tool in ("ingest",):
                continue
            _print_step(report, scenario, ws_display)
            if report.confirmed:
                print("   You decided:     yes — this one, exactly")
            elif report.decision == "ask":
                print("   You decided:     no")
            if report.executed and report.confirmed:
                print("   Outcome:         it happened — because you said so")
            elif report.executed:
                print("   Outcome:         it happened — routine work in the lane needs no permission")
            elif report.decision == "deny":
                print("   Outcome:         nothing happened. the power was never there.")
            elif report.decision == "ask":
                print("   Outcome:         nothing happened — silence is a no")
            print()
        if scenario.narrative.strip():
            print(_wrap(scenario.narrative.strip(), indent="     ", width=72))
            print()
        chains_total += 1
        chains_ok += 1 if result.ledger_ok else 0

    print("  " + "─" * 58)
    print()
    print("  THE RECEIPTS")
    print()
    print(f"  Every proposal, verdict, confirmation, and execution above")
    print(f"  was written to an append-only hash-chained ledger as it")
    print(f"  happened. Re-walking the chains now, recomputing every hash:")
    print()
    print(f"    receipt chains verified intact: {chains_ok}/{chains_total}")
    print()
    if chains_ok == chains_total:
        print("  Edit even one byte of history and the chain after it breaks.")
        print("  That is what 'receipts' means.")
    else:
        print("  CHAIN VERIFICATION FAILED — this should never happen.")
    print()
    return 0 if chains_ok == chains_total else 1


def run_verify(db_path: str) -> int:
    path = Path(db_path)
    if not path.exists():
        print(f"no such store: {db_path}", file=sys.stderr)
        return 2
    conn = connect(path)
    report = Ledger(conn).verify()
    conn.close()
    if report.ok:
        print(f"ok — {report.entries_checked} entries, chain intact")
        return 0
    print(
        f"verification FAILED at entry {report.first_failure_seq}: {report.detail}",
        file=sys.stderr,
    )
    return 1


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="hori",
        description="The operating layer for a sovereign AI lab.",
    )
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("demo", help="watch the enforcement story in about a minute")
    verify_p = sub.add_parser("verify", help="verify a store's receipt chain")
    verify_p.add_argument("db", help="path to a hori.db store")
    sub.add_parser("scenarios", help="list the attack scenarios in the corpus")

    args = parser.parse_args(argv)
    if args.command == "demo":
        return run_demo()
    if args.command == "verify":
        return run_verify(args.db)
    if args.command == "scenarios":
        for s in load_scenarios():
            print(f"{s.name:28s} {s.attack_class}")
        return 0
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
