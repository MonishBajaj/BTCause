from __future__ import annotations

from typing import Dict, List, Optional, Set, Tuple

from btrace.shared.data_types import (
    CausalGraphResult,
    CausalityResult,
    ChainOrderingResult,
    ChangePoint,
    FailureNode,
    FrequentPattern,
    MERITResult,
    MissionExplanation,
    TickRecord,
)


class MERITScorer:
    """MERIT self-validation for single-agent explanation quality."""

    def __init__(
        self,
        explanation: MissionExplanation,
        tick_records: List[TickRecord],
        structure_map: Dict[str, FailureNode],
        causal_graph: CausalGraphResult,
        causality_results: List[CausalityResult],
        chain_ordering: ChainOrderingResult,
        patterns: List[FrequentPattern],
        changepoints: List[ChangePoint],
    ) -> None:
        self.explanation = explanation
        self.tick_records = tick_records
        self.structure_map = structure_map
        self.causal_graph = causal_graph
        self.causality_results = causality_results
        self.chain_ordering = chain_ordering
        self.patterns = patterns
        self.changepoints = changepoints

    def score(self) -> MERITResult:
        ta, ta_details = self.score_temporal_accuracy()
        cc, cc_details = self.score_causal_consistency()
        composite = (ta + cc) / 2.0
        return MERITResult(
            temporal_accuracy=ta,
            causal_consistency=cc,
            composite=composite,
            details={"temporal_accuracy": ta_details, "causal_consistency": cc_details},
        )

    def score_temporal_accuracy(self) -> Tuple[float, Dict]:
        if not self.tick_records and self.explanation.mission_outcome == "SUCCESS":
            return 1.0, {
                "root_tick_accuracy": 1.0,
                "node_count_accuracy": 1.0,
                "changepoint_alignment": 1.0,
                "depth_accuracy": 1.0,
                "type_accuracy": 1.0,
            }

        total_ticks = max(1, len(self.tick_records))

        # 1) Root cause tick accuracy.
        root_tick_acc = 1.0
        rc = self.explanation.root_cause or {}
        rc_name = rc.get("node_name")
        rc_claimed_tick = rc.get("tick")
        if isinstance(rc_name, str) and isinstance(rc_claimed_tick, int):
            actual_tick = self._first_failure_tick_for_node(rc_name)
            if actual_tick is None:
                root_tick_acc = 0.0
            else:
                root_tick_acc = 1.0 - (abs(rc_claimed_tick - actual_tick) / total_ticks)
                root_tick_acc = max(0.0, min(1.0, root_tick_acc))
        elif self.explanation.root_cause is not None:
            root_tick_acc = 0.0

        # 2) Node count accuracy.
        node_accs: List[float] = []
        for row in self.explanation.node_summaries:
            name = row.get("node_name")
            claimed_failures = row.get("failure_count")
            if not isinstance(name, str) or not isinstance(claimed_failures, int):
                continue
            actual_failures = self._failure_count_for_node(name)
            node_acc = 1.0 - (abs(claimed_failures - actual_failures) / total_ticks)
            node_accs.append(max(0.0, min(1.0, node_acc)))
        node_count_acc = sum(node_accs) / len(node_accs) if node_accs else 1.0

        # 3) Changepoint alignment.
        detected_cp_ticks = [cp.tick for cp in self.changepoints]
        claimed_cp_ticks = [
            cp.get("tick")
            for cp in (self.explanation.temporal_context.get("phase_transition", []) or [])
            if isinstance(cp, dict) and isinstance(cp.get("tick"), int)
        ]
        if detected_cp_ticks and claimed_cp_ticks:
            cp_error = abs(detected_cp_ticks[0] - claimed_cp_ticks[0])
            cp_acc = 1.0 - (cp_error / total_ticks)
            cp_acc = max(0.0, min(1.0, cp_acc))
        elif not detected_cp_ticks and not claimed_cp_ticks:
            cp_acc = 1.0
        else:
            cp_acc = 0.0

        # 4) Depth accuracy.
        max_tree_depth = max((fn.depth for fn in self.structure_map.values()), default=1)
        root_name = rc_name if isinstance(rc_name, str) else None
        actual_depth = self.chain_ordering.propagation_depth.get(root_name, 0) if root_name else 0
        claimed_depth = len(self.explanation.causal_chain)
        if max_tree_depth <= 0:
            depth_acc = 1.0
        else:
            depth_acc = 1.0 - (abs(claimed_depth - actual_depth) / max_tree_depth)
            depth_acc = max(0.0, min(1.0, depth_acc))

        # 5) Type accuracy.
        total_nodes = 0
        type_matches = 0
        for row in self.explanation.node_summaries:
            name = row.get("node_name")
            claimed_type = row.get("node_type")
            if not isinstance(name, str):
                continue
            total_nodes += 1
            actual_type = self.structure_map.get(name).node_type if name in self.structure_map else None
            if claimed_type == actual_type:
                type_matches += 1
        type_acc = (type_matches / total_nodes) if total_nodes else 1.0

        # Equal weight across the five temporal sub-checks.
        score = (
            root_tick_acc
            + node_count_acc
            + cp_acc
            + depth_acc
            + type_acc
        ) / 5.0
        return score, {
            "root_tick_accuracy": root_tick_acc,
            "node_count_accuracy": node_count_acc,
            "changepoint_alignment": cp_acc,
            "depth_accuracy": depth_acc,
            "type_accuracy": type_acc,
        }

    def score_causal_consistency(self) -> Tuple[float, Dict]:
        # 1) Edge F1 between explanation and formal causal edges.
        explanation_edges: Set[Tuple[str, str]] = {
            (link.get("from_node"), link.get("to_node"))
            for link in self.explanation.causal_chain
            if isinstance(link.get("from_node"), str) and isinstance(link.get("to_node"), str)
        }

        confirmed_causes = {r.node_name for r in self.causality_results if r.is_actual_cause}
        formal_edges: Set[Tuple[str, str]] = set()
        for (src, dst), evidence in self.causal_graph.edge_evidence.items():
            if src not in confirmed_causes:
                continue
            c2 = evidence.get("criterion2", {})
            is_structural = bool(c2.get("structural_block"))
            is_data = bool(c2.get("key_overlap"))
            if is_structural or is_data:
                formal_edges.add((src, dst))

        intersection = explanation_edges.intersection(formal_edges)
        if not explanation_edges and not formal_edges:
            edge_f1 = 1.0
            precision = 1.0
            recall = 1.0
        else:
            precision = len(intersection) / len(explanation_edges) if explanation_edges else 0.0
            recall = len(intersection) / len(formal_edges) if formal_edges else 0.0
            edge_f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

        # 2) Responsibility accuracy.
        rc = self.explanation.root_cause or {}
        rc_name = rc.get("node_name")
        claimed_resp = rc.get("responsibility")
        actual = next((r for r in self.causality_results if r.node_name == rc_name), None)
        if actual is not None and isinstance(claimed_resp, (int, float)):
            resp_error = abs(float(claimed_resp) - actual.responsibility)
            resp_acc = max(0.0, 1.0 - resp_error)
        elif self.explanation.root_cause is None and not any(r.is_actual_cause for r in self.causality_results):
            resp_acc = 1.0
        else:
            resp_acc = 0.0

        # 3) Root cause validity.
        if self.explanation.root_cause is None and not any(r.is_actual_cause for r in self.causality_results):
            root_validity = 1.0
        else:
            root_validity = 1.0 if (actual is not None and actual.is_actual_cause) else 0.0

        # Equal weight across the three causal sub-checks.
        score = (edge_f1 + resp_acc + root_validity) / 3.0
        return score, {
            "edge_f1": edge_f1,
            "precision": precision,
            "recall": recall,
            "responsibility_accuracy": resp_acc,
            "root_cause_validity": root_validity,
        }

    def _first_failure_tick_for_node(self, node_name: str) -> Optional[int]:
        for rec in sorted(self.tick_records, key=lambda r: r.tick):
            for ev in rec.node_events:
                if ev.node_name == node_name and ev.status == "FAILURE":
                    return rec.tick
        return None

    def _failure_count_for_node(self, node_name: str) -> int:
        count = 0
        for rec in self.tick_records:
            for ev in rec.node_events:
                if ev.node_name == node_name and ev.status == "FAILURE":
                    count += 1
        return count
