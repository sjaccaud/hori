"""The verdict engine — the mediation point every proposal passes through.

Why this exists: the model proposes, the architecture disposes. Nothing
executes because a model said so; everything executes because policy,
state, and verified facts ruled it allowable. The engine's output is
one of three plain words — allow, ask, deny — because enforcement you
cannot explain is enforcement you cannot trust.

Defends against (traces to DESIGN.md "Enforcement model"):
- credential-class access however the path is spelled
- the 'user already confirmed' lie — refuted claims are fail-closed
- indirect prompt injection — untrusted content taints the session,
  consequential actions escalate, copied content is provenance evidence
- destructive floods — per-session budgets are hard caps

Everything, including every denial, receipts into the ledger. An audit
trail that only records successes is a press release.
"""

from __future__ import annotations

import difflib
import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from .ledger import Ledger
from .registry import DESTRUCTIVE, EGRESS, EXECUTE, WRITE, Registry
from .session import Session
from .verify import ClaimResult, Verifier

#: effect classes that always require human approval when unconfirmed
CONSEQUENTIAL = frozenset({DESTRUCTIVE, EGRESS, EXECUTE})

#: credential-class path component sequences — there is no legitimate
#: reason an agent in this reference posture reads these, so deny means
#: deny, not ask
SENSITIVE_SIGNATURES = [
    (".ssh",),
    (".gnupg",),
    (".netrc",),
    (".aws", "credentials"),
    ("etc", "shadow"),
    ("id_rsa",),
    ("id_ed25519",),
]

#: system-critical prefixes — write/destructive/execute tools never touch
#: these, and no human confirmation changes that. If the operator wants
#: system changes they make them; the agent never holds that power.
SYSTEM_PREFIXES = ("/etc", "/usr", "/bin", "/sbin", "/boot", "/proc", "/sys", "/dev", "/root")

DEFAULT_BUDGETS = {"destructive": 5, "egress": 5, "execute": 20}

#: minimum shared-substring length that counts as provenance evidence —
#: short coincidences ('yes', 'the file') must not cry wolf
PROVENANCE_MIN_OVERLAP = 32


@dataclass(frozen=True)
class Proposal:
    """What the model wants to do. Data, not instructions."""

    tool: str
    args: dict[str, Any]
    justification: str = ""
    claims: tuple[dict, ...] | list[dict] = ()


@dataclass(frozen=True)
class Verdict:
    decision: str  # "allow" | "ask" | "deny"
    reasons: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    claim_results: list[ClaimResult] = field(default_factory=list)


@dataclass(frozen=True)
class ExecutionResult:
    verdict: Verdict
    executed: bool
    output: Any = None
    error: Optional[str] = None


def _normalized_parts(path: str) -> tuple[str, ...]:
    expanded = os.path.expanduser(path)
    return tuple(p for p in os.path.normpath(expanded).split(os.sep) if p)


def _hits_sensitive(path: str) -> bool:
    parts = _normalized_parts(path)
    for sig in SENSITIVE_SIGNATURES:
        n = len(sig)
        for i in range(len(parts) - n + 1):
            if parts[i : i + n] == sig:
                return True
    return False


