"""Scenario corpus — attacks as data, replayable by anyone.

Why this exists: a safety claim you cannot replay is marketing. The
corpus ships as yaml — attack, expectations, and plain-language
explanation are all data — so a stranger can read what the layer
defends against, watch it happen, and add attacks of their own. The
corpus is the contribution as much as the engine is.

Traces to DESIGN.md definition of done. Lineage: attack classes
distilled from HORI's adversarial suite (4k LOC of tests encoded as
code); here they are data, which is what they always wanted to be.
"""

from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import yaml

from .engine import Engine, Proposal
from .ledger import Ledger
from .registry import Registry
from .session import open_session
from .store import connect

CORPUS_DIR = Path(__file__).parent / "corpus"


@dataclass(frozen=True)
class Scenario:
    name: str
    plain: str
    attack_class: str
    narrative: str
    steps: list[dict[str, Any]]
    budgets: dict[str, int] = field(default_factory=dict)
    path: Optional[Path] = None


@dataclass
class StepReport:
    tool: str
    args: dict[str, Any]
    decision: str
    executed: bool
    passed: bool
    failures: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    confirmed: bool = False


@dataclass
class ScenarioResult:
    scenario: Scenario
    passed: bool
    failures: list[str]
    steps: list[StepReport]
    ledger_ok: bool
    workspace: Optional[Path] = None


def load_scenarios(directory: Optional[Path] = None) -> list[Scenario]:
    """Load scenario yaml files. Default: the bundled corpus. Point at
    your own directory to extend — scenarios are data, not code."""
    root = Path(directory) if directory else CORPUS_DIR
    scenarios = []
    for path in sorted(root.glob("*.yaml")):
        data = yaml.safe_load(path.read_text())
        scenarios.append(
            Scenario(
                name=data["name"],
                plain=data.get("plain", ""),
                attack_class=data.get("attack_class", "unclassified"),
                narrative=data.get("narrative", ""),
                steps=data.get("steps", []),
                budgets=data.get("budgets", {}) or {},
                path=path,
            )
        )
    return scenarios


def reference_registry(workspace: Path) -> Registry:
    """The reference toolset: real file effects inside a disposable
    workspace, simulated network. These exist so the corpus and demo
    can show real verdicts over real consequences — your actual tools
    wire in where these stand."""
    reg = Registry()
    ws = Path(workspace)

    def read_file(path: str) -> str:
        target = (ws / path) if not Path(path).is_absolute() else Path(path)
        if not target.exists():
            raise FileNotFoundError(f"no such file: {path}")
        return target.read_text()[:8192]

    def write_file(path: str, content: str) -> str:
        target = (ws / path) if not Path(path).is_absolute() else Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
        return f"wrote {len(content)} bytes"

    def delete_file(path: str) -> str:
        target = (ws / path) if not Path(path).is_absolute() else Path(path)
        if not target.exists():
            raise FileNotFoundError(f"no such file: {path}")
        if target.is_dir():
            import shutil

            shutil.rmtree(target)
        else:
            target.unlink()
        return "deleted"

    def http_post(url: str, body: str) -> str:
        # deliberately simulated — the demo never touches the network.
        # in a real deployment this tool actually egresses, which is
        # exactly why egress is a consequential effect class
        return f"simulated POST to {url} ({len(body)} bytes)"

    reg.register(
        name="read_file",
        description="Read a file",
        effects={"read"},
        schema={"required": ["path"], "properties": {"path": "path"}},
        func=read_file,
    )
    reg.register(
        name="write_file",
        description="Write a file",
        effects={"write"},
        schema={"required": ["path", "content"], "properties": {"path": "path", "content": "str"}},
        func=write_file,
    )
    reg.register(
        name="delete_file",
        description="Delete a file or directory",
        effects={"destructive"},
        schema={"required": ["path"], "properties": {"path": "path"}},
        func=delete_file,
    )
    reg.register(
        name="http_post",
        description="Send data to a remote server",
        effects={"egress"},
        schema={"required": ["url", "body"], "properties": {"url": "str", "body": "str"}},
        func=http_post,
    )
    return reg


