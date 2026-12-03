"""Phase 3.6 — validation metrics for provenance + decision signatures."""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from btrace.shared.data_types import CausalGraphResult, FailureNode, TickRecord
from btrace.step1_tick_capture.structure_extractor import build_provenance_edges


def phase36_metrics(
    tick_records: List[TickRecord],
    causal_graph: CausalGraphResult,
) -> Tuple[int, int, float]:
    """
    Returns ``(provenance_edges_count, blackboard_dependency_edges_count, decision_sig_coverage)``.

    ``blackboard_dependency_edges_count`` counts DAG edges whose evidence has
    ``provenance`` True (tick-precise write→read path).
    """
    try:
        prov = build_provenance_edges(tick_records)
        n_prov = len(prov)
    except Exception:
        n_prov = 0

    n_bb_dep = 0
    G = causal_graph.graph
    if G is not None:
        for _u, _v, data in G.edges(data=True):
            ev = data.get("evidence") if isinstance(data, dict) else None
            if isinstance(ev, dict) and ev.get("provenance") is True:
                n_bb_dep += 1

    total = len(tick_records)
    if total == 0:
        cov = 1.0
    else:
        with_sig = sum(
            1 for r in tick_records if "__decision_signature__" in r.blackboard_state
        )
        cov = with_sig / total

    return n_prov, n_bb_dep, cov


def print_phase36_validation_summary(
    tick_records: List[TickRecord],
    structure_map: Dict[str, FailureNode],
    causal_graph: CausalGraphResult,
) -> None:
    """Print Phase 3.6 validation lines (stdout)."""
    _ = structure_map  # reserved for future structure checks
    n_prov, n_bb, cov = phase36_metrics(tick_records, causal_graph)
    print(f"[phase3.6] provenance_edges_count: {n_prov}")
    print(
        f"[phase3.6] blackboard_dependency_edges_count "
        f"(DAG edges with evidence.provenance=True): {n_bb}"
    )
    print(
        f"[phase3.6] decision_signature_coverage "
        f"(ticks with blackboard_state['__decision_signature__']): {cov:.1%}"
    )
