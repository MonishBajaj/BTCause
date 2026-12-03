"""Possible-cause eligibility filter — filter only, no ranking / no arbiter."""

from __future__ import annotations

from typing import Iterable, List, Optional, Set

from btrace.integrations.kios_repair.dto import (
    STATUS_CONTRADICTED,
    STATUS_INCONCLUSIVE,
    STATUS_POSSIBLE,
    STATUS_POSSIBLE_UNCONFIRMED,
    CausalCandidate,
)

# Bookkeeping / unsupported hypothesis types — never forwarded as repair targets
_BOOKKEEPING_TYPES = frozenset(
    {
        "UNMODELED_CAUSE",
    }
)

_ELIGIBLE_STATUSES = frozenset(
    {STATUS_POSSIBLE, STATUS_INCONCLUSIVE, STATUS_POSSIBLE_UNCONFIRMED}
)


def _has_grounding(c: CausalCandidate) -> bool:
    """Enough structured subject/node/state to describe what may be wrong."""
    if c.subject and str(c.subject).strip():
        return True
    if c.implicated_node and str(c.implicated_node).strip():
        return True
    if c.implicated_state and str(c.implicated_state).strip():
        return True
    if c.actual_proposition and str(c.actual_proposition).strip():
        return True
    if c.display and str(c.display).strip() and c.display != "UNKNOWN":
        return True
    return False


def _candidate_key(c: CausalCandidate) -> str:
    return (
        c.cause_id
        or c.hypothesis_id
        or f"{c.hypothesis_type}|{c.subject}|{c.actual_proposition}"
    )


def select_possible_root_causes(
    candidates: Iterable[CausalCandidate],
    *,
    excluded_ids: Optional[Set[str]] = None,
) -> List[CausalCandidate]:
    """Filter only. Preserves input order. Does not pick a single winner.

    Excludes:
      - CONTRADICTED
      - bookkeeping types (e.g. UNMODELED_CAUSE)
      - insufficient grounding
      - ids already in excluded_ids
      - statuses other than POSSIBLE / INCONCLUSIVE
    """
    excluded_ids = excluded_ids or set()
    out: List[CausalCandidate] = []
    seen: Set[str] = set()

    for c in candidates:
        key = _candidate_key(c)
        if key in seen:
            continue
        if key in excluded_ids:
            continue
        if c.causal_status == STATUS_CONTRADICTED:
            continue
        if c.causal_status not in _ELIGIBLE_STATUSES:
            continue
        if (c.hypothesis_type or "") in _BOOKKEEPING_TYPES:
            continue
        if not _has_grounding(c):
            continue
        # Never promote CONFIRMED-strength into "possible" list here
        if c.causal_status == STATUS_CONTRADICTED:
            continue
        seen.add(key)
        # Normalize label: INCONCLUSIVE stays; others POSSIBLE
        if c.causal_status not in _ELIGIBLE_STATUSES:
            c = CausalCandidate(**{**c.to_dict(), "causal_status": STATUS_POSSIBLE})  # type: ignore[arg-type]
        out.append(c)
    return out
