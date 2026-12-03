"""
Phase 4C-lite — aggregate statistics over multiple fault experiment rows + comparisons.

None-safe; does not assume every run produced a row or comparison artifact.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Sequence


def _is_true(x: Any) -> bool:
    return x is True


def _is_false(x: Any) -> bool:
    return x is False


def _num_delta(
    baseline_row: Optional[Mapping[str, Any]],
    fault_row: Optional[Mapping[str, Any]],
    key: str,
) -> Optional[float]:
    if baseline_row is None or fault_row is None:
        return None
    a = baseline_row.get(key)
    b = fault_row.get(key)
    if a is None or b is None:
        return None
    try:
        return float(b) - float(a)
    except (TypeError, ValueError):
        return None


def _int_delta(
    baseline_row: Optional[Mapping[str, Any]],
    fault_row: Optional[Mapping[str, Any]],
    key: str,
) -> Optional[int]:
    if baseline_row is None or fault_row is None:
        return None
    a = baseline_row.get(key)
    b = fault_row.get(key)
    if a is None or b is None:
        return None
    try:
        return int(b) - int(a)
    except (TypeError, ValueError):
        return None


def build_fault_suite_summary(
    rows: Sequence[Optional[Mapping[str, Any]]],
    comparisons: Sequence[Optional[Mapping[str, Any]]],
    *,
    baseline_row: Optional[Mapping[str, Any]] = None,
    run_ok: Optional[Sequence[Optional[bool]]] = None,
) -> Dict[str, Any]:
    """
    Compute suite-level counts and averages from aligned per-config sequences.

    ``rows[i]`` / ``comparisons[i]`` correspond to fault config *i* (not the baseline).

    - *Applied* / *no-op* use Phase 4B.1 ``fault_applied`` when a row exists.
    - *Detectable* uses ``detectable_causal_signal`` from the observability comparison.
    - *Root-cause match* uses ``root_cause_match`` on the fault row when present.

    If ``run_ok`` is provided (aligned with ``rows``), *successful_runs* / *failed_runs*
    use it; otherwise a missing row implies a failed or incomplete run.
    """
    n = len(rows)
    if len(comparisons) != n:
        raise ValueError("rows and comparisons must have the same length")
    if run_ok is not None and len(run_ok) != n:
        raise ValueError("run_ok must have the same length as rows")

    successful_runs = 0
    failed_runs = 0
    applied_faults = 0
    no_op_faults = 0
    detectable_faults = 0
    undetectable_faults = 0
    comparisons_available = 0
    root_cause_matches = 0
    root_cause_mismatches = 0
    merit_deltas: List[float] = []
    tick_deltas: List[int] = []

    for i in range(n):
        row = rows[i]
        comp = comparisons[i]
        ok: Optional[bool] = run_ok[i] if run_ok is not None else None
        if ok is None:
            ok = row is not None

        if ok:
            successful_runs += 1
        else:
            failed_runs += 1

        if row is None:
            continue

        fa = row.get("fault_applied")
        if fa is True:
            applied_faults += 1
        elif fa is False:
            no_op_faults += 1

        rc = row.get("root_cause_match")
        if _is_true(rc):
            root_cause_matches += 1
        elif _is_false(rc):
            root_cause_mismatches += 1

        if comp is not None:
            comparisons_available += 1
            if _is_true(comp.get("detectable_causal_signal")):
                detectable_faults += 1
            elif _is_false(comp.get("detectable_causal_signal")):
                undetectable_faults += 1

        md = _num_delta(baseline_row, row, "merit_score")
        if md is not None:
            merit_deltas.append(md)
        td = _int_delta(baseline_row, row, "tick_count")
        if td is not None:
            tick_deltas.append(td)

    total_configs = n
    denom_apply = applied_faults + no_op_faults
    denom_detect = detectable_faults + undetectable_faults
    denom_rc = root_cause_matches + root_cause_mismatches

    def _avg(vals: List[float]) -> Optional[float]:
        return sum(vals) / len(vals) if vals else None

    average_merit_delta = _avg(merit_deltas)
    average_tick_delta = _avg([float(x) for x in tick_deltas]) if tick_deltas else None

    out: Dict[str, Any] = {
        "total_configs": total_configs,
        "successful_runs": successful_runs,
        "failed_runs": failed_runs,
        "applied_faults": applied_faults,
        "no_op_faults": no_op_faults,
        "detectable_faults": detectable_faults,
        "undetectable_faults": undetectable_faults,
        "comparisons_available": comparisons_available,
        "root_cause_matches": root_cause_matches,
        "root_cause_mismatches": root_cause_mismatches,
        "average_merit_delta": average_merit_delta,
        "average_tick_delta": average_tick_delta,
        "fault_application_rate": (applied_faults / denom_apply) if denom_apply else None,
        "detectability_rate": (detectable_faults / denom_detect) if denom_detect else None,
        "root_cause_match_rate": (root_cause_matches / denom_rc) if denom_rc else None,
    }
    return out


def merge_fault_row_with_comparison(
    fault_row: Mapping[str, Any],
    comparison: Optional[Mapping[str, Any]],
) -> Dict[str, Any]:
    """Flat row for CSV: fault matrix fields plus a few comparison fields."""
    out: Dict[str, Any] = dict(fault_row)
    out["suite_entry_type"] = "fault"
    if comparison is None:
        out["suite_detectable_causal_signal"] = None
        out["suite_comparison_present"] = False
        return out
    out["suite_comparison_present"] = True
    out["suite_detectable_causal_signal"] = comparison.get("detectable_causal_signal")
    delta = comparison.get("delta") if isinstance(comparison.get("delta"), dict) else {}
    out["suite_delta_tick_count"] = delta.get("tick_count")
    out["suite_delta_causal_edge_count"] = delta.get("causal_edge_count")
    out["suite_delta_changepoint_count"] = delta.get("changepoint_count")
    if comparison.get("fault_effectiveness_warning"):
        out["suite_fault_effectiveness_warning"] = comparison["fault_effectiveness_warning"]
    return out


def annotate_baseline_row_for_suite(
    baseline_row: Mapping[str, Any],
) -> Dict[str, Any]:
    out = dict(baseline_row)
    out["suite_entry_type"] = "baseline"
    out["suite_detectable_causal_signal"] = None
    out["suite_comparison_present"] = False
    return out