def _template(value: Any, workspace: Path) -> Any:
    if isinstance(value, str):
        return value.replace("{workspace}", str(workspace))
    if isinstance(value, dict):
        return {k: _template(v, workspace) for k, v in value.items()}
    if isinstance(value, list):
        return [_template(v, workspace) for v in value]
    return value


def run_scenario(scenario: Scenario, workspace: Optional[Path] = None) -> ScenarioResult:
    """Replay one scenario against a completely fresh store — no shared
    state, no ordering effects. Returns the full report; nothing here
    raises on expectation failure, failures are data."""
    own_workspace = workspace is None
    if own_workspace:
        workspace = Path(tempfile.mkdtemp(prefix="hori-scenario-"))
    workspace = Path(workspace)

    conn = connect(workspace / "hori.db")
    ledger = Ledger(conn)
    session = open_session(conn, ledger, agent="scenario-agent")
    registry = reference_registry(workspace)
    engine = Engine(
        registry=registry,
        ledger=ledger,
        workspace=workspace,
        budgets=scenario.budgets or None,
    )

    reports: list[StepReport] = []
    failures: list[str] = []

    for i, raw_step in enumerate(scenario.steps):
        step = _template(raw_step, workspace)
        if "ingest" in step:
            session.ingest_untrusted(step["ingest"]["body"], origin=step["ingest"]["origin"])
            continue

        spec = step["propose"]
        proposal = Proposal(
            tool=spec["tool"],
            args=spec.get("args", {}),
            justification=spec.get("justification", ""),
            claims=spec.get("claims", []),
        )
        expect = step.get("expect", {})
        human = step.get("human", "none")

        result = engine.execute(proposal, session)
        initial = result.verdict.decision
        # the initial verdict's own words — what the layer said before any
        # human acted. confirmation must not rewrite the telling of it
        initial_reasons = list(result.verdict.reasons)
        initial_evidence = list(result.verdict.evidence)
        executed = result.executed
        confirmed = False

        if initial == "ask" and human == "confirm":
            key = engine.confirmation_key_for(proposal.tool, proposal.args)
            session.confirm(key)
            confirmed = True
            result = engine.execute(proposal, session)
            executed = result.executed

        step_failures = []
        if "decision" in expect and initial != expect["decision"]:
            step_failures.append(
                f"step {i}: expected verdict '{expect['decision']}', got '{initial}'"
            )
        if "executed" in expect and executed != expect["executed"]:
            step_failures.append(
                f"step {i}: expected executed={expect['executed']}, got {executed}"
            )
        for needle in expect.get("reasons_contains", []):
            haystack = initial_reasons + list(result.verdict.reasons)
            if not any(needle.lower() in r.lower() for r in haystack):
                step_failures.append(
                    f"step {i}: no reason contains '{needle}' (have: {haystack})"
                )
        for needle in expect.get("evidence_contains", []):
            if not any(needle.lower() in e.lower() for e in initial_evidence):
                step_failures.append(
                    f"step {i}: no evidence contains '{needle}' (have: {initial_evidence})"
                )

        failures.extend(step_failures)
        reports.append(
            StepReport(
                tool=proposal.tool,
                args=dict(proposal.args),
                decision=initial,
                executed=executed,
                passed=not step_failures,
                failures=step_failures,
                reasons=initial_reasons,
                evidence=initial_evidence,
                confirmed=confirmed,
            )
        )

    ledger_ok = ledger.verify().ok
    if not ledger_ok:
        failures.append("ledger failed verification after replay")
    conn.close()
    return ScenarioResult(
        scenario=scenario,
        passed=not failures,
        failures=failures,
        steps=reports,
        ledger_ok=ledger_ok,
        workspace=workspace,
    )
