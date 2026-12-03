"""
Compare two baseline-matrix rows (e.g. clean vs fault-injected run).
"""

from __future__ import annotations

from typing import Any, Dict, Optional


def _eq(a: Any, b: Any) -> bool:
    if a is None and b is None:
        return True
    try:
        return a == b
    except Exception:
        return False


def _root_cause_normalized(row: Dict[str, Any]) -> Optional[str]:
    rc = row.get("root_cause")
    if rc is None:
        return None
    if isinstance(rc, dict):
        n = rc.get("node_name")
        return str(n).strip() if n is not None else None
    return str(rc).strip() or None


def _tick_change_significant(baseline_ticks: Any, experiment_ticks: Any) -> bool:
    try:
        b = int(baseline_ticks)
        e = int(experiment_ticks)
    except Exception:
        return False
    if b <= 0:
        return e != b
    rel = abs(e - b) / float(b)
    return rel > 0.15 or abs(e - b) >= 3


def compare_runs(baseline_row: Dict[str, Any], experiment_row: Dict[str, Any]) -> Dict[str, Any]:
    """
    Summarize whether the experiment diverged from baseline on graph / temporal / explanation / outcome.

    Does not assume provenance or causal edges must increase.
    """
    b_causal = baseline_row.get("causal_edge_count")
    e_causal = experiment_row.get("causal_edge_count")
    graph_shift_detected = (not _eq(b_causal, e_causal)) or (
        _root_cause_normalized(baseline_row) != _root_cause_normalized(experiment_row)
    )

    b_cp = baseline_row.get("changepoint_count")
    e_cp = experiment_row.get("changepoint_count")
    temporal_signal_detected = (not _eq(b_cp, e_cp)) or _tick_change_significant(
        baseline_row.get("tick_count"), experiment_row.get("tick_count")
    )

    explanation_changed = not _eq(
        baseline_row.get("explanation_summary"),
        experiment_row.get("explanation_summary"),
    )

    signature_changed = (
        not _eq(baseline_row.get("mission_outcome"), experiment_row.get("mission_outcome"))
        or _root_cause_normalized(baseline_row) != _root_cause_normalized(experiment_row)
        or not _eq(baseline_row.get("merit_score"), experiment_row.get("merit_score"))
    )

    detectable_causal_signal = bool(
        graph_shift_detected
        or temporal_signal_detected
        or explanation_changed
        or signature_changed
    )

    return {
        "graph_shift_detected": graph_shift_detected,
        "temporal_signal_detected": temporal_signal_detected,
        "explanation_changed": explanation_changed,
        "signature_changed": signature_changed,
        "detectable_causal_signal": detectable_causal_signal,
        "baseline_scenario": baseline_row.get("scenario_name"),
        "experiment_scenario": experiment_row.get("scenario_name"),
        "delta": {
            "causal_edge_count": _delta_num(b_causal, e_causal),
            "provenance_edge_count": _delta_num(
                baseline_row.get("provenance_edge_count"),
                experiment_row.get("provenance_edge_count"),
            ),
            "tick_count": _delta_num(
                baseline_row.get("tick_count"), experiment_row.get("tick_count")
            ),
            "changepoint_count": _delta_num(b_cp, e_cp),
        },
    }


def _delta_num(a: Any, b: Any) -> Any:
    try:
        if a is None and b is None:
            return None
        return (int(b) if b is not None else 0) - (int(a) if a is not None else 0)
    except Exception:
        return None
