"""
Phase 5D — Goal-scoped final-tick filtering for VirtualHome runtime BTRACE integration.

Suppresses complementary absence-predicate FAILURE events on the last runtime tick when
the opposite predicate is satisfied in ``condition_set`` and not part of the mission goal.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Set, Tuple

from btrace.shared.data_types import NodeEvent, TickRecord

# VirtualHome predicate opposites (integration-layer only).
_OPPOSITE_PREFIX_PAIRS: Tuple[Tuple[str, str], ...] = (
    ("IsSwitchedOn", "IsSwitchedOff"),
    ("IsOpen", "IsClose"),
    ("IsPlugged", "IsUnplugged"),
)

_CONDITION_RE = re.compile(r"^(Is[A-Za-z]+)\((.+)\)$")
_UNDERSCORE_CONDITION_RE = re.compile(r"^(Is[A-Za-z]+)_(.+)$")


def _parse_condition_name(name: str) -> Optional[Tuple[str, str]]:
    """Return ``(predicate_prefix, args_key)`` for VH-style condition names."""
    s = str(name).strip()
    m = _CONDITION_RE.match(s)
    if m:
        return m.group(1), m.group(2)
    m2 = _UNDERSCORE_CONDITION_RE.match(s)
    if m2:
        return m2.group(1), m2.group(2)
    return None


def _format_condition(prefix: str, args_key: str) -> str:
    return f"{prefix}({args_key})"


def _opposite_prefix(prefix: str) -> Optional[str]:
    for a, b in _OPPOSITE_PREFIX_PAIRS:
        if prefix == a:
            return b
        if prefix == b:
            return a
    return None


def _normalize_goal_set(goal_predicates: Set[str]) -> Set[str]:
    return {str(g) for g in goal_predicates}


def _normalize_condition_set(condition_set: Set[str]) -> Set[str]:
    return {str(c) for c in condition_set}


def _predicate_names_equivalent(a: str, b: str) -> bool:
    if a == b:
        return True
    pa, pb = _parse_condition_name(a), _parse_condition_name(b)
    if pa and pb:
        return pa == pb
    return False


def _node_in_goal(node_name: str, goal_predicates: Set[str]) -> bool:
    for g in goal_predicates:
        if _predicate_names_equivalent(node_name, g):
            return True
    return False


def find_satisfied_opposite_predicate(
    node_name: str,
    condition_set: Set[str],
) -> Optional[str]:
    """Return the satisfied opposite predicate in ``condition_set``, if any."""
    parsed = _parse_condition_name(node_name)
    if not parsed:
        return None
    prefix, args_key = parsed
    opp_prefix = _opposite_prefix(prefix)
    if opp_prefix is None:
        return None
    canonical_opp = _format_condition(opp_prefix, args_key)
    cond = _normalize_condition_set(condition_set)
    if canonical_opp in cond:
        return canonical_opp
    for c in cond:
        cp = _parse_condition_name(c)
        if cp and cp[0] == opp_prefix and cp[1] == args_key:
            return c
    return None


def is_complementary_failure_to_suppress(
    node_name: str,
    node_type: str,
    status: str,
    goal_predicates: Set[str],
    condition_set: Set[str],
) -> bool:
    """
    True when a FAILURE condition is logically complementary to a satisfied state
    and is not part of the mission goal.
    """
    if status != "FAILURE" or node_type != "Condition":
        return False
    goals = _normalize_goal_set(goal_predicates)
    if _node_in_goal(node_name, goals):
        return False
    if find_satisfied_opposite_predicate(node_name, condition_set) is not None:
        return True
    return False


def is_goal_relevant_node(
    node_name: str,
    goal_predicates: Set[str],
    active_actions: Optional[Set[str]] = None,
) -> bool:
    """Nodes that must never be removed by goal-scoped complementary filtering."""
    goals = _normalize_goal_set(goal_predicates)
    if _node_in_goal(node_name, goals):
        return True
    if active_actions:
        for act in active_actions:
            if node_name == act or node_name.startswith(f"{act}("):
                return True
    return False


def mission_outcome_from_last_tick(tick_records: List[TickRecord]) -> str:
    """Canonical φ on a (possibly filtered) tick list."""
    from btrace.shared.mission_outcome import evaluate_mission_outcome

    return evaluate_mission_outcome(tick_records, {})


def filter_last_tick_goal_scoped(
    tick_record: TickRecord,
    goal_predicates: Set[str],
    current_condition_set: Set[str],
    active_actions: Optional[Set[str]] = None,
) -> Tuple[TickRecord, Dict[str, Any]]:
    """
    Return a copy of ``tick_record`` with non-goal complementary FAILURE conditions removed.

    Does not mutate the input record. Actions, goal predicates, and composites are preserved.
    """
    goals = _normalize_goal_set(goal_predicates)
    cond = _normalize_condition_set(current_condition_set)
    active = {str(a) for a in (active_actions or set())}

    suppressed: List[Dict[str, str]] = []
    preserved_goal_failures: List[str] = []
    kept_events: List[NodeEvent] = []

    for ev in tick_record.node_events:
        if (
            ev.node_type == "Condition"
            and ev.status == "FAILURE"
            and _node_in_goal(ev.node_name, goals)
        ):
            preserved_goal_failures.append(ev.node_name)

        if is_complementary_failure_to_suppress(
            ev.node_name, ev.node_type, ev.status, goals, cond
        ):
            if not is_goal_relevant_node(ev.node_name, goals, active):
                suppressed.append(
                    {
                        "node_name": ev.node_name,
                        "node_type": ev.node_type,
                        "status": ev.status,
                        "reason": "complementary_absence_predicate",
                        "satisfied_opposite": find_satisfied_opposite_predicate(
                            ev.node_name, cond
                        ),
                    }
                )
                continue
        kept_events.append(ev)

    filtered = TickRecord(
        tick=tick_record.tick,
        node_events=kept_events,
        control_flow=list(tick_record.control_flow),
        blackboard_state=dict(tick_record.blackboard_state),
        blackboard_updates=list(tick_record.blackboard_updates),
        blackboard_reads=list(tick_record.blackboard_reads),
    )

    detail: Dict[str, Any] = {
        "suppressed_complementary_conditions": suppressed,
        "preserved_goal_failures": preserved_goal_failures,
        "filtered_final_failures_count": len(suppressed),
        "suppressed_complementary_conditions_count": len(suppressed),
        "final_tick_goal_aligned": mission_outcome_from_last_tick([filtered]) == "SUCCESS",
    }
    return filtered, detail


def apply_goal_scoped_filter_to_tick_records(
    tick_records: List[TickRecord],
    goal_predicates: Set[str],
    current_condition_set: Set[str],
    active_actions: Optional[Set[str]] = None,
    *,
    runtime_mission_outcome: Optional[str] = None,
) -> Tuple[List[TickRecord], Dict[str, Any]]:
    """Replace only the final tick; earlier ticks are unchanged."""
    if not tick_records:
        return [], build_goal_scoped_filter_metadata(
            [], [], {}, runtime_mission_outcome=runtime_mission_outcome
        )

    raw = list(tick_records)
    last = raw[-1]
    filtered_last, detail = filter_last_tick_goal_scoped(
        last, goal_predicates, current_condition_set, active_actions
    )
    filtered = raw[:-1] + [filtered_last]
    meta = build_goal_scoped_filter_metadata(
        raw, filtered, detail, runtime_mission_outcome=runtime_mission_outcome
    )
    return filtered, meta


def active_actions_from_step_metadata(
    step_metadata: Optional[List[Dict[str, Any]]],
) -> Set[str]:
    """Derive action names from the last runtime step metadata entry."""
    if not step_metadata:
        return set()
    last = step_metadata[-1]
    out: Set[str] = set()
    action = last.get("runtime_last_action")
    if action:
        out.add(str(action))
    for name in last.get("visitor_active_nodes") or []:
        s = str(name)
        if not s.startswith("Is"):
            out.add(s)
    return out


def build_goal_scoped_filter_metadata(
    raw_tick_records: List[TickRecord],
    filtered_tick_records: List[TickRecord],
    filter_detail: Dict[str, Any],
    *,
    runtime_mission_outcome: Optional[str] = None,
) -> Dict[str, Any]:
    """Aggregate Phase 5D metadata for matrix, exports, and reports."""
    before = mission_outcome_from_last_tick(raw_tick_records)
    after = mission_outcome_from_last_tick(filtered_tick_records)
    runtime_out = runtime_mission_outcome or "UNKNOWN"

    return {
        "goal_scoped_filter_applied": True,
        "filtered_final_failures_count": filter_detail.get(
            "filtered_final_failures_count", 0
        ),
        "suppressed_complementary_conditions_count": filter_detail.get(
            "suppressed_complementary_conditions_count", 0
        ),
        "suppressed_complementary_conditions": filter_detail.get(
            "suppressed_complementary_conditions", []
        ),
        "preserved_goal_failures": filter_detail.get("preserved_goal_failures", []),
        "final_tick_goal_aligned": filter_detail.get("final_tick_goal_aligned", False),
        "btrace_mission_outcome_before_filter": before,
        "btrace_mission_outcome_after_filter": after,
        "outcome_alignment_before_filter": before == runtime_out,
        "outcome_alignment_after_filter": after == runtime_out,
        "outcome_changed_after_filter": before != after,
    }


def enrich_runtime_matrix_goal_scoped(
    row: Dict[str, Any],
    filter_metadata: Dict[str, Any],
) -> Dict[str, Any]:
    """Add Phase 5D matrix fields (additive)."""
    out = dict(row)
    for k in (
        "goal_scoped_filter_applied",
        "filtered_final_failures_count",
        "suppressed_complementary_conditions_count",
        "outcome_alignment_before_filter",
        "outcome_alignment_after_filter",
        "btrace_mission_outcome_before_filter",
        "btrace_mission_outcome_after_filter",
        "final_tick_goal_aligned",
    ):
        if k in filter_metadata:
            out[k] = filter_metadata[k]
    return out
