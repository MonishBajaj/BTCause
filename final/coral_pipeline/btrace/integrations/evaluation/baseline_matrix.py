"""
Build a single experiment / baseline row from BTRACE outputs (no pipeline mutation).
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional

from btrace.integrations.phase3_6_validation import phase36_metrics
from btrace.integrations.symbol_table import validate_tick_records_against_structure_map
from btrace.shared.data_types import FailureNode, TickRecord
from btrace.step1_tick_capture.structure_extractor import build_provenance_edges


def _safe_get(obj: Any, attr: str, default: Any = None) -> Any:
    if obj is None:
        return default
    return getattr(obj, attr, default)


def _unique_node_names(tick_records: Optional[List[TickRecord]]) -> int:
    if not tick_records:
        return 0
    names: set[str] = set()
    for rec in tick_records:
        events = getattr(rec, "node_events", None) or []
        for ev in events:
            n = getattr(ev, "node_name", None)
            if n is not None:
                names.add(str(n))
    return len(names)


def _causal_graph_edge_count(causal_graph: Any) -> int:
    g = _safe_get(causal_graph, "graph")
    if g is None:
        return 0
    try:
        return len(list(g.edges()))
    except Exception:
        return 0


def _normalize_root_name(root_cause: Any) -> Optional[str]:
    if root_cause is None:
        return None
    if isinstance(root_cause, dict):
        n = root_cause.get("node_name")
        return str(n).strip() if n is not None else None
    if isinstance(root_cause, str):
        return root_cause.strip() or None
    return str(root_cause).strip() or None


def _explanation_summary(explanation: Any) -> Optional[str]:
    if explanation is None:
        return None
    parts: List[str] = []
    mo = _safe_get(explanation, "mission_outcome")
    if mo is not None:
        parts.append(f"outcome={mo}")
    chain = _safe_get(explanation, "causal_chain") or []
    if isinstance(chain, list):
        parts.append(f"chain_len={len(chain)}")
    bb = _safe_get(explanation, "blackboard_narrative") or []
    if isinstance(bb, list) and bb:
        first = str(bb[0]).strip()
        if len(first) > 200:
            first = first[:200] + "…"
        parts.append(f"narrative0={first}")
    return "; ".join(parts) if parts else None


def build_baseline_row(
    scenario_name: str,
    fault_type: str,
    tick_records: Optional[List[TickRecord]],
    structure_map: Optional[Mapping[str, FailureNode]],
    btrace_result: Any,
    expected_root_cause: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Extract one flat dict row for experiment matrices / CSV export.

    ``btrace_result`` should be a :class:`btrace.runner.BTRACEResult` but is typed loosely
    so callers can pass duck-typed objects without crashing.
    """
    row: Dict[str, Any] = {
        "scenario_name": scenario_name,
        "fault_type": fault_type,
        "mission_outcome": None,
        "tick_count": None,
        "unique_node_count": None,
        "structure_map_node_count": None,
        "structure_map_coverage": None,
        "causal_edge_count": None,
        "provenance_edge_count": None,
        "changepoint_count": None,
        "temporal_signal_detected": None,
        "merit_score": None,
        "root_cause": None,
        "expected_root_cause": expected_root_cause,
        "root_cause_match": None,
        "explanation_summary": None,
    }

    try:
        tr = tick_records if tick_records is not None else list(
            _safe_get(btrace_result, "tick_records") or []
        )
    except Exception:
        tr = []

    row["tick_count"] = len(tr) if tr is not None else 0
    try:
        row["unique_node_count"] = _unique_node_names(tr)
    except Exception:
        row["unique_node_count"] = None

    sm: Optional[Mapping[str, FailureNode]] = structure_map
    if sm is not None:
        try:
            row["structure_map_node_count"] = len(sm)
        except Exception:
            row["structure_map_node_count"] = None
    else:
        row["structure_map_node_count"] = None

    if sm is not None and tr:
        try:
            matched, total, _missing = validate_tick_records_against_structure_map(
                tr, dict(sm), print_report=False
            )
            row["structure_map_coverage"] = (
                (matched / total) if total else None
            )
        except Exception:
            row["structure_map_coverage"] = None
    else:
        row["structure_map_coverage"] = None

    cg = _safe_get(btrace_result, "causal_graph")
    row["causal_edge_count"] = _causal_graph_edge_count(cg)

    try:
        if cg is not None:
            n_prov, _, _ = phase36_metrics(tr, cg)
        else:
            pe = build_provenance_edges(tr)
            n_prov = len(pe or [])
        row["provenance_edge_count"] = int(n_prov)
    except Exception:
        row["provenance_edge_count"] = None

    cps = _safe_get(btrace_result, "changepoints")
    try:
        row["changepoint_count"] = len(cps) if cps is not None else 0
    except Exception:
        row["changepoint_count"] = None

    patterns = _safe_get(btrace_result, "patterns")
    try:
        p_len = len(patterns) if patterns is not None else 0
    except Exception:
        p_len = 0
    try:
        cp_n = row["changepoint_count"] or 0
    except Exception:
        cp_n = 0
    row["temporal_signal_detected"] = bool(cp_n > 0 or p_len > 0)

    merit = _safe_get(btrace_result, "merit")
    try:
        row["merit_score"] = float(_safe_get(merit, "composite")) if merit is not None else None
    except Exception:
        row["merit_score"] = None

    explanation = _safe_get(btrace_result, "explanation")
    row["mission_outcome"] = _safe_get(explanation, "mission_outcome")
    rc = _safe_get(explanation, "root_cause")
    row["root_cause"] = rc
    row["explanation_summary"] = _explanation_summary(explanation)

    if expected_root_cause is None:
        row["root_cause_match"] = None
    else:
        actual = _normalize_root_name(rc)
        exp = str(expected_root_cause).strip()
        if actual is None:
            row["root_cause_match"] = False
        else:
            try:
                from btrace.integrations.kios.naming import display_kios_name

                actual_cmp = display_kios_name(actual)
                exp_cmp = display_kios_name(exp)
            except Exception:
                actual_cmp, exp_cmp = actual, exp
            row["root_cause_match"] = actual_cmp.lower() == exp_cmp.lower()

    if metadata:
        row["run_metadata"] = dict(metadata)

    return row
