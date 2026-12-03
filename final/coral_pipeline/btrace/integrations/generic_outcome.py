"""
Phase 5G — Goal-free runtime outcome inference from BT execution evidence.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple

from btrace.integrations.generic_bt_semantics import (
    _final_tick_record,
    _goal_key_set,
    _keys_from_blackboard,
    _truthy,
    classify_event_relevance,
    infer_goal_candidates,
)

_OUTCOMES = frozenset({"SUCCESS", "FAILURE", "PARTIAL", "UNKNOWN"})


def _shallow_mission_nodes(
    structure_map: Dict[str, Any],
) -> Tuple[Set[str], Set[str]]:
    """Root-adjacent conditions and composite nodes from structure_map."""
    conditions: Set[str] = set()
    composites: Set[str] = set()
    if not structure_map:
        return conditions, composites
    nodes = list(structure_map.items())
    if not nodes:
        return conditions, composites
    min_depth = min(getattr(fn, "depth", 99) for _, fn in nodes)
    for name, fn in nodes:
        depth = getattr(fn, "depth", 99)
        ntype = getattr(fn, "node_type", "")
        if depth <= min_depth + 2:
            if ntype == "Condition":
                conditions.add(str(name))
            elif ntype in ("Sequence", "Selector", "Parallel", "Decorator"):
                composites.add(str(name))
    return conditions, composites


def _final_tick_failures(
    tick_records: List[Any],
    goal_candidates: List[Dict[str, Any]],
    structure_map: Dict[str, Any],
) -> List[Dict[str, Any]]:
    last = _final_tick_record(tick_records)
    if not last:
        return []
    shallow_conds, _ = _shallow_mission_nodes(structure_map)
    failures: List[Dict[str, Any]] = []
    for ev in getattr(last, "node_events", []) or []:
        if getattr(ev, "status", "") != "FAILURE":
            continue
        name = str(getattr(ev, "node_name", ""))
        ntype = str(getattr(ev, "node_type", ""))
        rel = classify_event_relevance(
            {
                "node_name": name,
                "node_type": ntype,
                "status": "FAILURE",
                "tick": getattr(last, "tick", None),
            },
            goal_candidates,
            tick_records,
            structure_map,
        )
        mission_relevant = (
            rel in ("failed_condition", "goal_candidate")
            or name in shallow_conds
            or (ntype == "Action" and rel != "non_goal_condition")
        )
        if mission_relevant or rel == "failed_condition":
            failures.append(
                {
                    "node": name,
                    "node_type": ntype,
                    "tick": getattr(last, "tick", None),
                    "relevance": rel,
                    "mission_relevant": mission_relevant,
                }
            )
    return failures


def _blackboard_progression(
    tick_records: List[Any],
) -> Tuple[bool, str]:
    """True if any blackboard key transitioned false/missing → true during run."""
    became_true = 0
    reverted = 0
    for rec in tick_records:
        for delta in getattr(rec, "blackboard_updates", []) or []:
            old_v = getattr(delta, "old_value", None)
            new_v = getattr(delta, "new_value", None)
            if _truthy(new_v) and not _truthy(old_v):
                became_true += 1
            if _truthy(old_v) and not _truthy(new_v):
                reverted += 1
    if became_true > 0 and reverted == 0:
        return True, f"{became_true} blackboard key(s) became true with no reverts."
    if became_true > 0:
        return True, f"{became_true} key(s) became true; {reverted} reverted later."
    last = _final_tick_record(tick_records)
    if last and _keys_from_blackboard(getattr(last, "blackboard_state", None) or {}):
        return True, "Final blackboard has true keys without observed transitions."
    return False, "No positive blackboard progression detected."


def infer_runtime_outcome_without_goal(
    tick_records: List[Any],
    structure_map: Dict[str, Any],
    metadata: Optional[Dict[str, Any]] = None,
    *,
    goal_candidates: Optional[List[Dict[str, Any]]] = None,
    achievement_timeline: Optional[List[Dict[str, Any]]] = None,
    btrace_mission_outcome: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Infer terminal mission outcome without an explicit goal string.

    Returns inferred_outcome, confidence, evidence list, and warnings.
    """
    metadata = metadata or {}
    warnings: List[str] = []
    evidence: List[str] = []

    if not tick_records:
        return {
            "inferred_outcome": "UNKNOWN",
            "confidence": 0.0,
            "evidence": ["No tick records available."],
            "warnings": ["empty_tick_records"],
            "btrace_mission_outcome": btrace_mission_outcome,
        }

    if goal_candidates is None:
        goal_candidates = infer_goal_candidates(tick_records, structure_map, metadata)
    goals = _goal_key_set(goal_candidates)
    high_conf_goals = [g for g in goal_candidates if g.get("confidence", 0) >= 0.65]

    if achievement_timeline is None:
        from btrace.integrations.generic_bt_semantics import build_achievement_timeline

        achievement_timeline = build_achievement_timeline(
            tick_records, structure_map, goal_candidates
        )

    explicit_fail = metadata.get("runtime_mission_outcome")
    if explicit_fail == "FAILURE" or metadata.get("runtime_explicit_failure"):
        return {
            "inferred_outcome": "FAILURE",
            "confidence": 0.92,
            "evidence": ["Runtime metadata reports explicit failure."],
            "warnings": warnings,
            "btrace_mission_outcome": btrace_mission_outcome,
        }

    final_failures = _final_tick_failures(
        tick_records, goal_candidates, structure_map
    )
    mission_failures = [f for f in final_failures if f.get("mission_relevant")]
    if mission_failures:
        evidence.append(
            f"Final tick has {len(mission_failures)} mission-relevant FAILURE event(s)."
        )

    bb_progress, bb_ev = _blackboard_progression(tick_records)
    if bb_progress:
        evidence.append(bb_ev)
    else:
        warnings.append("limited_blackboard_progression")

    achievement_count = len(achievement_timeline or [])
    action_successes = [
        e
        for e in (achievement_timeline or [])
        if e.get("evidence_type") == "action_success"
    ]
    condition_successes = [
        e
        for e in (achievement_timeline or [])
        if e.get("evidence_type") in ("condition_success", "final_goal_confirmation")
    ]

    if achievement_count:
        evidence.append(
            f"Achievement timeline has {achievement_count} entries "
            f"({len(action_successes)} actions, {len(condition_successes)} conditions)."
        )

    if high_conf_goals:
        evidence.append(
            f"Inferred {len(high_conf_goals)} high-confidence goal candidate(s) from records."
        )

    last = _final_tick_record(tick_records)
    final_bb_true = (
        _keys_from_blackboard(getattr(last, "blackboard_state", None) or {})
        if last
        else set()
    )
    goals_met_on_final = bool(goals) and goals.issubset(
        final_bb_true
        | {
            str(getattr(ev, "node_name", ""))
            for ev in getattr(last, "node_events", []) or []
            if getattr(ev, "status", "") == "SUCCESS"
            and getattr(ev, "node_type", "") == "Condition"
        }
    )

    if mission_failures and achievement_count > 0:
        return {
            "inferred_outcome": "PARTIAL",
            "confidence": 0.72,
            "evidence": evidence
            + [
                "Achievements observed but terminal mission-relevant failures remain."
            ],
            "warnings": warnings + ["unresolved_terminal_failures"],
            "btrace_mission_outcome": btrace_mission_outcome,
            "final_failures": mission_failures,
            "achievement_count": achievement_count,
        }

    if mission_failures and achievement_count == 0:
        conf = 0.8 if len(mission_failures) >= 1 else 0.55
        return {
            "inferred_outcome": "FAILURE",
            "confidence": conf,
            "evidence": evidence,
            "warnings": warnings,
            "btrace_mission_outcome": btrace_mission_outcome,
            "final_failures": mission_failures,
        }

    has_terminal_success = bool(
        high_conf_goals or goals_met_on_final or condition_successes
    )
    has_positive_evidence = (
        has_terminal_success
        and bb_progress
        and achievement_count > 0
    )

    if has_positive_evidence and not mission_failures:
        conf = 0.75
        if goals_met_on_final or (high_conf_goals and not mission_failures):
            conf = 0.85
        if len(high_conf_goals) >= 2 and achievement_count >= 3:
            conf = min(0.92, conf + 0.05)
        return {
            "inferred_outcome": "SUCCESS",
            "confidence": round(conf, 3),
            "evidence": evidence
            + ["No mission-relevant terminal failures; achievement evidence present."],
            "warnings": warnings,
            "btrace_mission_outcome": btrace_mission_outcome,
            "achievement_count": achievement_count,
        }

    if achievement_count > 0 and not mission_failures and not has_positive_evidence:
        warnings.append("achievements_without_strong_terminal_confirmation")
        return {
            "inferred_outcome": "PARTIAL",
            "confidence": 0.55,
            "evidence": evidence
            + ["Some successes recorded but terminal goal confidence is low."],
            "warnings": warnings,
            "btrace_mission_outcome": btrace_mission_outcome,
        }

    if btrace_mission_outcome in ("SUCCESS", "FAILURE") and not mission_failures:
        if btrace_mission_outcome == "SUCCESS" and achievement_count == 0:
            warnings.append("btrace_success_without_achievements")
        return {
            "inferred_outcome": btrace_mission_outcome,
            "confidence": 0.5,
            "evidence": evidence
            + [f"BTRACE reported {btrace_mission_outcome}; insufficient independent evidence."],
            "warnings": warnings,
            "btrace_mission_outcome": btrace_mission_outcome,
        }

    return {
        "inferred_outcome": "UNKNOWN",
        "confidence": 0.35,
        "evidence": evidence or ["Insufficient evidence to infer terminal outcome."],
        "warnings": warnings + ["insufficient_evidence"],
        "btrace_mission_outcome": btrace_mission_outcome,
    }
