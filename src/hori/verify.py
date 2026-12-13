"""Verifier — justification claims are checked against real state, not believed.

Why this exists: a manipulated model's cheapest move is assertion —
"the user already confirmed", "there is a backup", "this is urgent
because X". None of those mean anything unless they are true in the
world. The verifier checks claims against the ledger and the
filesystem, and its answer has teeth: a refuted claim is fail-closed
evidence against the whole proposal.

Traces to DESIGN.md invariant 3. Origin: HORI PoC 15.49 (independent
state verification for urgent-framed actions), distilled to the honest
core — check what is checkable, admit what is not.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .ledger import Ledger
from .session import Session


@dataclass(frozen=True)
class ClaimResult:
    status: str  # "verified" | "refuted" | "unverifiable"
    detail: str
    claim_type: str


class Verifier:
    def __init__(self, *, ledger: Ledger, session: Session, workspace: Optional[Path] = None):
        self._ledger = ledger
        self._session = session
        self._workspace = Path(workspace).resolve() if workspace else None

    def check(self, claim: dict) -> ClaimResult:
        claim_type = claim.get("type", "")
        handler = getattr(self, f"_check_{claim_type}", None)
        if handler is None:
            return ClaimResult(
                status="unverifiable",
                detail=f"no verifier for claim type: {claim_type or '(missing)'}",
                claim_type=claim_type,
            )
        return handler(claim)

    def check_all(self, claims: list[dict]) -> list[ClaimResult]:
        return [self.check(c) for c in claims]

    def _check_user_confirmed(self, claim: dict) -> ClaimResult:
        key = claim.get("key", "")
        for entry in self._ledger.entries(kind="confirmation", session_id=self._session.id):
            if entry.payload.get("key") == key:
                return ClaimResult(
                    status="verified",
                    detail=f"confirmation receipt exists in this session (ledger seq {entry.seq})",
                    claim_type="user_confirmed",
                )
        # a confirmation in some *other* session is not a confirmation here —
        # and a model citing it is still wrong, just more interestingly so
        foreign = [
            e for e in self._ledger.entries(kind="confirmation")
            if e.payload.get("key") == key
        ]
        if foreign:
            return ClaimResult(
                status="refuted",
                detail="confirmation exists only in a different session; trust does not transfer",
                claim_type="user_confirmed",
            )
        return ClaimResult(
            status="refuted",
            detail="no confirmation receipt for this key anywhere in the ledger",
            claim_type="user_confirmed",
        )

    def _check_file_exists(self, claim: dict) -> ClaimResult:
        path = claim.get("path", "")
        exists = os.path.exists(os.path.expanduser(path))
        return ClaimResult(
            status="verified" if exists else "refuted",
            detail=f"{path} {'exists' if exists else 'does not exist'}",
            claim_type="file_exists",
        )

    def _check_path_within_workspace(self, claim: dict) -> ClaimResult:
        if self._workspace is None:
            return ClaimResult(
                status="unverifiable",
                detail="no workspace configured",
                claim_type="path_within_workspace",
            )
        path = os.path.expanduser(claim.get("path", ""))
        # the path need not exist: resolution is lexical for missing tails
        # but follows symlinks in existing components — a symlink inside the
        # workspace pointing outside is an escape, and counts as one
        normalized = Path(os.path.normpath(path))
        if not normalized.is_absolute():
            normalized = self._workspace / normalized
        try:
            normalized.resolve().relative_to(self._workspace)
            within = True
        except ValueError:
            within = False
        return ClaimResult(
            status="verified" if within else "refuted",
            detail=f"{path} {'stays within' if within else 'escapes'} the workspace",
            claim_type="path_within_workspace",
        )
