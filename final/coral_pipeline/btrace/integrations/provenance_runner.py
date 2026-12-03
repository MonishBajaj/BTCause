"""
Phase 3.6 — integration runner: enables ``build_provenance_edges`` in the causal graph.

Subclasses :class:`btrace.runner.BTRACERunner`. HP wiring (explicit root + DAG)
is inherited from the base runner so production and tests share one path.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from btrace.runner import BTRACERunner
from btrace.shared.data_types import CausalGraphResult, FailureNode, TickRecord
from btrace.step1_tick_capture.structure_extractor import build_provenance_edges
from btrace.step3_causal_graph import CausalGraphBuilder


class ProvenanceBTRACERunner(BTRACERunner):
    """Same as :class:`BTRACERunner` but passes ``provenance_edges`` into ``CausalGraphBuilder``."""

    def _build_causal_graph(
        self,
        tick_records: List[TickRecord],
        structure_map: Dict[str, FailureNode],
    ) -> CausalGraphResult:
        provenance_edges: Optional[List] = None
        try:
            pe = build_provenance_edges(tick_records)
            provenance_edges = pe if pe else None
        except Exception:
            provenance_edges = None
        return CausalGraphBuilder().build(
            tick_records,
            structure_map,
            provenance_edges=provenance_edges,
        )
