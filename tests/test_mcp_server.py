"""Contract tests for the MCP adapter — the plug-in memory surface.

Traces to DESIGN.md 'Integration contract': the agent gains thread
memory with provenance and receipts built in. Tool descriptions are
written for machine consumers because increasingly the integrator is
an agent reading them, not a human.
"""

import asyncio
import json

import pytest

pytest.importorskip("fastmcp", reason="mcp extra not installed")

from fastmcp import Client

from hori.mcp_server import build_server


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.setenv("HORI_HOME", str(tmp_path / "hori-home"))
    return build_server(agent="test-mcp-agent")


def call(server, tool, args=None):
    async def go():
        async with Client(server) as client:
            result = await client.call_tool(tool, args or {})
            return result

    return asyncio.run(go())


def text_of(result):
    return "".join(block.text for block in result.content if hasattr(block, "text"))


def test_thread_lifecycle_roundtrip(server):
    r = call(server, "thread_create", {"slug": "rig-upgrade", "title": "Rig upgrade"})
    assert "rig-upgrade" in text_of(r)

    call(server, "thread_update_state", {"slug": "rig-upgrade", "state_md": "GPU2 ordered"})
    r = call(server, "thread_read", {"slug": "rig-upgrade"})
    assert "GPU2 ordered" in text_of(r)


def test_episode_append_and_search_with_provenance(server):
    call(server, "thread_create", {"slug": "covenant", "title": "Covenant"})
    call(server, "episode_append", {"slug": "covenant", "body": "Ran the 110k matrix"})
    hits = call(server, "episode_search", {"needle": "110k"})
    assert "110k matrix" in text_of(hits)
    # provenance is intrinsic — the writing session's agent name is attached
    assert "test-mcp-agent" in text_of(hits)


def test_ledger_verify_tool_reports_chain_state(server):
    call(server, "thread_create", {"slug": "x", "title": "X"})
    r = call(server, "ledger_verify")
    assert "intact" in text_of(r).lower() or "ok" in text_of(r).lower()


def test_unknown_thread_read_is_an_error_not_a_crash(server):
    r = call(server, "thread_read", {"slug": "nonexistent"})
    out = text_of(r).lower()
    assert "unknown" in out or "not found" in out or "no thread" in out
