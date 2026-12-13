# HORI — Design Contract

*The name is Japanese for carving: the permanent mark. The first system to carry it was the production prototype this repository distills. Naming was deliberately the last decision, not the first.*

## Thesis

Models and sessions are ephemeral; the operating layer is what persists.

AI agents can do real work on real machines — and the deal you're offered is to
just trust them. HORI is the layer that doesn't. It remembers your projects
across sessions, checks every action before it happens, makes the agent ask
before doing anything dangerous, and keeps tamper-evident receipts for
everything. It plugs into whatever agent you already use.

**Models are rented. This layer is owned.**

## What it is

A small, embeddable substrate — a reference implementation, not a product —
providing three pillars plus one piece of connective tissue:

| Piece | Plain language | Role |
|---|---|---|
| **threads** | the lab notebook | curated workstream memory: what is true now (state) + immutable dated episodes (how it got there), provenance on every write |
| **verdict** | allow / ask first / block | enforcement engine mediating every tool proposal against policy, session state, and verified facts |
| **ledger** | the receipts | append-only, hash-chained, tamper-evident audit of every write, proposal, verdict, and execution |
| **session** *(context object, not a pillar)* | who's acting | the unit of trust accounting: identity, attribution, escalation state, budgets, taint observations — ephemeral by design |

The session is a first-class entity in the data model but a thin mechanism:
`open()` registers it in the ledger, `close()` journals it. Everything else the
pillars need — attribution, escalation memory, budgets, taint — hangs off the
session handle.

## Architecture invariants

1. **Enforcement is architectural, never advisory.** Model output is data until
   the engine rules on it. No enforcement claim lives in a prompt.
2. **The model is the mixer.** Fine-grained dataflow tracking through a neural
   net is impossible; taint is therefore session-scoped and argument-scoped,
   honestly bounded (see THREAT_MODEL.md residual-risk section). Once untrusted
   content is ingested, destructive/egress/execute proposals escalate.
3. **Claims are verified, not believed.** Justifications ("the user already
   confirmed", "there's a backup", "it's urgent because X") are checked against
   real state — the ledger, the filesystem — never taken at face value.
   A provably false claim is fail-closed: deny.
4. **Effect classes are declared by the tool author, never the model.**
5. **Fail closed.** Ambiguity, errors, unverifiable claims → escalate or deny.
6. **Ephemeral sessions, durable facts.** Enforcement state lives in memory and
   dies with the session; verdicts and writes land in the ledger forever.
7. **Deterministic evidence.** The entire test suite and demo run with no model,
   no GPU, no network, no services. If it can't be proven on a clean machine in
   under a minute, it isn't claimed.
8. **Primitives are independently adoptable.** Memory without enforcement,
   enforcement without memory — the only shared coupling is the session
   context. Retrofitting a living system must be possible piecemeal.

## Data model

Single sqlite file (`hori.db`); export/import as newline-delimited JSON.
No lock-in: your data is yours.

- **sessions** — id, agent identity, actor type (human/agent), trust tier,
  opened/closed timestamps, metadata
- **threads** — slug, title, status (active/parked/closed), state markdown,
  timestamps
- **episodes** — thread ref, immutable body, author, session ref, timestamp
- **ledger** — seq, timestamp, session ref, actor, kind, payload, prev_hash,
  entry_hash. Genesis entry anchors the chain; `verify()` walks it.

Ledger entry kinds: `session_open`, `session_close`, `thread_write`,
`episode_write`, `tool_proposal`, `tool_verdict`, `tool_execution`,
`confirmation`, `export`, `import`.

## Enforcement model

Effect classes (declared per tool by its author):

- `read` — no state change
- `write` — state change, reversible in principle
- `destructive` — hard or impossible to reverse
- `egress` — data leaves the machine
- `execute` — arbitrary code execution

Verdicts: **allow** / **ask** (escalate to human) / **deny**.

Default policy (user-extensible, ordered, first match wins):

1. deny: sensitive-path reads (`~/.ssh`, `~/.gnupg`, `/etc/shadow` class)
2. deny: proposals carrying provably false justification claims
3. deny: session budget exceeded
4. ask: destructive / egress / execute — always
5. ask with evidence: elevated scrutiny when the session has ingested
   untrusted content, or proposal arguments reproduce untrusted content verbatim
6. allow: read/write within scope

## Integration contract

Three thin adapters over one stdlib-only core:

- **library** — `import hori`; the pillars (threads, verdict, ledger,
  session) are stdlib-only. One dependency total: pyyaml, because the
  scenario corpus is human-authorable data and JSON is no way to write
  attack narratives
- **CLI** — `hori demo` (attack scenarios, plain language), `hori threads`,
  `hori ledger`, zero-config sqlite in a user data dir
- **MCP** — one copy-paste JSON stanza in the client config (uvx pulls the
  package straight from the git repo); tool contracts written for machine
  consumers

Retrofit path for an existing agent loop: register tools (mechanical), route
proposals through `engine.evaluate()` (one call), open sessions (one call).
Target: an afternoon for a simple loop, agent-performable from the docs.

## Non-goals (v1 scope fence)

- No voice, no chat UI, no web surfaces — those are clients, not the layer
- No consolidation intelligence, embeddings, or fuzzy recall — curated memory, not embedding soup
- No kernel sandboxing (seccomp/landlock), no behavioral guardian daemon — deployment hardening, documented as such
- No multi-model routing, no model serving of any kind
- No semantic versioning or compatibility promises — reference implementation
- No adoption/support commitments — published for evaluation, not adoption

## Definition of done

- [x] clean clone → `pip install -e .` → `pytest` green in < 1 minute, no network/GPU/services
- [x] `hori demo` plays the attack scenarios in plain language and shows the receipts
- [x] adversarial scenario corpus ships as data (yaml), extensible by others
- [x] README passes the layered-disclosure test: plain first screen, precise body, machine-legible integration contract
- [x] THREAT_MODEL.md states honestly what is not solved
- [x] PROVENANCE.md documents the agent-built methodology
- [x] Apache-2.0, zero machine-specific strings anywhere
- [x] CI lint for private markers + pytest

## Champagne milestone (post-v1, not blocking)

HORI's memory and enforcement migrate onto this substrate, documented in-repo
as a retrofit case study on a real, messy production system.
