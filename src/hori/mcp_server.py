"""MCP adapter — the memory pillar as a plug-in surface for any agent.

Why this exists: adoption is a copy-paste. One stanza in the client's
MCP config and the agent gains curated workstream memory with
provenance and receipts built in — across sessions, across models,
across whichever client they use this year.

Scope note, honestly stated: this adapter exposes the memory pillar.
Enforcement mediation is for the agent's own tool surface — the host
mediates what the agent can do; hori mediates what hori tools do.
Tool descriptions are written for machine consumers because the
integrator is increasingly an agent reading them, not a human.

Traces to DESIGN.md 'Integration contract'.
"""

from __future__ import annotations

import functools
import os
import threading
from pathlib import Path

from fastmcp import FastMCP

from .ledger import Ledger
from .session import open_session
from .store import connect
from .threads import ThreadStore

DEFAULT_HOME = Path.home() / ".local" / "share" / "hori"


def _home() -> Path:
    return Path(os.environ.get("HORI_HOME", DEFAULT_HOME))


def build_server(agent: str = "mcp-agent") -> FastMCP:
    """Build the hori MCP server bound to the local store.

    One hori session per server process: everything the agent writes
    through this connection is attributed to it, because memory without
    attribution is gossip.
    """
    home = _home()
    home.mkdir(parents=True, exist_ok=True)
    # fastmcp dispatches tool calls on worker threads; sqlite objects
    # are thread-local by default. check_same_thread=False plus a
    # serialization lock: correct because operations are microsecond-scale
    # and this is an embedded single-file store by design
    conn = connect(home / "hori.db", check_same_thread=False)
    ledger = Ledger(conn)
    threads = ThreadStore(conn, ledger)
    session = open_session(conn, ledger, agent=agent)

    lock = threading.RLock()

    def synced(fn):
        @functools.wraps(fn)
        def wrapper(*a, **kw):
            with lock:
                return fn(*a, **kw)
        return wrapper

    mcp = FastMCP(
        "hori",
        instructions=(
            "HORI provides curated workstream memory: threads hold what is "
            "true now; episodes are immutable dated entries recording how it "
            "got there. Every write is attributed and receipted. Use threads "
            "to maintain continuity across sessions: read the thread for "
            "whatever you are working on at session start, append an episode "
            "when meaningful state changes."
        ),
    )

    @mcp.tool()
    @synced
    def thread_create(slug: str, title: str) -> str:
        """Create a workstream thread. slug: short lowercase identifier
        (e.g. 'rig-upgrade'). title: human-readable name. Threads are the
        unit of continuity — one per project or investigation."""
        if threads.get(slug) is not None:
            return f"thread already exists: {slug}"
        threads.create(slug, title, author=session.agent, session_id=session.id)
        return f"created thread: {slug}"

    @mcp.tool()
    @synced
    def thread_list(status: str = "") -> str:
        """List threads, optionally filtered by status
        ('active', 'parked', 'closed'). Empty string lists all."""
        rows = threads.list(status=status or None)
        if not rows:
            return "no threads"
        return "\n".join(f"{t.slug} [{t.status}] — {t.title}" for t in rows)

    @mcp.tool()
    @synced
    def thread_read(slug: str) -> str:
        """Read a thread's current state: what is true now. Read this when
        picking up a workstream, before trusting anything you remember."""
        t = threads.get(slug)
        if t is None:
            return f"unknown thread: {slug}"
        return f"# {t.title} [{t.status}]\n\n{t.state_md or '(no state yet)'}"

    @mcp.tool()
    @synced
    def thread_update_state(slug: str, state_md: str) -> str:
        """Replace a thread's state: what is true now. Curated, not
        appended — this is the current truth, episodes hold the history."""
        if threads.get(slug) is None:
            return f"unknown thread: {slug}"
        threads.update_state(slug, state_md, author=session.agent, session_id=session.id)
        return f"updated state: {slug}"

    @mcp.tool()
    @synced
    def episode_append(slug: str, body: str) -> str:
        """Append an immutable dated episode to a thread: what changed,
        files touched, open issues, how verified. Episodes cannot be
        edited — write them carefully."""
        if threads.get(slug) is None:
            return f"unknown thread: {slug}"
        ep = threads.append_episode(slug, body, author=session.agent, session_id=session.id)
        return f"episode {ep.id} appended to {slug} by {session.agent}"

    @mcp.tool()
    @synced
    def episode_search(needle: str) -> str:
        """Substring search across all episode bodies. Returns matching
        episodes with thread, date, and author."""
        hits = threads.episode_search(needle)
        if not hits:
            return f"no episodes match: {needle}"
        return "\n\n".join(
            f"[{h.thread_slug} #{h.id} {h.created_at} by {h.author}]\n{h.body}"
            for h in hits[:10]
        )

    @mcp.tool()
    @synced
    def ledger_verify() -> str:
        """Re-walk the receipt chain, recomputing every hash. Anything
        edited in history shows up as a break. Returns chain status."""
        report = ledger.verify()
        if report.ok:
            return f"ok: {report.entries_checked} entries, chain intact"
        return f"FAILED at entry {report.first_failure_seq}: {report.detail}"

    return mcp


def main() -> None:
    agent = os.environ.get("HORI_AGENT", "mcp-agent")
    build_server(agent=agent).run()


if __name__ == "__main__":
    main()
