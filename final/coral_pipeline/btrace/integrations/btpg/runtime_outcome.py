"""
Phase 5B.1 — VirtualHome runtime mission outcome vs BTRACE-reported outcome (integration layer).
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Set


def compute_runtime_mission_metadata(
    goal_predicates: Set[str],
    condition_set: Set[str],
) -> Dict[str, Any]:
    """Ground-truth VH mission outcome from ``goal <= condition_set``."""
    goal = {str(g) for g in goal_predicates}
    cond = {str(c) for c in condition_set}
    goal_met = goal <= cond if goal else True
    return {
        "runtime_goal_predicates": sorted(goal),
        "runtime_final_condition_set": sorted(cond),
        "runtime_mission_goal_met": goal_met,
        "runtime_mission_outcome": "SUCCESS" if goal_met else "FAILURE",
        "runtime_success_source": "virtualhome_condition_set",
        "runtime_final_success_marker": bool(goal_met),
    }


def build_outcome_alignment_overlay(
    *,
    btrace_reported_outcome: Optional[str],
    runtime_mission_outcome: str,
    runtime_mission_goal_met: bool,
) -> Dict[str, Any]:
    """Compare BTRACE explainer outcome with VirtualHome condition_set outcome."""
    btrace_out = btrace_reported_outcome or "UNKNOWN"
    aligned = btrace_out == runtime_mission_outcome
    reason: Optional[str] = None
    if not aligned:
        if runtime_mission_goal_met and btrace_out == "FAILURE":
            reason = (
                "BTRACE outcome derived from stale final node_events; "
                "VirtualHome goal satisfied in condition_set."
            )
        elif not runtime_mission_goal_met and btrace_out == "SUCCESS":
            reason = (
                "BTRACE reported SUCCESS from final node_events but "
                "VirtualHome goal predicates are not satisfied in condition_set."
            )
        else:
            reason = (
                f"BTRACE reported {btrace_out} vs VirtualHome runtime "
                f"{runtime_mission_outcome} (goal_met={runtime_mission_goal_met})."
            )
    return {
        "btrace_reported_outcome": btrace_out,
        "runtime_mission_outcome": runtime_mission_outcome,
        "outcome_alignment": aligned,
        "outcome_mismatch_reason": reason,
    }


def enrich_runtime_matrix_row(
    row: Dict[str, Any],
    runtime_mission_metadata: Dict[str, Any],
    outcome_overlay: Dict[str, Any],
    report_overlay: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Add Phase 5B.1/5B.2 fields without removing original BTRACE matrix columns."""
    out = dict(row)
    out["mission_outcome"] = row.get("mission_outcome")
    out.update(
        {
            "runtime_mission_goal_met": runtime_mission_metadata.get(
                "runtime_mission_goal_met"
            ),
            "runtime_mission_outcome": runtime_mission_metadata.get(
                "runtime_mission_outcome"
            ),
        }
    )
    out.update(outcome_overlay)
    if report_overlay:
        out.update(
            {
                k: report_overlay[k]
                for k in (
                    "authoritative_outcome",
                    "btrace_reported_outcome",
                    "runtime_mission_outcome",
                    "outcome_alignment",
                    "report_overlay_applied",
                    "report_warning",
                )
                if k in report_overlay
            }
        )
    return out


def enrich_runtime_matrix_trace_cleaning(
    row: Dict[str, Any],
    trace_metrics: Dict[str, Any],
) -> Dict[str, Any]:
    """Phase 5C matrix fields (additive)."""
    out = dict(row)
    for k in (
        "runtime_trace_cleaning_applied",
        "stale_failure_count",
        "stale_running_count",
        "refreshed_condition_count",
        "runtime_capture_mode",
        "active_node_capture_success",
        "fallback_snapshot_ticks",
        "active_nodes_per_tick_avg",
        "action_completion_ticks",
    ):
        if k in trace_metrics:
            out[k] = trace_metrics[k]
    return out
