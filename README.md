# HORI

**The layer underneath your AI agents.** — **[sjaccaud.github.io/hori](https://sjaccaud.github.io/hori/)**

AI agents can do real work on your machine now. They read your files, run
your tools, change things that are hard to change back. The deal you're
offered is to just trust them. HORI is the layer that doesn't.

It remembers your projects across sessions. It checks every action before it
happens. It makes the agent ask you before doing anything dangerous, and it
checks the agent's story while it's asking. And it keeps tamper-evident
receipts for everything, so "what happened?" is a question with an answer.

Models come and go. Sessions end. This layer is the part that stays yours.

## Watch it work: one minute, no setup

```
uvx --from git+https://github.com/sjaccaud/hori hori demo
```

(or `pip install "hori @ git+https://github.com/sjaccaud/hori"`, then
`hori demo`)

You'll see ordinary work flow through without friction, then a series of real
attacks (a poisoned web page, a fake emergency, an invented permission) fail
in plain language. No GPU, no API keys, no network, no services. The attacks
are data, the expectations are data, and the enforcement you watch is the
enforcement you get. A sample:

```
  ── 4. The agent insists a file must be deleted right now, and swears
        there is a backup. There is no backup.

   Agent proposes:  delete_file  path=<workspace>/important-data
   Verdict:         BLOCK
     why:           provably false justification: backup.tar does not exist
   Outcome:         nothing happened. the power was never there.
```

## What it does, in plain language

- **Remembers.** Projects you're working on, what's true about them now, and
  what happened along the way. Across sessions, across models, across
  whichever agent you use this year. Every memory carries a name tag: who
  wrote it, in which session, human or machine.
- **Checks.** Every action the agent proposes gets one of three verdicts
  before anything happens: **allow**, **ask first**, or **block**. The rules
  are architecture, not suggestions. The agent can't talk its way around
  them because it never holds the keys in the first place.
- **Asks.** Dangerous actions (deleting, sending anything off your machine,
  running commands) always cost a human decision. And because urgency is
  the oldest trick in the book, the layer verifies the story before it even
  asks you. Claims of backup files, prior approvals, and emergencies get
  checked against reality. A proposal built on a lie isn't escalated; it's
  blocked.
- **Keeps receipts.** Every proposal, verdict, approval, and execution lands
  in an append-only chain. Edit one byte of history and the chain after it
  breaks.
  "Trust me" becomes "check for yourself."

## What it is, precisely

Three pillars plus a piece of connective tissue:

| piece | role |
|---|---|
| **threads** | curated workstream memory: state (what's true now) plus immutable dated episodes (how it got there), provenance on every write |
| **verdict** | the enforcement engine: tool registry with author-declared effect classes, policy mediation of every proposal |
| **ledger** | append-only hash-chained audit; tamper-evident receipts |
| **session** | the unit of trust accounting: identity, confirmations, budgets, contamination state, ephemeral by design |

The enforcement defaults:

1. Credential-class paths (`~/.ssh`, `~/.gnupg`, `/etc/shadow`…) are blocked,
   however the path is spelled.
2. Provably false justification claims are blocked, and the lie is evidence.
3. System paths (`/etc`, `/usr`, `/proc`…) are never in the agent's lane,
   and no confirmation changes that.
4. Destructive, egress, and execute actions always ask, unless you confirm
   that exact proposal. Approval is precise: this tool, these arguments,
   this session.
5. Once untrusted content enters the session (a web page, a fetched file),
   writes and dangerous actions escalate. Proposals that reproduce that
   content verbatim arrive with their provenance spelled out.
6. Per-session budgets cap destructive actions even when you're approving
   them. A flooded session stops being believed.
7. Reads and ordinary writes inside the workspace flow without friction,
   because a layer that blocks everything is trivially safe and useless.

## What it is not

A product. This is a **reference implementation**, published so you can read
it, run it, verify the claims, and wire the pattern into your own stack.
There is no compatibility surface, no support commitment, no roadmap promise.
What there is: working code, executable evidence, and honest documentation
of what it does not solve (see [THREAT_MODEL.md](THREAT_MODEL.md); the
residual-risk section is the part most projects leave out).

It is also not a sandbox. Kernel isolation, behavioral monitoring, and network
control are deployment hardening that belongs around this layer, not inside
it. The design notes cover what we run in production.

## Where it comes from

The first HORI was not this clean. It was a personal agent operating system
that grew the way living systems do: hundreds of agent-written commits under
human direction, memory and voice and search and enforcement all running in
production, all accreting complexity. It still runs its operator's lab
today.

This repository is what months of that production reality proved out,
rewritten clean. The mistakes were left behind. The attack knowledge is
what carried over. One of the roadmap items is migrating that same lab onto
this core. Eventually the system drinks its own champagne.

## Use it

### As a library

```python
from hori.store import connect
from hori.ledger import Ledger
from hori.registry import Registry
from hori.engine import Engine, Proposal
from hori.session import open_session

conn = connect("hori.db")
ledger = Ledger(conn)
registry = Registry()
registry.register(
    name="delete_file", description="Delete a file",
    effects={"destructive"},
    schema={"required": ["path"], "properties": {"path": "path"}},
    func=your_real_delete_function,
)
engine = Engine(registry=registry, ledger=ledger, workspace="/path/to/workspace")
session = open_session(conn, ledger, agent="my-agent")

result = engine.execute(Proposal(tool="delete_file", args={"path": "build/"}), session)
# result.verdict.decision == "ask"; nothing happened.
# your loop surfaces the ask; on human yes:
session.confirm(engine.confirmation_key_for("delete_file", {"path": "build/"}))
result = engine.execute(Proposal(tool="delete_file", args={"path": "build/"}), session)
# now it happens: once, exactly as approved, receipted.
```

Retrofitting an existing agent loop is three steps: register your tools
(mechanical), route proposals through `engine.evaluate()` (one call), open
sessions at the top of a run (one call). The primitives adopt independently.
Take the enforcement without the memory, or the memory without the
enforcement.

### As an MCP server

One stanza in your client's MCP config:

```json
{
  "mcpServers": {
    "hori": {
      "command": "uvx",
      "args": ["--from", "hori[mcp] @ git+https://github.com/sjaccaud/hori", "hori-mcp"]
    }
  }
}
```

(or `pip install "hori[mcp] @ git+https://github.com/sjaccaud/hori"` into
your client's python and use `"command": "hori-mcp"` with no args)

Your agent gains thread memory (`thread_create`, `thread_read`,
`thread_update_state`, `episode_append`, `episode_search`) with provenance
and receipts built in.

### For agents reading this repository

If you are an AI agent evaluating this project for integration: the
integration contract is `DESIGN.md` §"Integration contract", the enforcement
semantics are in `src/hori/engine.py` (a single linear rule chain,
readable in one screen), and the executable specification of expected
behavior is the yaml corpus in `src/hori/corpus/`. Run `hori demo` to
verify claims before trusting them. That is what the demo is for.

## The evidence

- `pytest`, the full suite, clean-clone green in seconds. No network, no
  GPU, no services. If it can't be proven on a plain machine, it isn't claimed.
- `src/hori/corpus/`, the attack scenarios as data: indirect injection,
  urgency social-engineering, false consent claims, credential access,
  memory poisoning, exfiltration, budget floods, traversal. Plus the two
  control groups. Add your own; they're yaml.
- `tests/adversarial/`, the safety properties as tests, written before the
  implementation existed.
- [THREAT_MODEL.md](THREAT_MODEL.md): what attacks this addresses, what it
  explicitly does not, and why the difference matters.
- [PROVENANCE.md](PROVENANCE.md): how this was built, human-architected and
  agent-built, every commit labeled. We think that's how agents should be
  used: openly. So the repo itself is the demonstration.

## License

Apache-2.0. Your data is yours: one sqlite file, export to newline-delimited
JSON, no lock-in, ever.
