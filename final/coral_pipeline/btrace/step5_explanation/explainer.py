from __future__ import annotations

from dataclasses import asdict
from typing import Any, Dict, List, Optional

from btrace.shared.data_types import (
    CausalGraphResult,
    CausalityResult,
    ChainOrderingResult,
    ChangePoint,
    FailureNode,
    FrequentPattern,
    MissionExplanation,
    TickRecord,
)
from btrace.shared.mission_outcome import FAILURE, MissionOutcomeEvaluator, default_outcome_evaluator
from btrace.shared.status_lookup import get_node_status, structural_root_name


class Explainer:
    """Deterministic, evidence-grounded explanation builder for single-agent BT failures."""

    def __init__(
        self,
        tick_records: List[TickRecord],
        structure_map: Dict[str, FailureNode],
        causality_results: List[CausalityResult],
        causal_graph: CausalGraphResult,
        chain_ordering: ChainOrderingResult,
        patterns: List[FrequentPattern],
        changepoints: List[ChangePoint],
        *,
        root_node_name: Optional[str] = None,
        outcome_evaluator: Optional[MissionOutcomeEvaluator] = None,
        goal_predicates: Optional[List[str]] = None,
        termination_status: Optional[str] = None,
    ) -> None:
        self.tick_records = tick_records
        self.structure_map = structure_map
        self.causality_results = causality_results
        self.causal_graph = causal_graph
        self.chain_ordering = chain_ordering
        self.patterns = patterns
        self.changepoints = changepoints
        if root_node_name:
            self.root_node_name = root_node_name
        else:
            from btrace.step4_causality_testing.halpern_pearl import _infer_root_name

            self.root_node_name = _infer_root_name(tick_records, structure_map)
        self.outcome_evaluator = outcome_evaluator or default_outcome_evaluator()
        self.goal_predicates = list(goal_predicates) if goal_predicates else None
        self.termination_status = termination_status

    def explain_mission(self) -> MissionExplanation:
        mission_outcome = self._mission_outcome()
        node_summaries = self._build_node_summaries()
        if mission_outcome != FAILURE:
            return MissionExplanation(
                mission_outcome=mission_outcome,
                root_cause=None,
                causal_chain=[],
                node_summaries=node_summaries,
                timeline=self._build_timeline(),
                temporal_context=self._build_temporal_context(),
                blackboard_narrative=[],
            )

        root_cause = self._identify_root_cause()
        return MissionExplanation(
            mission_outcome=FAILURE,
            root_cause=root_cause,
            causal_chain=self._build_causal_chain(),
            node_summaries=node_summaries,
            timeline=self._build_timeline(),
            temporal_context=self._build_temporal_context(),
            blackboard_narrative=self._build_blackboard_narrative(),
        )

    def _mission_outcome(self) -> str:
        return self.outcome_evaluator.evaluate_ticks(
            self.tick_records,
            self.structure_map,
            root_node_name=self.root_node_name,
            goal_predicates=self.goal_predicates,
            termination_status=self.termination_status,
        )

    def _build_node_summaries(self) -> List[dict]:
        result: List[dict] = []
        root_name = self._root_name()
        root_cause_name = (
            self._identify_root_cause().get("node_name") if self._identify_root_cause() else None
        )
        chain_nodes = set(self.chain_ordering.topological_order)

        for node_name, node in sorted(self.structure_map.items()):
            success = failure = running = 0
            first_failure_tick: Optional[int] = None
            status_at_end: Optional[str] = None
            for rec in self.tick_records:
                status = self._status_of_node(rec, node_name)
                if status is None:
                    continue
                if status == "SUCCESS":
                    success += 1
                elif status == "FAILURE":
                    failure += 1
                    if first_failure_tick is None:
                        first_failure_tick = rec.tick
                elif status == "RUNNING":
                    running += 1
                status_at_end = status

            if node_name == root_name and status_at_end is None:
                status_at_end = "UNKNOWN"

            result.append(
                {
                    "node_name": node_name,
                    "node_type": node.node_type,
                    "success_count": success,
                    "failure_count": failure,
                    "running_count": running,
                    "total_ticks_active": success + failure + running,
                    "first_failure_tick": first_failure_tick,
                    "status_at_end": status_at_end,
                    "is_root_cause": node_name == root_cause_name,
                    "is_in_causal_chain": node_name in chain_nodes,
                }
            )
        return result

    def _identify_root_cause(self) -> Optional[dict]:
        actual = [r for r in self.causality_results if r.is_actual_cause]
        if not actual:
            return None
        chosen = sorted(actual, key=lambda r: (-r.responsibility, r.tick))[0]
        mechanism = "unknown"
        for (src, _dst), ev in self.causal_graph.edge_evidence.items():
            if src != chosen.node_name:
                continue
            if ev.get("criterion2", {}).get("structural_block"):
                mechanism = "structural_block"
                break
            if ev.get("criterion2", {}).get("key_overlap"):
                mechanism = "data_dependency"
                break
        return {
            "node_name": chosen.node_name,
            "tick": chosen.tick,
            "responsibility": chosen.responsibility,
            "mechanism": mechanism,
            "counterfactual": (
                f"When {chosen.node_name} is set to SUCCESS from tick {chosen.tick}, "
                "the mission outcome changes to SUCCESS."
            ),
        }

    def _build_causal_chain(self) -> List[dict]:
        links: List[dict] = []
        topo = self.chain_ordering.topological_order
        for i in range(len(topo) - 1):
            src, dst = topo[i], topo[i + 1]
            ev = self.causal_graph.edge_evidence.get((src, dst), {})
            if not ev:
                continue
            if ev.get("criterion2", {}).get("structural_block"):
                link_type = "structural_block"
            elif ev.get("criterion2", {}).get("key_overlap"):
                link_type = "data_dependency"
            else:
                link_type = "unknown"
            links.append(
                {
                    "from_node": src,
                    "to_node": dst,
                    "link_type": link_type,
                    "temporal_gap": ev.get("temporal_gap"),
                    "evidence": ev,
                }
            )
        # If only one confirmed cause exists, include direct outgoing graph edges for traceability.
        if not links and self.causal_graph.graph is not None:
            root = self._identify_root_cause()
            if root is not None:
                src = root["node_name"]
                for _, dst in sorted(self.causal_graph.graph.out_edges(src)):
                    ev = self.causal_graph.edge_evidence.get((src, dst), {})
                    if not ev:
                        continue
                    if ev.get("criterion2", {}).get("structural_block"):
                        link_type = "structural_block"
                    elif ev.get("criterion2", {}).get("key_overlap"):
                        link_type = "data_dependency"
                    else:
                        link_type = "unknown"
                    links.append(
                        {
                            "from_node": src,
                            "to_node": dst,
                            "link_type": link_type,
                            "temporal_gap": ev.get("temporal_gap"),
                            "evidence": ev,
                        }
                    )
        return links

    def _build_timeline(self) -> List[dict]:
        timeline: List[dict] = []
        first_failure_tick = None
        for rec in self.tick_records:
            if any(ev.status == "FAILURE" for ev in rec.node_events):
                first_failure_tick = rec.tick
                break

        normal_start: Optional[int] = None
        for idx, rec in enumerate(self.tick_records):
            failures = [ev.node_name for ev in rec.node_events if ev.status == "FAILURE"]
            if not failures:
                if normal_start is None:
                    normal_start = rec.tick
                # flush normal range on last item
                if idx == len(self.tick_records) - 1:
                    timeline.append(
                        {
                            "tick_range": [normal_start, rec.tick],
                            "summary": f"Ticks {normal_start}-{rec.tick}: normal execution.",
                            "significance": "normal",
                        }
                    )
                continue

            if normal_start is not None:
                prev_tick = self.tick_records[idx - 1].tick
                timeline.append(
                    {
                        "tick_range": [normal_start, prev_tick],
                        "summary": f"Ticks {normal_start}-{prev_tick}: normal execution.",
                        "significance": "normal",
                    }
                )
                normal_start = None

            significance = "cascade"
            if first_failure_tick is not None and rec.tick == first_failure_tick:
                significance = "first_failure"
            elif any(fn in self.chain_ordering.downstream_chain.get(src, []) for src in self.chain_ordering.topological_order for fn in failures):
                significance = "blocked"

            timeline.append(
                {
                    "tick": rec.tick,
                    "failures": failures,
                    "summary": f"Tick {rec.tick}: failed nodes {failures}.",
                    "significance": significance,
                }
            )
        return timeline

    def _build_temporal_context(self) -> dict:
        recurring_patterns = [
            {
                "pattern": p.pattern,
                "support": p.support,
                "tick_ranges": p.tick_ranges,
            }
            for p in sorted(self.patterns, key=lambda x: x.support, reverse=True)[:5]
        ]
        phase_transition = [asdict(cp) for cp in self.changepoints]

        failure_ticks = sorted(
            {
                rec.tick
                for rec in self.tick_records
                for ev in rec.node_events
                if ev.status == "FAILURE" and ev.node_type in ("Action", "Condition")
            }
        )
        classification = self._classify_failure(failure_ticks)

        return {
            "recurring_patterns": recurring_patterns,
            "phase_transition": phase_transition,
            "failure_classification": classification,
        }

    def _build_blackboard_narrative(self) -> List[str]:
        lines: List[str] = []
        seen = set()
        for link in self._build_causal_chain():
            src = link["from_node"]
            dst = link["to_node"]
            shared = link.get("evidence", {}).get("shared_keys", [])
            for key in shared:
                pair = (src, dst, key)
                if pair in seen:
                    continue
                seen.add(pair)
                write_tick = self._first_write_tick(src, key)
                read_tick = self._first_read_tick(dst, key)
                if write_tick is None and read_tick is None:
                    lines.append(
                        f"{src} was expected to write {key} and {dst} was expected to read it, but neither "
                        "executed successfully. This is a structural data dependency."
                    )
                elif write_tick is None:
                    lines.append(
                        f"{src} was expected to write {key} but failed before doing so. {dst} could not read {key}."
                    )
                elif read_tick is None:
                    lines.append(
                        f"{src} wrote {key} at tick {write_tick}. {dst} was blocked and never read {key}."
                    )
                else:
                    lines.append(
                        f"{src} wrote {key} at tick {write_tick}. {dst} read {key} at tick {read_tick} and failed."
                    )
        return lines

    def _status_of_node(self, rec: TickRecord, node_name: str) -> Optional[str]:
        return get_node_status(rec, node_name)

    def _first_write_tick(self, node_name: str, key: str) -> Optional[int]:
        for rec in self.tick_records:
            for delta in rec.blackboard_updates:
                if delta.writer_node == node_name and delta.key == key:
                    return rec.tick
        return None

    def _first_read_tick(self, node_name: str, key: str) -> Optional[int]:
        for rec in self.tick_records:
            for ref in rec.blackboard_reads:
                if ref.node_name == node_name and ref.key == key:
                    return rec.tick
        return None

    def _root_name(self) -> Optional[str]:
        if self.root_node_name:
            return self.root_node_name
        return structural_root_name(self.structure_map)

    def _classify_failure(self, failure_ticks: List[int]) -> str:
        if len(failure_ticks) <= 1:
            return "one_time"
        gaps = [b - a for a, b in zip(failure_ticks, failure_ticks[1:])]
        has_recovery = any(g > 1 for g in gaps)
        if not has_recovery:
            return "sudden"
        # If failures end in a contiguous block after intermittent behavior => escalating.
        tail_start = failure_ticks[-1]
        tail_len = 1
        for i in range(len(failure_ticks) - 2, -1, -1):
            if failure_ticks[i] == tail_start - 1:
                tail_start = failure_ticks[i]
                tail_len += 1
            else:
                break
        if tail_len >= 2 and tail_start > failure_ticks[0]:
            return "escalating"
        return "intermittent"


