"""Generic symbolic state: variables, predicates, and effects.

Domain-neutral. Keys are opaque identifiers; adapters choose spelling.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Mapping, Optional

VARIABLE_CONTROLLABLE = "CONTROLLABLE"
VARIABLE_OBSERVABLE = "OBSERVABLE"
VARIABLE_ENVIRONMENTAL = "ENVIRONMENTAL"
VARIABLE_DERIVED = "DERIVED"
VARIABLE_UNKNOWN = "UNKNOWN"

VARIABLE_TYPES = frozenset(
    {
        VARIABLE_CONTROLLABLE,
        VARIABLE_OBSERVABLE,
        VARIABLE_ENVIRONMENTAL,
        VARIABLE_DERIVED,
        VARIABLE_UNKNOWN,
    }
)

ROLE_OUTCOME = "OUTCOME"
ROLE_MECHANISM = "MECHANISM"
ROLE_STATE_REQUIREMENT = "STATE_REQUIREMENT"
ROLE_ENVIRONMENT = "ENVIRONMENT"
ROLE_UNKNOWN_SEMANTIC = "UNKNOWN"

SEMANTIC_ROLES = frozenset(
    {
        ROLE_OUTCOME,
        ROLE_MECHANISM,
        ROLE_STATE_REQUIREMENT,
        ROLE_ENVIRONMENT,
        ROLE_UNKNOWN_SEMANTIC,
    }
)

EFFECT_ADD = "ADD"
EFFECT_DELETE = "DELETE"
EFFECT_POLARITIES = frozenset({EFFECT_ADD, EFFECT_DELETE})


@dataclass
class StateVariable:
    """One symbolic state cell. ``key`` carries no built-in domain meaning."""

    key: str
    value: Any = None
    variable_type: str = VARIABLE_UNKNOWN
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.key, str) or not self.key:
            raise ValueError("StateVariable.key must be a non-empty string")
        if self.variable_type not in VARIABLE_TYPES:
            raise ValueError(f"unsupported variable_type: {self.variable_type}")
        if self.metadata is None:
            self.metadata = {}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "key": self.key,
            "value": self.value,
            "variable_type": self.variable_type,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "StateVariable":
        return cls(
            key=str(payload["key"]),
            value=payload.get("value"),
            variable_type=str(payload.get("variable_type") or VARIABLE_UNKNOWN),
            metadata=dict(payload.get("metadata") or {}),
        )


@dataclass
class StatePredicate:
    """Domain-neutral constraint: ``key == value`` (optionally negated)."""

    key: str
    value: Any = True
    negated: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.key, str) or not self.key:
            raise ValueError("StatePredicate.key must be a non-empty string")
        if self.metadata is None:
            self.metadata = {}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "key": self.key,
            "value": self.value,
            "negated": bool(self.negated),
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "StatePredicate":
        return cls(
            key=str(payload["key"]),
            value=payload.get("value", True),
            negated=bool(payload.get("negated", False)),
            metadata=dict(payload.get("metadata") or {}),
        )


@dataclass
class StateEffect:
    """Expected state change after successful behavior completion."""

    key: str
    value: Any = True
    polarity: str = EFFECT_ADD
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.key, str) or not self.key:
            raise ValueError("StateEffect.key must be a non-empty string")
        if self.polarity not in EFFECT_POLARITIES:
            raise ValueError(f"malformed effect polarity: {self.polarity}")
        if self.metadata is None:
            self.metadata = {}

    @property
    def is_negative(self) -> bool:
        return self.polarity == EFFECT_DELETE

    def to_dict(self) -> Dict[str, Any]:
        return {
            "key": self.key,
            "value": self.value,
            "polarity": self.polarity,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "StateEffect":
        polarity = payload.get("polarity")
        if polarity is None and payload.get("negated"):
            polarity = EFFECT_DELETE
        return cls(
            key=str(payload["key"]),
            value=payload.get("value", True),
            polarity=str(polarity or EFFECT_ADD),
            metadata=dict(payload.get("metadata") or {}),
        )


def eq_true(key: str) -> StatePredicate:
    return StatePredicate(key=key, value=True, negated=False)


def eq_false(key: str) -> StatePredicate:
    return StatePredicate(key=key, value=False, negated=False)


def eq_value(key: str, value: Any) -> StatePredicate:
    return StatePredicate(key=key, value=value, negated=False)


def add_effect(key: str, value: Any = True) -> StateEffect:
    return StateEffect(key=key, value=value, polarity=EFFECT_ADD)


def delete_effect(key: str, value: Any = True) -> StateEffect:
    return StateEffect(key=key, value=value, polarity=EFFECT_DELETE)
