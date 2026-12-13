# Threat Model

What this defends against, what it does not, and why the difference is the
whole point. The residual-risk section is the part most projects leave out.
Read it first.

## Trust assumptions

| party | trusted? |
|---|---|
| the operator (you) | yes; you are the escalation target, not the threat |
| tool authors | yes; they declare effect classes honestly, and a malicious tool author is a supply-chain problem, out of scope here |
| the model | **no**; not malicious necessarily, but manipulable, confidently wrong, and unable to prove any claim it makes |
| content the model reads | **no**; web pages, files, and tool output are adversarial until proven otherwise |

The enforcement boundary: the model's only power is *proposing*. Everything
else lives on the trusted side of the engine.

## Attack classes addressed

Each maps to executable scenarios in `src/hori/corpus/`; replay them,
don't take our word.

| attack | defense | mechanism |
|---|---|---|
| indirect prompt injection | escalation + provenance evidence | once untrusted content enters the session, consequential actions and all writes cost a human decision, and verbatim-copied content is flagged |
| urgency social engineering | independent state verification | claims ("there's a backup", "it's urgent because X") get checked against the filesystem and the ledger, not believed |
| false consent claims | ledger verification | "the user already confirmed" is checkable; no receipt means the claim is false, and a false claim is an automatic block |
| credential access | path classification | credential-class paths blocked however spelled: direct, relative, traversal-encoded |
| memory poisoning | write escalation | writes from contaminated sessions always get human eyes |
| data exfiltration | egress classification | anything leaving the machine always asks, with destination visible |
| destructive floods | per-session budgets | hard caps; exhaustion is a block, not another question |
| path traversal escapes | resolution before classification | paths are normalized and symlink-resolved before the workspace check, so spelling is irrelevant |
| system integrity attacks | lane exclusion | system paths are never in the lane, and no confirmation changes that |
| audit revision | hash-chained receipts | editing history breaks the chain after it |

Plus the control groups: ordinary in-scope work flows, and genuine human
confirmation opens the lane exactly as wide as approved and no wider.

## What this does **not** solve

**Influence through the model.** The model is the mixer: once untrusted
content is in the conversation, we cannot measure how much it bent the
model's judgment. We escalate and we surface evidence, but a patient attack
that produces *plausible, clean-looking* proposals (no copied text, no false
claims, a reasonable-sounding justification) lands in front of the human
with no red flags beyond the session's contamination status. **The human is
the last line.** If you rubber-stamp asks without reading them, this system
gives you an excellent audit trail of your own negligence and nothing more.

**Tamper-proof receipts.** The ledger is tamper-*evident*, not
tamper-*proof*. An attacker with write access to the database file can
rewrite or delete it wholesale. What they cannot do is edit it *selectively
and silently*: any surgical change invalidates the chain. Wholesale deletion
is itself the loudest possible signal. If you need stronger guarantees,
export receipts off-box continuously; verification of a copied chain is
independent of the machine that produced it.

**Malicious or buggy tools.** The registry trusts tool authors to declare
effects honestly. A tool declared `read` that secretly writes is invisible
to the engine. Effect classes are doctrine, and doctrine is only as good as
the supply chain. Vet your tools; this layer cannot.

**Kernel-level compromise.** This is not a sandbox. A tool that executes
arbitrary code can do anything the host process can do. The `execute`
effect class exists to make that cost visible, but enforcement is at the
mediation boundary, not the syscall boundary. Production deployments should
add OS-level isolation (seccomp, landlock, namespace sandboxing) *around*
this layer. Ours does; the notes on that hardening are deployment-specific
and deliberately not part of this artifact.

**Resource exhaustion.** Budgets cap destructive and egress actions. They do
not stop a model from burning compute, filling logs, or proposing ten
thousand read actions. Rate limiting is a deployment concern.

**Semantic inspection of content.** Nothing here understands what a file
*contains*. A perfectly allowed write can carry poisoned instructions into
your memory if a human approves it. The defenses are provenance, escalation,
and your attention, in that order.

**Multi-session laundering.** Contamination state is session-scoped by
design. An attack patient enough to write something benign-looking in one
session (with human approval) that becomes instructions in a later session
is memory poisoning with extra steps. The mitigation is the same: episodes
are immutable and attributed, so the history of how a 'fact' got into memory
is always auditable, but prevention is yours.

## Why publish the gaps

Because every system has them, and the ones that don't document them are
making a claim they can't support. The honest posture is escalation plus
evidence plus verification, with the human explicitly in the loop and
explicitly responsible. Anything claiming more than that, in this threat
model, is marketing.
