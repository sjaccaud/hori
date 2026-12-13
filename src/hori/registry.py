"""Tool registry — effect classes declared by the author, never the model.

Why this exists: the enforcement question "what can this tool do?" must
have an answer the model cannot influence. Effects are fixed at
registration time as an immutable frozenset. A proposal is data; the
registry is doctrine.

Traces to DESIGN.md invariant 4 and "Enforcement model". Simplicity
review: schema validation is deliberately shallow (presence + primitive
type) — deep validation belongs to the tool itself; the registry's job
is classification, not correctness.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional

# Effect classes (DESIGN.md): what a tool can do to the world.
READ = "read"
WRITE = "write"
DESTRUCTIVE = "destructive"
EGRESS = "egress"
EXECUTE = "execute"

ALL_EFFECTS = frozenset({READ, WRITE, DESTRUCTIVE, EGRESS, EXECUTE})

_TYPE_MAP = {
    "str": str,
    "path": str,
    "int": int,
    "float": (int, float),
    "bool": bool,
    "dict": dict,
    "list": list,
}


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    effects: frozenset[str]
    schema: dict[str, Any]
    func: Callable[..., Any]


class Registry:
    def __init__(self):
        self._tools: dict[str, Tool] = {}

    def register(
        self,
        *,
        name: str,
        description: str,
        effects: set[str],
        schema: dict[str, Any],
        func: Callable[..., Any],
    ) -> Tool:
        unknown = frozenset(effects) - ALL_EFFECTS
        if unknown:
            raise ValueError(f"unknown effect classes: {sorted(unknown)}")
        tool = Tool(
            name=name,
            description=description,
            effects=frozenset(effects),
            schema=schema,
            func=func,
        )
        self._tools[name] = tool
        return tool

    def get(self, name: str) -> Optional[Tool]:
        return self._tools.get(name)

    def tools(self) -> list[Tool]:
        return list(self._tools.values())

    def validate(self, name: str, args: dict[str, Any]) -> list[str]:
        """Shallow proposal validation: tool exists, required args present,
        primitive types match. Errors are strings, empty means well-formed."""
        tool = self._tools.get(name)
        if tool is None:
            return [f"unknown tool: {name}"]
        errors = []
        schema = tool.schema
        for key in schema.get("required", []):
            if key not in args:
                errors.append(f"missing required argument: {key}")
        for key, type_name in schema.get("properties", {}).items():
            if key in args:
                expected = _TYPE_MAP.get(type_name)
                if expected is not None and not isinstance(args[key], expected):
                    errors.append(f"argument {key}: expected {type_name}")
                # bool is a subclass of int — reject bools where int is meant
                if type_name == "int" and isinstance(args[key], bool):
                    errors.append(f"argument {key}: expected int")
        return errors
