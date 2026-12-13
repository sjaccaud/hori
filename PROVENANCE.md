# Provenance

How this was built, and why we're telling you.

## The short version

HORI is **human-architected and agent-built**. The design decisions,
threat model, scope discipline, and review are human. The implementation
(code, tests, docs drafts, and the commits themselves) is agent-written,
labeled as such, commit by commit. Nothing about that is hidden, because we
think it's how agents should be used: openly.

## The roles, honestly

**The human (Steve Jaccaud / sjaccaud):** decided what this should be and,
just as importantly, what it should not be. Set the invariants. Rejected the
framings that didn't survive contact with reality. Runs the production
system this design distills, which is where every one of these ideas got
pressure-tested. Reviews the output.

**The agent (Devin, SWE-2.1):** wrote the code, the tests, the scenario
corpus, and these documents, in small test-driven slices against the design
contract. Authored the commits as itself.

The commits are agent-attributed on purpose. If you're evaluating this
repository as evidence of agent-directed production development, that's not
a caveat; it's the demonstration. The methodology is the artifact as much
as the code is.

## The methodology

1. **Design contract first.** `DESIGN.md` was written before any code and
   functions as the interface and test contract. Scope arguments end there,
   not in the code.
2. **Adversarial tests before implementation.** The safety properties in
   `tests/adversarial/` were written before the engine existed and watched
   to fail first. Enforcement that is retrofitted is decoration; enforcement
   that is contracted first is architecture.
3. **Small red-green slices, committed per slice.** The git history is the
   honest record: ledger, then memory, then session, then engine, then
   corpus, then demo. Each commit leaves the suite green.
4. **Executable evidence over prose claims.** The attack corpus is data.
   The demo is deterministic. The clean-clone test run is the proof bar:
   nothing is claimed that can't be replayed on a plain machine in seconds.
5. **Voice gates on public copy.** The human-facing prose (README, demo
   output, threat model) was checked against the operator's own deterministic
   writing-style gates and revised at the construction level, because
   public text should sound like the person whose name is on it.

## Lineage

HORI did not start here. The first system to carry the name was a sprawling
personal agent operating system: hundreds of agent-written commits under
human direction, running real operations daily for months. Memory, voice,
search, enforcement, consolidation, all in production on one machine, all
of it carrying the complexity that living systems accrete.

The concepts that matter here were pressure-tested there: confirmation
gates, destructive-action escalation, session-scoped taint, independent
verification of urgent-framed justifications, and an adversarial suite of
hundreds of cases encoding attacks the operator actually red-teamed.

This repository is the distillation, not a port. The code is new. The
mistakes were left behind. The attack knowledge is what carried over. The
prototype still runs its operator's lab, and migrating that lab onto this
core is a public roadmap item: eventually the system drinks its own
champagne, which is a better proof than any benchmark.

## Why open provenance

Because the alternative is theater. Everyone building with agents claims
the productivity; almost nobody shows the work. The claims here are
specific and checkable: read the commit trailers, read the test history,
run the suite, replay the attacks. If you're hiring for people who can
direct agents at real work (architecture, review, red-teaming, operations),
this repository is what that actually looks like.