class PipelineContextBuilder:
    """Compact context payload for optional report generation."""

    def build_context(
        self,
        mission_explanation: MissionExplanation,
        tick_records: List[TickRecord],
        patterns: List[Any],
        changepoints: List[Any],
        dataflow_result: Any,
        causal_graph_result: CausalGraphResult,
        causality_results: List[CausalityResult],
        chain_ordering: ChainOrderingResult,
    ) -> Dict[str, Any]:
        return {
            "mission_summary": asdict(mission_explanation),
            "tick_summary": {
                "tick_count": len(tick_records),
                "first_failure_tick": next(
                    (
                        rec.tick
                        for rec in tick_records
                        for ev in rec.node_events
                        if ev.status == "FAILURE"
                    ),
                    None,
                ),
            },
            "temporal_patterns": [asdict(p) for p in patterns[:5]],
            "changepoints": [asdict(cp) for cp in changepoints],
            "causal_graph_edges": [
                {"source": u, "target": v, "evidence": ev}
                for (u, v), ev in causal_graph_result.edge_evidence.items()
            ],
            "causality_verdicts": [asdict(r) for r in causality_results],
            "chain_ordering": {
                "topological_order": chain_ordering.topological_order,
                "propagation_depth": chain_ordering.propagation_depth,
                "downstream_chain": chain_ordering.downstream_chain,
            },
        }
