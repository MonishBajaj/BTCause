"""Behavior-effect causal-variable lifting for AC1 (Phase 9.5).

General behavior-effect semantics — no benchmark-specific logic.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set

from btrace.shared.data_types import TickRecord
from btrace.shared.executable_replay import OUTCOME_FAILURE
from btrace.shared.semantic_fault import SemanticFaultHypothesis

_TICK_SUFFIX = re.compile(r":(\d+)$")
_PREDICATE_PREFIX = re.compile(r"^(hold|is_|can_|has_|at_|on_|in_)")


def parse_effect_key_from_gap_id(gap_id: str) -> Optional[str]:
    """Extract state predicate key from canonical gap_id formats."""
    if not gap_id:
        return None
    m = _TICK_SUFFIX.search(gap_id)
    if not m:
        return None
    body = gap_id[: m.start()]
    parts = body.split(":")
    for i in range(len(parts) - 1, 0, -1):
        candidate = ":".join(parts[i:])
        if _PREDICATE_PREFIX.match(candidate) or "(" in candidate:
            return candidate
    return None


def resolve_grounded_effect_keys(hyp: SemanticFaultHypothesis) -> List[str]:
    """Resolve grounded effect predicate keys attached to a BEHAVIOR_EFFECT hypothesis."""
    ev = hyp.evidence or {}
    keys: List[str] = []
    seen: Set[str] = set()

    def _add(raw: Optional[str]) -> None:
        if not raw or raw in seen:
            return
        seen.add(raw)
        keys.append(raw)

    for key in ev.get("missing_effects") or []:
        _add(str(key))
    for key in ev.get("grounded_effect_keys") or []:
        _add(str(key))
    for key in ev.get("grounded_effect_candidates") or []:
        _add(str(key))
    for gid in (
        list(ev.get("gaps") or [])
        + list(ev.get("source_unmodeled_gaps") or [])
        + list(hyp.source_gap_ids or [])
    ):
        parsed = parse_effect_key_from_gap_id(str(gid))
        if parsed:
            _add(parsed)
    return keys


def behavior_participated(
    tick_records: Sequence[TickRecord],
    behavior: str,
    hyp: SemanticFaultHypothesis,
) -> Optional[bool]:
    """Return True/False if participation is explicit; None if ambiguous."""
    ev = hyp.evidence or {}
    if ev.get("executed") is True:
        return True
    if ev.get("executed") is False:
        return False
    if ev.get("executed_in_trace") is True:
        return True
    if ev.get("executed_in_trace") is False:
        return False
    status = ev.get("status")
    if status in {"SUCCESS", "FAILURE", OUTCOME_FAILURE}:
        return True
    for rec in reversed(list(tick_records)):
        for evnt in rec.node_events or []:
            if evnt.node_name == behavior and evnt.status in {"SUCCESS", "FAILURE"}:
                return True
    return None


def _holds(state: Mapping[str, Any], key: str, expected: Any) -> Optional[bool]:
    if key not in state:
        return None
    return state.get(key) == expected


def lift_effect_variables(
    hyp: SemanticFaultHypothesis,
    *,
    state: Mapping[str, Any],
    tick_records: Sequence[TickRecord],
    absent_state_means: str = "UNAVAILABLE",
) -> List[Dict[str, Any]]:
    """Build causal-variable dicts for BEHAVIOR_EFFECT_FAILURE propositions."""
    name = hyp.related_behavior or hyp.subject or ""
    if not name:
        return []
    participated = behavior_participated(tick_records, name, hyp)
    if participated is False:
        return []
    commit = (hyp.evidence or {}).get("commit_observed")
    out: List[Dict[str, Any]] = []
    for key in resolve_grounded_effect_keys(hyp):
        holds = _holds(state, key, True)
        if holds is True:
            continue
        supported = holds is False
        reason = None
        if holds is None:
            if absent_state_means == "FALSE":
                supported = True
                reason = None
            elif commit:
                supported = True
            else:
                supported = participated is True
                reason = None if supported else "effect_state_unobserved"
        if participated is None and not supported:
            continue
        out.append(
            {
                "variable_id": f"EffectRealized({name},{key})",
                "variable_type": "BEHAVIOR_EFFECT_REALIZATION",
                "subject": name,
                "actual_value": False,
                "counterfactual_value": True,
                "provenance": ["TRACE", "PHASE95_EFFECT_LIFT"],
                "causal_role": "PROXIMATE",
                "effect_key": key,
                "ac1_supported": supported,
                "ac1_reason": reason,
                "freeze_key": key,
                "freeze_actual": state.get(key, False),
            }
        )
    return out
