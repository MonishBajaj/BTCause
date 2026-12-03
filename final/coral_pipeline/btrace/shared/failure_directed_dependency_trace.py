"""Failure-directed dependency trace (V2 Phase 2).

Observational sidecar referencing existing BTRACE evidence. Multi-hop backward
traversal connects causal gaps and behavior contracts without building competing
producer/consumer graphs, requirement forests, or ordering engines.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Mapping, Optional, Sequence, Set, Tuple

from btrace.shared.behavior_contract import BehaviorContract
from btrace.shared.causal_gap import (
    GAP_PRODUCER_EXECUTED_NO_EFFECT,
    GAP_PRODUCER_NOT_EXECUTED,
    GAP_UNESTABLISHED_REQUIRED_STATE,
    GAP_UNSATISFIED_REQUIREMENT,
    CausalGap,
    CausalGapAnalysis,
)
from btrace.shared.data_types import FailureNode, TickRecord
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.dependency_violation import DependencyViolation, extract_dependency_violations
from btrace.shared.execution_path_control import enrich_paths_with_control_context
from btrace.shared.state_model import StatePredicate
from btrace.shared.status_lookup import get_node_status

PROVENANCE_GAP = "causal_gap"
PROVENANCE_GAP_EVIDENCE = "causal_gap.evidence"
PROVENANCE_BEHAVIOR_CONTRACT = "behavior_contract"
PROVENANCE_STRUCTURE_MAP = "structure_map"
PROVENANCE_TICK_RECORD = "tick_record"
PROVENANCE_EXECUTION_STATE = "ExecutionStateView"

_REQUIREMENT_GAP_TYPES = frozenset(
    {
        GAP_UNSATISFIED_REQUIREMENT,
        GAP_UNESTABLISHED_REQUIRED_STATE,
        GAP_PRODUCER_NOT_EXECUTED,
        GAP_PRODUCER_EXECUTED_NO_EFFECT,
    }
)

# Gaps eligible to seed failure-directed traversal (observational producer-consumer links).
_SEED_GAP_TYPES = _REQUIREMENT_GAP_TYPES

# Safety bound only — not a reasoning-depth rule.
_SAFETY_MAX_STEPS = 128
_SAFETY_MAX_PATHS = 256

TERMINATION_NO_UPSTREAM = "NO_UPSTREAM_REQUIREMENT"
TERMINATION_UNRESOLVED_PRODUCER = "UNRESOLVED_PRODUCER"
TERMINATION_CYCLE = "CYCLE_DETECTED"
TERMINATION_ALREADY_VISITED = "EVIDENCE_ALREADY_VISITED"
TERMINATION_SAFETY_BOUND = "SAFETY_BOUND_REACHED"
TERMINATION_NO_MATCHING_GAP = "NO_MATCHING_GAP"
TERMINATION_COMPLETE = "COMPLETE"

STEP_CONSUMER = "CONSUMER"
STEP_STATE = "STATE"
STEP_PRODUCER = "PRODUCER"


@dataclass
class ReferencedGap:
    gap_id: str
    gap_type: str
    consumer_behavior: Optional[str]
    producer_behavior: Optional[str]
    tick: Optional[int]
    predicate_key: Optional[str]
    on_failure_path: bool
    provenance: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "gap_id": self.gap_id,
            "gap_type": self.gap_type,
            "consumer_behavior": self.consumer_behavior,
            "producer_behavior": self.producer_behavior,
            "tick": self.tick,
            "predicate_key": self.predicate_key,
            "on_failure_path": self.on_failure_path,
            "provenance": dict(self.provenance),
        }


@dataclass
class ReferencedProducerConsumerRelation:
    consumer_id: str
    producer_id: Optional[str]
    predicate_key: Optional[str]
    gap_id: Optional[str]
    tick: Optional[int]
    on_failure_path: bool
    structural_context: Dict[str, Any] = field(default_factory=dict)
    provenance: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "consumer_id": self.consumer_id,
            "producer_id": self.producer_id,
            "predicate_key": self.predicate_key,
            "gap_id": self.gap_id,
            "tick": self.tick,
            "on_failure_path": self.on_failure_path,
            "structural_context": dict(self.structural_context),
            "provenance": dict(self.provenance),
        }


@dataclass
class DependencyStep:
    step_kind: str
    behavior_id: Optional[str] = None
    predicate_key: Optional[str] = None
    gap_id: Optional[str] = None
    tick: Optional[int] = None
    execution: Dict[str, Any] = field(default_factory=dict)
    structural_context: Dict[str, Any] = field(default_factory=dict)
    provenance: Dict[str, Any] = field(default_factory=dict)
    participation: Optional[str] = None
    reachability: Optional[str] = None
    control_context: Dict[str, Any] = field(default_factory=dict)
    temporal_context: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        out = {
            "step_kind": self.step_kind,
            "behavior_id": self.behavior_id,
            "predicate_key": self.predicate_key,
            "gap_id": self.gap_id,
            "tick": self.tick,
            "execution": dict(self.execution),
            "structural_context": dict(self.structural_context),
            "provenance": dict(self.provenance),
        }
        if self.participation is not None:
            out["participation"] = self.participation
        if self.reachability is not None:
            out["reachability"] = self.reachability
        if self.control_context:
            out["control_context"] = dict(self.control_context)
        if self.temporal_context:
            out["temporal_context"] = dict(self.temporal_context)
        return out


@dataclass
class DependencyPath:
    path_id: str
    steps: List[DependencyStep] = field(default_factory=list)
    originating_gap_id: Optional[str] = None
    termination_reason: str = TERMINATION_COMPLETE
    provenance: Dict[str, Any] = field(default_factory=dict)
    truncated: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "path_id": self.path_id,
            "steps": [s.to_dict() for s in self.steps],
            "originating_gap_id": self.originating_gap_id,
            "termination_reason": self.termination_reason,
            "provenance": dict(self.provenance),
            "truncated": self.truncated,
        }

    def behavior_chain(self) -> Tuple[str, ...]:
        out: List[str] = []
        for step in self.steps:
            if step.behavior_id and step.step_kind in (STEP_CONSUMER, STEP_PRODUCER):
                if not out or out[-1] != step.behavior_id:
                    out.append(step.behavior_id)
        return tuple(out)


@dataclass
class FailureDirectedDependencyTrace:
    failure_anchor: Optional[str]
    failure_tick: Optional[int]
    execution_path: List[str] = field(default_factory=list)
    paths: List[DependencyPath] = field(default_factory=list)
    referenced_gaps: List[ReferencedGap] = field(default_factory=list)
    referenced_relations: List[ReferencedProducerConsumerRelation] = field(
        default_factory=list
    )
    violations: List[DependencyViolation] = field(default_factory=list)
    truncated: bool = False
    complete: bool = True
    metrics: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "failure_anchor": self.failure_anchor,
            "failure_tick": self.failure_tick,
            "execution_path": list(self.execution_path),
            "paths": [p.to_dict() for p in self.paths],
            "referenced_gaps": [g.to_dict() for g in self.referenced_gaps],
            "referenced_relations": [r.to_dict() for r in self.referenced_relations],
            "violations": [v.to_dict() for v in self.violations],
            "truncated": self.truncated,
            "complete": self.complete,
            "metrics": dict(self.metrics),
            "phase": "V2_PHASE4",
            "note": (
                "Observational failure-directed sidecar with dependency violations. "
                "Not consumed by RequirementGraphBuilder or downstream diagnosis."
            ),
        }


class _GapEvidenceIndex:
    """Index over existing CausalGapAnalysis — not a competing producer index."""

    def __init__(self, gap_analysis: CausalGapAnalysis) -> None:
        self._by_consumer_pred: Dict[Tuple[str, str], List[CausalGap]] = defaultdict(list)
        self._by_consumer: Dict[str, List[CausalGap]] = defaultdict(list)
        self._by_id: Dict[str, CausalGap] = {}
        for gap in gap_analysis.gaps or []:
            self._by_id[gap.gap_id] = gap
            consumer = gap.consumer_behavior
            if consumer:
                self._by_consumer[consumer].append(gap)
            pred = gap.state_predicate.key if gap.state_predicate else None
            if consumer and pred:
                self._by_consumer_pred[(consumer, pred)].append(gap)

    def gap(self, gap_id: str) -> Optional[CausalGap]:
        return self._by_id.get(gap_id)

    def gaps_for(self, consumer: str, pred_key: str) -> List[CausalGap]:
        return list(self._by_consumer_pred.get((consumer, pred_key), []))

    def requirement_gaps_for_consumer(self, consumer: str) -> List[CausalGap]:
        return [
            g
            for g in self._by_consumer.get(consumer, [])
            if g.gap_type in _SEED_GAP_TYPES
        ]


def _infer_failure_tick(
    tick_records: Sequence[TickRecord], failure_anchor: Optional[str]
) -> Optional[int]:
    if not failure_anchor:
        return None
    last: Optional[int] = None
    for rec in tick_records:
        status = get_node_status(rec, failure_anchor)
        if status == "FAILURE":
            last = int(rec.tick)
    return last


def _execution_map(tick_records: Sequence[TickRecord]) -> Dict[str, List[Tuple[int, str]]]:
    events: Dict[str, List[Tuple[int, str]]] = defaultdict(list)
    for rec in tick_records:
        for ev in rec.node_events or []:
            events[ev.node_name].append((int(rec.tick), ev.status))
    return dict(events)


def _ancestor_chain(
    structure_map: Mapping[str, FailureNode], node_name: Optional[str]
) -> List[str]:
    if not node_name:
        return []
    chain: List[str] = []
    seen: Set[str] = set()
    cur: Optional[str] = node_name
    while cur and cur not in seen:
        seen.add(cur)
        chain.append(cur)
        node = structure_map.get(cur)
        cur = node.parent_name if node else None
    chain.reverse()
    return chain


def _structural_context(
    structure_map: Mapping[str, FailureNode], node_name: Optional[str]
) -> Dict[str, Any]:
    if not node_name:
        return {}
    node = structure_map.get(node_name)
    if node is None:
        return {"node_name": node_name, "known_in_structure_map": False}
    return {
        "node_name": node_name,
        "known_in_structure_map": True,
        "node_type": node.node_type,
        "parent_name": node.parent_name,
        "parent_type": node.parent_type,
        "child_index": node.child_index,
        "depth": node.depth,
        "provenance": {"source": PROVENANCE_STRUCTURE_MAP, "node_name": node_name},
    }


def _execution_path_nodes(
    tick_records: Sequence[TickRecord],
    structure_map: Mapping[str, FailureNode],
    failure_anchor: Optional[str],
    failure_tick: Optional[int],
) -> List[str]:
    anchor_chain = _ancestor_chain(structure_map, failure_anchor)
    path_set = set(anchor_chain)
    if not path_set:
        return []
    ordered: List[str] = []
    seen: Set[str] = set()
    max_tick = failure_tick if failure_tick is not None else 10**9
    for rec in sorted(tick_records, key=lambda r: int(r.tick)):
        if int(rec.tick) > max_tick:
            break
        for event in rec.node_events or []:
            name = event.node_name
            if name in path_set and name not in seen:
                seen.add(name)
                ordered.append(name)
    if failure_anchor and failure_anchor in path_set and failure_anchor not in seen:
        ordered.append(failure_anchor)
    if not ordered:
        return anchor_chain
    tail = [n for n in anchor_chain if n not in seen]
    return ordered + tail


def _execution_evidence(
    behavior_id: Optional[str],
    *,
    exec_map: Mapping[str, Sequence[Tuple[int, str]]],
    tick: Optional[int],
    state_view: ExecutionStateView,
    pred_key: Optional[str],
) -> Dict[str, Any]:
    if not behavior_id:
        return {"known": False}
    events = list(exec_map.get(behavior_id) or [])
    executed = bool(events)
    status: Optional[str] = None
    exec_tick: Optional[int] = None
    if tick is not None:
        for t, st in events:
            if t == tick:
                status = st
                exec_tick = t
                break
    if status is None and events:
        exec_tick, status = events[-1]
    state_value: Any = None
    state_available = False
    if pred_key is not None and tick is not None:
        state_available = state_view.exists(pred_key, tick)
        if state_available:
            state_value = state_view.value(pred_key, tick)
    return {
        "known": True,
        "executed": executed,
        "status": status,
        "execution_tick": exec_tick,
        "state_predicate": pred_key,
        "state_available": state_available if pred_key else None,
        "state_value": state_value if pred_key and state_available else None,
        "provenance": {"source": PROVENANCE_TICK_RECORD, "behavior_id": behavior_id},
    }


def _extract_producer_candidates(gap: CausalGap) -> List[Tuple[str, Dict[str, Any]]]:
    producers: List[Tuple[str, Dict[str, Any]]] = []
    seen: Set[str] = set()

    def add(name: Optional[str], prov: Dict[str, Any]) -> None:
        if not name or name in seen:
            return
        seen.add(str(name))
        producers.append((str(name), prov))

    if gap.producer_behavior:
        add(
            gap.producer_behavior,
            {"source": PROVENANCE_GAP, "field": "producer_behavior", "gap_id": gap.gap_id},
        )
    for name in gap.producer_candidates or []:
        add(
            name,
            {"source": PROVENANCE_GAP, "field": "producer_candidates", "gap_id": gap.gap_id},
        )
    for rec in gap.evidence.get("producer_candidate_records") or []:
        add(
            rec.get("behavior"),
            {
                "source": PROVENANCE_GAP_EVIDENCE,
                "field": "producer_candidate_records",
                "gap_id": gap.gap_id,
            },
        )
    producers.sort(key=lambda row: row[0])
    return producers


def _steps_for_hop(
    gap: CausalGap,
    producer_id: str,
    producer_prov: Dict[str, Any],
    *,
    structure_map: Mapping[str, FailureNode],
    exec_map: Mapping[str, Sequence[Tuple[int, str]]],
    state_view: ExecutionStateView,
) -> List[DependencyStep]:
    consumer = gap.consumer_behavior or ""
    pred_key = gap.state_predicate.key if gap.state_predicate else None
    tick = gap.tick
    return [
        DependencyStep(
            step_kind=STEP_CONSUMER,
            behavior_id=consumer,
            predicate_key=pred_key,
            gap_id=gap.gap_id,
            tick=tick,
            execution=_execution_evidence(
                consumer, exec_map=exec_map, tick=tick, state_view=state_view, pred_key=None
            ),
            structural_context=_structural_context(structure_map, consumer),
            provenance={"source": PROVENANCE_GAP, "gap_id": gap.gap_id, "role": "consumer"},
        ),
        DependencyStep(
            step_kind=STEP_STATE,
            behavior_id=None,
            predicate_key=pred_key,
            gap_id=gap.gap_id,
            tick=tick,
            execution=_execution_evidence(
                consumer, exec_map=exec_map, tick=tick, state_view=state_view, pred_key=pred_key
            ),
            structural_context={},
            provenance={"source": PROVENANCE_GAP, "gap_id": gap.gap_id, "role": "state_predicate"},
        ),
        DependencyStep(
            step_kind=STEP_PRODUCER,
            behavior_id=producer_id,
            predicate_key=pred_key,
            gap_id=gap.gap_id,
            tick=tick,
            execution=_execution_evidence(
                producer_id, exec_map=exec_map, tick=tick, state_view=state_view, pred_key=None
            ),
            structural_context=_structural_context(structure_map, producer_id),
            provenance=dict(producer_prov),
        ),
    ]


class _PathTraverser:
    """Multi-hop backward traversal over indexed gap + contract evidence."""

    def __init__(
        self,
        *,
        gap_index: _GapEvidenceIndex,
        contracts_by_id: Mapping[str, BehaviorContract],
        structure_map: Mapping[str, FailureNode],
        exec_map: Mapping[str, Sequence[Tuple[int, str]]],
        state_view: ExecutionStateView,
    ) -> None:
        self.gap_index = gap_index
        self.contracts_by_id = contracts_by_id
        self.structure_map = structure_map
        self.exec_map = exec_map
        self.state_view = state_view
        self._path_counter = 0
        self._truncated_global = False

    def _next_path_id(self) -> str:
        self._path_counter += 1
        return f"path_{self._path_counter:04d}"

    def _make_path(
        self,
        steps: List[DependencyStep],
        *,
        originating_gap_id: Optional[str],
        termination_reason: str,
        truncated: bool = False,
        provenance: Optional[Dict[str, Any]] = None,
    ) -> DependencyPath:
        return DependencyPath(
            path_id=self._next_path_id(),
            steps=list(steps),
            originating_gap_id=originating_gap_id,
            termination_reason=termination_reason,
            provenance=dict(provenance or {}),
            truncated=truncated,
        )

    def expand_from_gap(
        self,
        gap: CausalGap,
        *,
        prefix_steps: Optional[List[DependencyStep]] = None,
        expanded_gaps: Optional[Set[str]] = None,
        behaviors_in_path: Optional[Tuple[str, ...]] = None,
        originating_gap_id: Optional[str] = None,
    ) -> List[DependencyPath]:
        prefix_steps = list(prefix_steps or [])
        expanded_gaps = set(expanded_gaps or set())
        behaviors_in_path = tuple(behaviors_in_path or ())
        originating_gap_id = originating_gap_id or gap.gap_id

        if len(prefix_steps) >= _SAFETY_MAX_STEPS:
            self._truncated_global = True
            return [
                self._make_path(
                    prefix_steps,
                    originating_gap_id=originating_gap_id,
                    termination_reason=TERMINATION_SAFETY_BOUND,
                    truncated=True,
                )
            ]

        if gap.gap_id in expanded_gaps:
            return [
                self._make_path(
                    prefix_steps,
                    originating_gap_id=originating_gap_id,
                    termination_reason=TERMINATION_ALREADY_VISITED,
                )
            ]

        producers = _extract_producer_candidates(gap)
        if not producers:
            hop_steps = prefix_steps + _steps_for_hop(
                gap,
                producer_id="",
                producer_prov={"source": PROVENANCE_GAP, "gap_id": gap.gap_id, "unresolved": True},
                structure_map=self.structure_map,
                exec_map=self.exec_map,
                state_view=self.state_view,
            )[:2]
            return [
                self._make_path(
                    hop_steps,
                    originating_gap_id=originating_gap_id,
                    termination_reason=TERMINATION_UNRESOLVED_PRODUCER,
                    provenance={"source": PROVENANCE_GAP, "gap_id": gap.gap_id},
                )
            ]

        paths: List[DependencyPath] = []
        for producer_id, producer_prov in producers:
            hop_steps = prefix_steps + _steps_for_hop(
                gap,
                producer_id,
                producer_prov,
                structure_map=self.structure_map,
                exec_map=self.exec_map,
                state_view=self.state_view,
            )
            if producer_id in behaviors_in_path:
                paths.append(
                    self._make_path(
                        hop_steps,
                        originating_gap_id=originating_gap_id,
                        termination_reason=TERMINATION_CYCLE,
                        provenance={"source": PROVENANCE_GAP, "gap_id": gap.gap_id},
                    )
                )
                continue

            contract = self.contracts_by_id.get(producer_id)
            requires = list(contract.requires) if contract else []
            if not requires:
                paths.append(
                    self._make_path(
                        hop_steps,
                        originating_gap_id=originating_gap_id,
                        termination_reason=TERMINATION_NO_UPSTREAM,
                        provenance={"source": PROVENANCE_BEHAVIOR_CONTRACT, "behavior_id": producer_id},
                    )
                )
                continue

            chain = list(behaviors_in_path)
            if gap.consumer_behavior and gap.consumer_behavior not in chain:
                chain.append(gap.consumer_behavior)
            if producer_id not in chain:
                chain.append(producer_id)
            new_behaviors = tuple(chain)
            new_expanded = expanded_gaps | {gap.gap_id}
            req_sorted = sorted(requires, key=lambda p: p.key)

            for req in req_sorted:
                upstream_gaps = self.gap_index.gaps_for(producer_id, req.key)
                if not upstream_gaps:
                    req_step = DependencyStep(
                        step_kind=STEP_STATE,
                        behavior_id=producer_id,
                        predicate_key=req.key,
                        gap_id=None,
                        tick=gap.tick,
                        execution=_execution_evidence(
                            producer_id,
                            exec_map=self.exec_map,
                            tick=gap.tick,
                            state_view=self.state_view,
                            pred_key=req.key,
                        ),
                        structural_context=_structural_context(self.structure_map, producer_id),
                        provenance={
                            "source": PROVENANCE_BEHAVIOR_CONTRACT,
                            "behavior_id": producer_id,
                            "field": "requires",
                        },
                    )
                    paths.append(
                        self._make_path(
                            hop_steps + [req_step],
                            originating_gap_id=originating_gap_id,
                            termination_reason=TERMINATION_NO_MATCHING_GAP,
                            provenance={
                                "source": PROVENANCE_BEHAVIOR_CONTRACT,
                                "behavior_id": producer_id,
                                "predicate_key": req.key,
                            },
                        )
                    )
                    continue

                for upstream_gap in sorted(upstream_gaps, key=lambda g: g.gap_id):
                    if (
                        upstream_gap.consumer_behavior
                        and upstream_gap.consumer_behavior != producer_id
                        and upstream_gap.consumer_behavior in behaviors_in_path
                    ):
                        paths.append(
                            self._make_path(
                                hop_steps,
                                originating_gap_id=originating_gap_id,
                                termination_reason=TERMINATION_CYCLE,
                                provenance={
                                    "source": PROVENANCE_GAP,
                                    "gap_id": upstream_gap.gap_id,
                                    "note": "consumer_already_on_path",
                                },
                            )
                        )
                        continue
                    paths.extend(
                        self.expand_from_gap(
                            upstream_gap,
                            prefix_steps=hop_steps,
                            expanded_gaps=new_expanded,
                            behaviors_in_path=new_behaviors,
                            originating_gap_id=originating_gap_id,
                        )
                    )
        return paths


def _collect_referenced_from_paths(
    paths: Sequence[DependencyPath],
    *,
    path_set: Set[str],
    structure_map: Mapping[str, FailureNode],
    gap_index: _GapEvidenceIndex,
) -> Tuple[List[ReferencedGap], List[ReferencedProducerConsumerRelation]]:
    gap_ids: Set[str] = set()
    referenced_gaps: List[ReferencedGap] = []
    referenced_relations: List[ReferencedProducerConsumerRelation] = []
    relation_seen: Set[Tuple[str, str, str, str]] = set()

    for path in paths:
        consumer: Optional[str] = None
        producer: Optional[str] = None
        pred_key: Optional[str] = None
        gap_id: Optional[str] = None
        tick: Optional[int] = None
        for step in path.steps:
            if step.gap_id:
                gap_ids.add(step.gap_id)
            if step.step_kind == STEP_CONSUMER:
                consumer = step.behavior_id
                pred_key = step.predicate_key
                gap_id = step.gap_id
                tick = step.tick
            elif step.step_kind == STEP_PRODUCER:
                producer = step.behavior_id
                if consumer and producer:
                    key = (consumer, producer, pred_key or "", gap_id or "")
                    if key not in relation_seen:
                        relation_seen.add(key)
                        referenced_relations.append(
                            ReferencedProducerConsumerRelation(
                                consumer_id=consumer,
                                producer_id=producer,
                                predicate_key=pred_key,
                                gap_id=gap_id,
                                tick=tick,
                                on_failure_path=_on_failure_path(consumer, path_set)
                                or _on_failure_path(producer, path_set),
                                structural_context=_structural_context(structure_map, consumer),
                                provenance=dict(step.provenance),
                            )
                        )
                consumer = None
                producer = None

    for gap_id in sorted(gap_ids):
        gap = gap_index.gap(gap_id)
        if gap is None:
            continue
        consumer = gap.consumer_behavior
        referenced_gaps.append(
            ReferencedGap(
                gap_id=gap.gap_id,
                gap_type=gap.gap_type,
                consumer_behavior=consumer,
                producer_behavior=gap.producer_behavior,
                tick=gap.tick,
                predicate_key=gap.state_predicate.key if gap.state_predicate else None,
                on_failure_path=_on_failure_path(consumer, path_set)
                or _on_failure_path(gap.producer_behavior, path_set),
                provenance={"source": PROVENANCE_GAP, "gap_id": gap.gap_id},
            )
        )
    referenced_gaps.sort(key=lambda g: (g.gap_id, g.tick or -1))
    referenced_relations.sort(
        key=lambda r: (r.gap_id or "", r.consumer_id, r.producer_id or "")
    )
    return referenced_gaps, referenced_relations


def _on_failure_path(node_name: Optional[str], path_set: Set[str]) -> bool:
    return bool(node_name and node_name in path_set)


def _compute_metrics(
    paths: Sequence[DependencyPath],
    *,
    failure_anchor: Optional[str],
    execution_path: Sequence[str],
    gap_analysis: CausalGapAnalysis,
    truncated: bool,
    referenced_gaps: Sequence[ReferencedGap],
    referenced_relations: Sequence[ReferencedProducerConsumerRelation],
    control_enriched: int = 0,
) -> Dict[str, Any]:
    behaviors: Set[str] = set()
    states: Set[str] = set()
    depths: List[int] = []
    branches = 0
    unresolved = 0
    truncated_paths = 0

    for path in paths:
        if path.termination_reason == TERMINATION_UNRESOLVED_PRODUCER:
            unresolved += 1
        if path.truncated:
            truncated_paths += 1
        chain = path.behavior_chain()
        if chain:
            depths.append(len(chain))
        for step in path.steps:
            if step.behavior_id:
                behaviors.add(step.behavior_id)
            if step.predicate_key:
                states.add(step.predicate_key)

    seed_gaps = 0
    if failure_anchor:
        seed_gaps = len(
            [
                g
                for g in gap_analysis.gaps or []
                if g.consumer_behavior == failure_anchor
                and g.gap_type in _SEED_GAP_TYPES
            ]
        )

    return {
        "failure_root_count": seed_gaps or (1 if failure_anchor else 0),
        "dependency_path_count": len(paths),
        "max_path_depth": max(depths) if depths else 0,
        "unique_behaviors_visited": len(behaviors),
        "unique_states_visited": len(states),
        "branch_count": max(0, len(paths) - seed_gaps) if paths else 0,
        "unresolved_producer_paths": unresolved,
        "truncated_path_count": truncated_paths,
        "referenced_gap_count": len(referenced_gaps),
        "referenced_relation_count": len(referenced_relations),
        "execution_path_length": len(execution_path),
        "failure_anchor_set": failure_anchor is not None,
        "gap_analysis_available": gap_analysis.analysis_available,
        "total_gaps_in_analysis": len(gap_analysis.gaps or []),
        "truncated": truncated,
        "control_enriched_steps": control_enriched,
    }


class FailureDirectedDependencyTracer:
    """Failure-anchored multi-hop dependency trace over existing BTRACE evidence."""

    def trace(
        self,
        *,
        tick_records: Sequence[TickRecord],
        structure_map: Mapping[str, FailureNode],
        contracts: Sequence[BehaviorContract],
        gap_analysis: CausalGapAnalysis,
        state_view: ExecutionStateView,
        failure_anchor: Optional[str] = None,
    ) -> FailureDirectedDependencyTrace:
        failure_tick = _infer_failure_tick(tick_records, failure_anchor)
        execution_path = _execution_path_nodes(
            tick_records, structure_map, failure_anchor, failure_tick
        )
        path_set = set(execution_path) | set(_ancestor_chain(structure_map, failure_anchor))
        exec_map = _execution_map(tick_records)
        gap_index = _GapEvidenceIndex(gap_analysis)
        contracts_by_id = {c.behavior_id: c for c in contracts}

        traverser = _PathTraverser(
            gap_index=gap_index,
            contracts_by_id=contracts_by_id,
            structure_map=structure_map,
            exec_map=exec_map,
            state_view=state_view,
        )

        seed_gaps: List[CausalGap] = []
        if failure_anchor:
            seed_gaps = gap_index.requirement_gaps_for_consumer(failure_anchor)
        if not seed_gaps and failure_anchor:
            seed_gaps = [
                g
                for g in gap_analysis.gaps or []
                if g.gap_type in _SEED_GAP_TYPES
                and _on_failure_path(g.consumer_behavior, path_set)
            ]

        all_paths: List[DependencyPath] = []
        for seed in sorted(seed_gaps, key=lambda g: (g.gap_id, g.tick or -1)):
            if len(all_paths) >= _SAFETY_MAX_PATHS:
                traverser._truncated_global = True
                break
            expanded = traverser.expand_from_gap(seed)
            all_paths.extend(expanded)
            if len(all_paths) >= _SAFETY_MAX_PATHS:
                traverser._truncated_global = True
                all_paths = all_paths[:_SAFETY_MAX_PATHS]
                break

        all_paths.sort(key=lambda p: (p.path_id, p.originating_gap_id or "", p.termination_reason))

        control_enriched = enrich_paths_with_control_context(
            all_paths,
            tick_records=tick_records,
            structure_map=structure_map,
            exec_map=exec_map,
            failure_tick=failure_tick,
        )

        referenced_gaps, referenced_relations = _collect_referenced_from_paths(
            all_paths,
            path_set=path_set,
            structure_map=structure_map,
            gap_index=gap_index,
        )

        truncated = traverser._truncated_global
        violations, violation_metrics = extract_dependency_violations(
            paths=all_paths,
            failure_anchor=failure_anchor,
            gap_analysis=gap_analysis,
            contracts=contracts or [],
        )
        metrics = _compute_metrics(
            all_paths,
            failure_anchor=failure_anchor,
            execution_path=execution_path,
            gap_analysis=gap_analysis,
            truncated=truncated,
            referenced_gaps=referenced_gaps,
            referenced_relations=referenced_relations,
            control_enriched=control_enriched,
        )
        metrics.update(violation_metrics)

        return FailureDirectedDependencyTrace(
            failure_anchor=failure_anchor,
            failure_tick=failure_tick,
            execution_path=execution_path,
            paths=all_paths,
            referenced_gaps=referenced_gaps,
            referenced_relations=referenced_relations,
            violations=violations,
            truncated=truncated,
            complete=not truncated,
            metrics=metrics,
        )
