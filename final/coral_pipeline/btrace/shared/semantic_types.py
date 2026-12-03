"""Opaque symbolic types and structured behavior parameters.

Core never interprets type or role names.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional

TYPE_VALID = "TYPE_VALID"
TYPE_INCOMPATIBLE = "TYPE_INCOMPATIBLE"
TYPE_UNKNOWN = "TYPE_UNKNOWN"

ROLE_VALID = "ROLE_VALID"
ROLE_INCOMPATIBLE = "ROLE_INCOMPATIBLE"
ROLE_UNKNOWN = "ROLE_UNKNOWN"


@dataclass
class SymbolType:
    """A named sort. ``parent_type`` is an opaque name, not a domain taxonomy."""

    name: str
    parent_type: Optional[str] = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name:
            raise ValueError("SymbolType.name must be a non-empty string")

    def to_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "parent_type": self.parent_type}

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SymbolType":
        return cls(name=str(payload["name"]), parent_type=payload.get("parent_type"))


@dataclass
class BehaviorParameter:
    name: str
    type: Optional[str] = None
    role: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name:
            raise ValueError("BehaviorParameter.name must be a non-empty string")
        self.metadata = dict(self.metadata or {})

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "type": self.type,
            "role": self.role,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BehaviorParameter":
        return cls(
            name=str(payload["name"]),
            type=payload.get("type"),
            role=payload.get("role"),
            metadata=dict(payload.get("metadata") or {}),
        )


def type_lineage(type_name: Optional[str], types: Mapping[str, SymbolType]) -> List[str]:
    if not type_name:
        return []
    out: List[str] = []
    seen = set()
    current: Optional[str] = type_name
    while current and current not in seen:
        seen.add(current)
        out.append(current)
        spec = types.get(current)
        current = None if spec is None else spec.parent_type
    return out


def compatible_types(
    declared: Optional[str],
    observed: Optional[str],
    types: Optional[Mapping[str, SymbolType]] = None,
) -> str:
    """Unknown does not mean invalid. Incompatible only if both known and disjoint."""
    if not declared or not observed:
        return TYPE_UNKNOWN
    if declared == observed:
        return TYPE_VALID
    registry = dict(types or {})
    declared_line = type_lineage(declared, registry)
    observed_line = type_lineage(observed, registry)
    if observed in declared_line or declared in observed_line:
        return TYPE_VALID
    if declared in registry or observed in registry:
        return TYPE_INCOMPATIBLE
    return TYPE_INCOMPATIBLE


def compatible_roles(declared: Optional[str], observed: Optional[str]) -> str:
    if not declared or not observed:
        return ROLE_UNKNOWN
    if declared == observed:
        return ROLE_VALID
    return ROLE_INCOMPATIBLE
