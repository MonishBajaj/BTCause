from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import networkx as nx

from btrace.shared.data_types import CausalGraphResult, FailureNode, ProvenanceEdge, TickRecord
from btrace.step1_tick_capture.structure_extractor import enrich_structure_map_from_runtime
from btrace.step3_causal_graph.failure_collector import (
    build_failure_nodes,
    collect_anonymous_failure_events,
    collect_failure_events,
    inject_blocked_siblings,
)
from btrace.step3_causal_graph.parallel_arbitrator import arbitrate_parallel_failures


class CausalGraphBuilder:
    """Builds a single-agent causal graph from structural and key-overlap criteria."""

    def __init__(self) -> None:
        pass

    def build(
        self,
        tick_records: List[TickRecord],
        structure_map: Dict[str, FailureNode],
        provenance_edges: Optional[List[ProvenanceEdge]] = None,
    ) -> CausalGraphResult:
        """Build the causal graph.

        When *provenance_edges* is supplied (produced by
        ``build_provenance_edges`` in structure_extractor.py), data-dependency
        edges use tick-precise last-write-wins provenance instead of
        aggregated key-set intersection.  Structural (sibling-sequence
        blocking) edges are unaffected.  Each edge in the result carries a
        ``"provenance": True/False`` flag indicating which method was used.

        Falls back to the original aggregated key-overlap method when
        *provenance_edges* is ``None`` or empty.
        """
        structure_map = enrich_structure_map_from_runtime(structure_map, tick_records)
        max_tick = max((r.tick for r in tick_records), default=0)
        failure_ticks = collect_failure_events(tick_records, structure_map)
        anonymous_failures = collect_anonymous_failure_events(tick_records, structure_map)
        failure_ticks = inject_blocked_siblings(failure_ticks, structure_map, max_tick)
        failure_nodes = build_failure_nodes(
            failure_ticks, structure_map, anonymous_failures=anonymous_failures
        )
        self._infer_anonymous_blackboard_reads(failure_nodes, tick_records)

        G = nx.DiGraph()
        for f in failure_nodes:
            G.add_node(f.node_name)

        # Build provenance lookup: (writer_node, reader_node) → matching edges.
        provenance_map: Dict[Tuple[str, str], List[ProvenanceEdge]] = {}
        if provenance_edges:
            for pe in provenance_edges:
                provenance_map.setdefault((pe.writer_node, pe.reader_node), []).append(pe)
        use_provenance = bool(provenance_edges)

        edge_evidence: Dict[Tuple[str, str], Dict[str, Any]] = {}

        pairs = list(failure_nodes)
        for fa in pairs:
            for fb in pairs:
                if fa.node_name == fb.node_name:
                    continue
                # Parallel sibling pairs are deferred to the arbitration pass
                # below, which uses provenance to distinguish ordered from
                # concurrent causes instead of the generic criteria here.
                if self._are_parallel_siblings(fa, fb):
                    continue
                if use_provenance:
                    ev = self._try_edge_provenance(fa, fb, provenance_map)
                else:
                    ev = self._try_edge(fa, fb, structure_map)
                    if ev is not None:
                        ev["provenance"] = False
                if ev is None:
                    continue
                a, b = fa.node_name, fb.node_name
                if not G.has_edge(a, b):
                    G.add_edge(a, b, evidence=ev)
                    edge_evidence[(a, b)] = ev

        # --- Parallel arbitration pass ---
        # Group failing nodes by their Parallel parent, then arbitrate within
        # each group to produce ordered edges or concurrent-cause labels.
        parallel_groups: Dict[str, List[str]] = {}
        for f in failure_nodes:
            if (f.parent_type or "").lower().startswith("parallel") and f.parent_name:
                parallel_groups.setdefault(f.parent_name, []).append(f.node_name)

        concurrent_causes: List[str] = []
        for parent_name, children in parallel_groups.items():
            if len(children) < 2:
                continue
            arb = arbitrate_parallel_failures(children, provenance_edges or [], G)

            for upstream, downstream in arb["ordered"]:
                if not G.has_edge(upstream, downstream):
                    arb_ev: Dict[str, Any] = {
                        "parallel_arbitrated": True,
                        "provenance": use_provenance,
                        "path_type": "parallel_data_dependency",
                        "parallel_parent": parent_name,
                    }
                    G.add_edge(upstream, downstream, evidence=arb_ev)
                    edge_evidence[(upstream, downstream)] = arb_ev

            for node_name in arb["concurrent"] + arb["ambiguous"]:
                G.nodes[node_name]["concurrent_cause"] = True
                if node_name not in concurrent_causes:
                    concurrent_causes.append(node_name)

        return CausalGraphResult(
            graph=G,
            failure_nodes=failure_nodes,
            edge_evidence=edge_evidence,
            concurrent_causes=concurrent_causes,
        )

    def _infer_anonymous_blackboard_reads(
        self,
        failure_nodes: List[FailureNode],
        tick_records: List[TickRecord],
    ) -> None:
        """Infer blackboard_reads for anonymous failure nodes from state deltas.

        Anonymous nodes like '?fails' are synthetic — they have no declared
        blackboard_reads. But the predicate they checked can be inferred:
        it is any key present in blackboard_state at tick (N-1) that is
        absent at tick N (the anonymous failure tick).

        Mutates failure_nodes in place — adds inferred reads to the
        FailureNode so that key_overlap and provenance edge building work.
        """
        from btrace.shared.data_types import ANONYMOUS_NODE_SENTINEL_DEPTH

        # Build tick→blackboard_state lookup
        state_by_tick: Dict[int, Dict] = {
            rec.tick: rec.blackboard_state for rec in tick_records
        }
        for fn in failure_nodes:
            if fn.depth != ANONYMOUS_NODE_SENTINEL_DEPTH:
                continue  # only process anonymous nodes
            if fn.blackboard_reads:
                continue  # already has reads — don't overwrite
            anon_tick = fn.tick
            prev_tick = anon_tick - 1
            curr_state = state_by_tick.get(anon_tick, {})
            prev_state = state_by_tick.get(prev_tick, {})
            # Keys present before but gone now = the predicate ?fails checked
            disappeared = [
                k for k in prev_state
                if k not in curr_state and not k.startswith("__")
            ]
            if disappeared:
                fn.blackboard_reads = disappeared

    def _try_edge(
        self,
        fa: FailureNode,
        fb: FailureNode,
        structure_map: Dict[str, FailureNode],
    ) -> Optional[Dict[str, Any]]:
        _ = structure_map
        # Criterion 1: temporal precedence.
        if fa.tick > fb.tick:
            return None

        # Criterion 2: mechanism (at least one true).
        c2a = self._sibling_sequence_block(fa, fb)
        c2b = self._key_overlap(fa, fb)
        if not (c2a or c2b):
            return None

        # Criterion 3: counterfactual proxy (at least one true).
        c3a = self._key_overlap(fa, fb)
        c3b = self._sibling_sequence_block(fa, fb)
        if not (c3a or c3b):
            return None

        shared_keys = sorted(set(fa.blackboard_writes) & set(fb.blackboard_reads))
        path_type = "structural_block" if c2a else "key_overlap"
        counterfactual_type = "key_overlap" if c3a else "structural_block"

        ev: Dict[str, Any] = {
            "criterion1_temporal": fa.tick <= fb.tick,
            "criterion2": {
                "structural_block": c2a,
                "key_overlap": c2b,
            },
            "criterion3": {
                "key_overlap": c3a,
                "structural_block": c3b,
            },
            "temporal_gap": fb.tick - fa.tick,
            "path_type": path_type,
            "counterfactual_type": counterfactual_type,
            "shared_keys": shared_keys,
        }
        return ev

    @staticmethod
    def _sibling_sequence_block(fa: FailureNode, fb: FailureNode) -> bool:
        if fa.parent_name is None or fb.parent_name is None:
            return False
        if fa.parent_name != fb.parent_name:
            return False
        fa_parent = (fa.parent_type or "").lower()
        fb_parent = (fb.parent_type or "").lower()
        if not fa_parent.startswith("sequence") or not fb_parent.startswith("sequence"):
            return False
        return fa.child_index < fb.child_index

    @staticmethod
    def _key_overlap(fa: FailureNode, fb: FailureNode) -> bool:
        return bool(set(fa.blackboard_writes) & set(fb.blackboard_reads))

    @staticmethod
    def _are_parallel_siblings(fa: FailureNode, fb: FailureNode) -> bool:
        """True when fa and fb share a Parallel parent — handled by arbitration."""
        if fa.parent_name is None or fb.parent_name is None:
            return False
        if fa.parent_name != fb.parent_name:
            return False
        return (fa.parent_type or "").lower().startswith("parallel") and (
            fb.parent_type or ""
        ).lower().startswith("parallel")

    def _try_edge_provenance(
        self,
        fa: FailureNode,
        fb: FailureNode,
        provenance_map: Dict[Tuple[str, str], List[ProvenanceEdge]],
    ) -> Optional[Dict[str, Any]]:
        """Edge test using tick-precise provenance data.

        Data edges: a ``ProvenanceEdge`` with ``writer_node=fa`` and
        ``reader_node=fb`` must exist.  Because ``ProvenanceEdge`` is built
        with ``write_tick < read_tick`` by construction, temporal ordering of
        the actual accesses is already guaranteed.

        Structural (sibling-sequence blocking) edges: still gated on
        ``fa.tick <= fb.tick`` (failure-tick ordering) since no per-access
        tick is available for the structural criterion.
        """
        # Structural block: fa must be an earlier Sequence sibling AND fail first.
        c2a = self._sibling_sequence_block(fa, fb) and fa.tick <= fb.tick

        # Provenance-based data edge: any matching ProvenanceEdge for this pair.
        matching: List[ProvenanceEdge] = provenance_map.get(
            (fa.node_name, fb.node_name), []
        )
        c2b = bool(matching)

        if not (c2a or c2b):
            return None

        shared_keys = sorted({pe.key for pe in matching})
        provenance_details = [
            {"key": pe.key, "write_tick": pe.write_tick, "read_tick": pe.read_tick}
            for pe in matching
        ]
        path_type = "structural_block" if c2a and not c2b else "key_overlap"
        counterfactual_type = "key_overlap" if c2b else "structural_block"

        return {
            "criterion1_temporal": fa.tick <= fb.tick,
            "criterion2": {
                "structural_block": c2a,
                "key_overlap": c2b,
            },
            "criterion3": {
                "key_overlap": c2b,
                "structural_block": c2a,
            },
            "temporal_gap": fb.tick - fa.tick,
            "path_type": path_type,
            "counterfactual_type": counterfactual_type,
            "shared_keys": shared_keys,
            "provenance": True,
            "provenance_details": provenance_details,
        }
