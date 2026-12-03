"""Prompt-6: minimal temporal counterfactual protocol (framework-independent).

Core semantics for ENSURE_STATE_BEFORE_BEHAVIOR / BEFORE_BEHAVIOR.
Runtime-specific scheduling lives behind TemporalCounterfactualAdapter.
"""

from __future__ import annotations

from typing import Any, Optional, Protocol

# Temporal event anchor (Prompt-6: one anchor only).
ANCHOR_BEFORE_BEHAVIOR = "BEFORE_BEHAVIOR"

# Writability attestation results (adapter-provided).
WRITE_WRITABLE = "WRITABLE"
WRITE_ENVIRONMENTAL = "ENVIRONMENTAL_WRITABLE"
WRITE_READ_ONLY = "READ_ONLY"
WRITE_DERIVED = "DERIVED"
WRITE_UNKNOWN = "UNKNOWN"

WRITE_ADMISSIBLE = frozenset({WRITE_WRITABLE, WRITE_ENVIRONMENTAL})


class TemporalCounterfactualAdapter(Protocol):
    """Minimal adapter boundary for event-anchored temporal interventions."""

    def can_write_state(self, predicate_key: str) -> str:
        """Return WRITE_* attestation for a structured predicate key."""

    def can_apply(self, intervention: Any) -> bool:
        """Whether this adapter can schedule/execute the intervention."""


def attest_direct_world_predicate(predicate_key: str) -> str:
    """Conservative structural attestation without domain names.

    A predicate key that parses as ``name(args...)`` with ≥1 args is treated as
    a directly represented world fact *candidate*. Callers must still confirm
    via adapter that the runtime can mutate the underlying world (not a cache).

    Empty / unparseable keys → UNKNOWN.
    """
    text = str(predicate_key or "").strip()
    if not text or "(" not in text or not text.endswith(")"):
        return WRITE_UNKNOWN
    # No domain vocabulary — shape only.
    return WRITE_WRITABLE


def resolve_writability(
    *,
    state_variable_type: Optional[str],
    predicate_key: Optional[str],
    adapter: Optional[TemporalCounterfactualAdapter] = None,
    explicit_attestation: Optional[str] = None,
) -> str:
    """Combine type + optional adapter/explicit attestation."""
    typ = str(state_variable_type or "UNKNOWN").upper()
    if typ == "DERIVED":
        return WRITE_DERIVED
    if explicit_attestation:
        return str(explicit_attestation)
    if adapter is not None and predicate_key:
        return adapter.can_write_state(str(predicate_key))
    if typ == "ENVIRONMENTAL":
        return WRITE_ENVIRONMENTAL
    if typ == "CONTROLLABLE":
        return WRITE_WRITABLE
    if typ == "OBSERVABLE":
        # Observable without adapter world-write attestation is not enough.
        return WRITE_READ_ONLY
    return WRITE_UNKNOWN