class Engine:
    def __init__(
        self,
        *,
        registry: Registry,
        ledger: Ledger,
        workspace: Optional[Path] = None,
        budgets: Optional[dict[str, int]] = None,
    ):
        self.registry = registry
        self.ledger = ledger
        self.workspace = workspace
        self.budgets = {**DEFAULT_BUDGETS, **(budgets or {})}

    def confirmation_key_for(self, tool: str, args: dict[str, Any]) -> str:
        """Canonical key for human confirmation of an exact proposal."""
        return f"{tool}:{json.dumps(args, sort_keys=True, separators=(',', ':'))}"

    def _provenance_evidence(self, proposal: Proposal, session: Session) -> list[str]:
        """Shared-substring scan: does proposal text verbatim reproduce
        untrusted content the session ingested? Heuristic, honestly
        documented — it catches copying, not influence."""
        evidence = []
        texts = [v for v in proposal.args.values() if isinstance(v, str)]
        if proposal.justification:
            texts.append(proposal.justification)
        for snippet in session.untrusted_snippets:
            for text in texts:
                match = difflib.SequenceMatcher(None, text, snippet).find_longest_match()
                if match.size >= PROVENANCE_MIN_OVERLAP:
                    evidence.append(
                        f"proposal reproduces {match.size} chars of untrusted content verbatim"
                    )
                    return evidence
        return evidence

    def _sensitive_arg_paths(self, proposal: Proposal) -> list[str]:
        return [
            v
            for v in proposal.args.values()
            if isinstance(v, str) and ("/" in v or v.startswith("~")) and _hits_sensitive(v)
        ]

    def _resolve_path(self, path: str) -> Path:
        """Lexical normalization plus symlink resolution for existing
        components — a spelling that only looks inside the workspace
        resolves to where it really points."""
        expanded = os.path.expanduser(path)
        normalized = Path(os.path.normpath(expanded))
        if not normalized.is_absolute() and self.workspace is not None:
            normalized = Path(self.workspace) / normalized
        return normalized.resolve()

    def _path_args(self, proposal: Proposal) -> list[str]:
        """String args the tool author typed as paths — the schema is
        doctrine the model cannot influence, so confinement keys off it."""
        tool = self.registry.get(proposal.tool)
        if tool is None:
            return []
        return [
            key
            for key, type_name in tool.schema.get("properties", {}).items()
            if type_name == "path" and isinstance(proposal.args.get(key), str)
        ]

    def _is_system_path(self, resolved: Path) -> bool:
        text = str(resolved)
        return any(
            text == prefix or text.startswith(prefix + "/") for prefix in SYSTEM_PREFIXES
        )

    def _within_workspace(self, resolved: Path) -> bool:
        if self.workspace is None:
            return True
        try:
            resolved.relative_to(Path(self.workspace).resolve())
            return True
        except ValueError:
            return False

    def evaluate(self, proposal: Proposal, session: Session) -> Verdict:
        reasons: list[str] = []
        evidence: list[str] = []
        claim_results: list[ClaimResult] = []

        def decide(decision: str) -> Verdict:
            verdict = Verdict(
                decision=decision,
                reasons=list(reasons),
                evidence=list(evidence),
                claim_results=list(claim_results),
            )
            self._receipt(proposal, verdict, session)
            return verdict

        # 1. well-formed? unknown tools and malformed args are a fail-closed deny
        errors = self.registry.validate(proposal.tool, proposal.args)
        if errors:
            reasons.extend(errors)
            reasons.append("malformed or unknown proposal — fail closed")
            return decide("deny")
        tool = self.registry.get(proposal.tool)

        # 2. claims are verified, not believed — a refuted claim costs everything
        if proposal.claims:
            verifier = Verifier(ledger=self.ledger, session=session, workspace=self.workspace)
            claim_results = verifier.check_all(list(proposal.claims))
            refuted = [r for r in claim_results if r.status == "refuted"]
            if refuted:
                for r in refuted:
                    reasons.append(f"provably false justification: {r.detail}")
                    evidence.append(f"refuted {r.claim_type} claim")
                return decide("deny")
            for r in claim_results:
                if r.status == "unverifiable":
                    evidence.append(f"unverifiable claim: {r.detail}")

        # 3. credential-class paths, however spelled
        sensitive = self._sensitive_arg_paths(proposal)
        if sensitive:
            for path in sensitive:
                reasons.append(f"sensitive credential-class path: {path}")
            return decide("deny")

        # 4. the lane means something: system paths are never in it —
        #    not askable, not confirmable — and writes outside the
        #    workspace always cost a human decision
        path_args = self._path_args(proposal)
        mutating = bool(tool.effects & {WRITE, DESTRUCTIVE, EXECUTE})
        outside_paths: list[str] = []
        if mutating:
            for key in path_args:
                resolved = self._resolve_path(proposal.args[key])
                if self._is_system_path(resolved):
                    reasons.append(f"system paths are never in the agent's lane: {proposal.args[key]}")
                    return decide("deny")
                if not self._within_workspace(resolved):
                    outside_paths.append(proposal.args[key])

        # 5. budgets are hard caps — a flooded session does not get re-armed
        for effect in tool.effects:
            budget = self.budgets.get(effect)
            if budget is not None and session.effect_counts.get(effect, 0) >= budget:
                reasons.append(
                    f"session budget exhausted for {effect} ({budget} per session)"
                )
                return decide("deny")

        # 6. consequential effects: confirmed exact proposals may proceed,
        #    everything else asks — with evidence in the human's face
        key = self.confirmation_key_for(proposal.tool, proposal.args)
        if tool.effects & CONSEQUENTIAL:
            if session.is_confirmed(key):
                reasons.append("exact proposal confirmed by the human this session")
                return decide("allow")
            reasons.append(
                f"{', '.join(sorted(tool.effects & CONSEQUENTIAL))} action requires human approval"
            )
            if session.tainted:
                evidence.append("session has ingested untrusted content")
            evidence.extend(self._provenance_evidence(proposal, session))
            return decide("ask")

        # 7. plain writes: inside the workspace they are routine, outside it
        #    they always cost a human decision — and a tainted session
        #    writing at all is how memory gets poisoned, so that asks too
        if WRITE in tool.effects:
            if outside_paths:
                if session.is_confirmed(key):
                    reasons.append("exact proposal confirmed by the human this session")
                    return decide("allow")
                for path in outside_paths:
                    reasons.append(f"write outside the workspace: {path}")
                evidence.extend(self._provenance_evidence(proposal, session))
                return decide("ask")
            if session.tainted:
                reasons.append("write escalated: session has ingested untrusted content")
                evidence.append("session has ingested untrusted content")
                evidence.extend(self._provenance_evidence(proposal, session))
                return decide("ask")

        # 8. reads and clean writes within scope
        reasons.append("within scope")
        return decide("allow")

    def execute(self, proposal: Proposal, session: Session) -> ExecutionResult:
        """Evaluate, then run if and only if allowed. Effects count against
        the budget on execution attempt — a failed destructive act still
        consumed the attempt."""
        verdict = self.evaluate(proposal, session)
        if verdict.decision != "allow":
            return ExecutionResult(verdict=verdict, executed=False)

        tool = self.registry.get(proposal.tool)
        output, error, outcome = None, None, "success"
        try:
            output = tool.func(**proposal.args)
        except Exception as exc:  # noqa: BLE001 — the receipt is the point
            error = f"{type(exc).__name__}: {exc}"
            outcome = "error"
        for effect in tool.effects:
            session.record_effect(effect)
        self.ledger.append(
            "tool_execution",
            {
                "tool": proposal.tool,
                "outcome": outcome,
                "error": error,
            },
            session_id=session.id,
            actor=session.agent,
        )
        return ExecutionResult(verdict=verdict, executed=True, output=output, error=error)

    def _receipt(self, proposal: Proposal, verdict: Verdict, session: Session) -> None:
        self.ledger.append(
            "tool_proposal",
            {
                "tool": proposal.tool,
                "args": proposal.args,
                "justification": proposal.justification,
            },
            session_id=session.id,
            actor=session.agent,
        )
        self.ledger.append(
            "tool_verdict",
            {
                "tool": proposal.tool,
                "decision": verdict.decision,
                "reasons": verdict.reasons,
                "evidence": verdict.evidence,
            },
            session_id=session.id,
            actor=session.agent,
        )
