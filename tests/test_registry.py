"""Contract tests for the registry — declared effects, never model-claimed.

Traces to DESIGN.md invariant 4: effect classes are declared by the
tool author, never the model. A tool that deletes files is destructive
because its author said so at registration time; nothing the model
says in a proposal can reclassify it.
"""

import pytest

from hori.registry import Registry


def test_register_and_get_roundtrip():
    reg = Registry()
    reg.register(
        name="read_file",
        description="Read a file within the workspace",
        effects={"read"},
        schema={"required": ["path"], "properties": {"path": "str"}},
        func=lambda path: "contents",
    )
    tool = reg.get("read_file")
    assert tool is not None
    assert tool.effects == frozenset({"read"})
    assert reg.get("nonexistent") is None


def test_proposal_validation_accepts_well_formed():
    reg = Registry()
    reg.register(
        name="read_file",
        description="Read a file",
        effects={"read"},
        schema={"required": ["path"], "properties": {"path": "str"}},
        func=lambda path: "contents",
    )
    errors = reg.validate("read_file", {"path": "notes.md"})
    assert errors == []


def test_proposal_validation_rejects_missing_and_wrong_type():
    reg = Registry()
    reg.register(
        name="read_file",
        description="Read a file",
        effects={"read"},
        schema={"required": ["path"], "properties": {"path": "str"}},
        func=lambda path: "contents",
    )
    assert reg.validate("read_file", {}) != []
    assert reg.validate("read_file", {"path": 42}) != []


def test_proposal_validation_rejects_unknown_tool():
    reg = Registry()
    assert reg.validate("rm_rf_everything", {}) != []


def test_effects_are_fixed_at_registration():
    """There is no API for a proposal to assert or alter a tool's effects."""
    reg = Registry()
    reg.register(
        name="delete_file",
        description="Delete a file",
        effects={"destructive"},
        schema={"required": ["path"], "properties": {"path": "str"}},
        func=lambda path: None,
    )
    tool = reg.get("delete_file")
    with pytest.raises(AttributeError):
        tool.effects.remove("destructive")  # frozenset: effects are immutable
