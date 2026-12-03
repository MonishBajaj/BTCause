"""Failure-directed dependency violation extraction (V2 Phase 4).

Interprets combinations of existing causal gaps, Phase 2 dependency paths, and
Phase 3 participation/reachability evidence. Does not confirm causes or feed
Steps 10–16.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from btrace.shared.behavior_contract import BehaviorContract
from btrace.shared.causal_gap import (
    GAP_EXPECTED_EFFECT_MISSING,
    GAP_MISSING_OBSERVATION,
    GAP_PRODUCER_EXECUTED_NO_EFFECT,
    GAP_PRODUCER_NOT_EXECUTED,
    GAP_UNESTABLISHED_REQUIRED_STATE,
    GAP_UNSATISFIED_REQUIREMENT,
    CausalGap,
    CausalGapAnalysis,
)
from btrace.shared.execution_path_control import (
    PARTICIPATION_EXECUTED,
    PARTICIPATION_NOT_EXECUTED,
    PARTICIPATION_UNKNOWN,
    PRECEDENCE_CONSUMER_FIRST,
    REACHABILITY_BLOCKED,
    REACHABILITY_UNKNOWN,
)

VIOLATION_REQUIRED_STATE_NOT_ESTABLISHED = "REQUIRED_STATE_NOT_ESTABLISHED"
VIOLATION_PRODUCER_DID_NOT_PARTICIPATE = "PRODUCER_DID_NOT_PARTICIPATE"
VIOLATION_PRODUCER_EFFECT_NOT_REALIZED = "PRODUCER_EFFECT_NOT_REALIZED"
VIOLATION_PRECEDENCE = "PRECEDENCE_VIOLATION"
VIOLATION_CONTROL_PATH = "CONTROL_PATH_PARTICIPATION_VIOLATION"

PROVENANCE_CAUSAL_GAP = "causal_gap"
PROVENANCE_BEHAVIOR_CONTRACT = "behavior_contract"
PROVENANCE_PHASE3_PARTICIPATION = "phase3_participation"
PROVENANCE_PHASE3_REACHABILITY = "phase3_reachability"
PROVENANCE_PHASE3_TEMPORAL = "phase3_temporal_context"

_STATE_GAP_TYPES = frozenset(
    {
        GAP_UNSATISFIED_REQUIREMENT,
        GAP_UNESTABLISHED_REQUIRED_STATE,
        GAP_MISSING_OBSERVATION,
    }
)
_EFFECT_GAP_TYPES = frozenset(
    {
        GAP_PRODUCER_EXECUTED_NO_EFFECT,
        GAP_EXPECTED_EFFECT_MISSING,
    }
)


@dataclass
class DependencyViolation:
    violation_id: str
    violation_type: str
    failure_anchor: Optional[str]
    dependency_path_id: str
    expected_relation: Dict[str, Any]
    observed_relation: Dict[str, Any]
    involved_behaviors: List[str] = field(default_factory=list)
    involved_state: Optional[str] = None
    evidence_complete: bool = True
    provenance: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "violation_id": self.violation_id,
            "violation_type": self.violation_type,
            "failure_anchor": self.failure_anchor,
            "dependency_path_id": self.dependency_path_id,
            "expected_relation": dict(self.expected_relation),
            "observed_relation": dict(self.observed_relation),
            "involved_behaviors": list(self.involved_behaviors),
            "involved_state": self.involved_state,
            "evidence_complete": self.evidence_complete,
            "provenance": dict(self.provenance),
        }


def _violation_id(
    violation_type: str,
    consumer: Optional[str],
    producer: Optional[str],
    state_key: Optional[str],
    tick: Optional[int],
) -> str:
    return (
        f"{violation_type}:"
        f"{consumer or ''}:"
        f"{producer or ''}:"
        f"{state_key or ''}:"
        f"{tick if tick is not None else 'na'}"
    )


def _semantic_key(
    violation_type: str,
    consumer: Optional[str],
    producer: Optional[str],
    state_key: Optional[str],
    tick: Optional[int],
) -> Tuple[str, str, str, str, str]:
    return (
        violation_type,
        consumer or "",
        producer or "",
        state_key or "",
        str(tick if tick is not None else ""),
    )


def _contract_expectation(
    consumer: Optional[str],
    producer: Optional[str],
    state_key: Optional[str],
    contracts_by_id: Mapping[str, BehaviorContract],
) -> Dict[str, Any]:
    out: Dict[str, Any] = {"state_key": state_key}
    if consumer and consumer in contracts_by_id:
        reqs = [p.key for p in contracts_by_id[consumer].requires if p.key == state_key]
        if reqs:
            out["consumer_requires"] = True
            out["source"] = PROVENANCE_BEHAVIOR_CONTRACT
            out["behavior_id"] = consumer
    if producer and producer in contracts_by_id:
        provides = [
            e.key
            for e in contracts_by_id[producer].provides
            if e.key == state_key
        ]
        if provides:
            out["producer_provides"] = True
            out.setdefault("source", PROVENANCE_BEHAVIOR_CONTRACT)
            out["producer_id"] = producer
    if "source" not in out and state_key:
        out["source"] = PROVENANCE_CAUSAL_GAP
    return out


def _gap_observed(gap: Optional[CausalGap]) -> Dict[str, Any]:
    if gap is None:
        return {"source": PROVENANCE_CAUSAL_GAP, "available": False}
    return {
        "source": PROVENANCE_CAUSAL_GAP,
        "gap_id": gap.gap_id,
        "gap_type": gap.gap_type,
        "observed": gap.observed,
        "observed_available": gap.observed_available,
        "status": gap.status,
        "tick": gap.tick,
    }


def _hops_from_path(path: Any) -> List[Dict[str, Any]]:
    hops: List[Dict[str, Any]] = []
    consumer_step = None
    state_key = None
    for step in path.steps:
        if step.step_kind == "CONSUMER":
            consumer_step = step
            state_key = step.predicate_key
        elif step.step_kind == "STATE":
            state_key = step.predicate_key or state_key
        elif step.step_kind == "PRODUCER":
            hops.append(
                {
                    "consumer_step": consumer_step,
                    "producer_step": step,
                    "state_key": state_key or step.predicate_key,
                    "gap_id": step.gap_id or (consumer_step.gap_id if consumer_step else None),
                }
            )
            consumer_step = None
            state_key = None
    return hops


def _find_effect_gap(
    gap_analysis: CausalGapAnalysis,
    *,
    consumer: Optional[str],
    producer: Optional[str],
    state_key: Optional[str],
) -> Optional[CausalGap]:
    for gap in gap_analysis.gaps or []:
        if gap.gap_type not in _EFFECT_GAP_TYPES:
            continue
        pred_key = gap.state_predicate.key if gap.state_predicate else None
        if gap.consumer_behavior is not None and gap.consumer_behavior != consumer:
            continue
        if gap.producer_behavior is not None and gap.producer_behavior != producer:
            continue
        if state_key and pred_key and pred_key != state_key:
            continue
        return gap
    return None


def _violations_for_hop(
    hop: Mapping[str, Any],
    *,
    path_id: str,
    failure_anchor: Optional[str],
    gap_by_id: Mapping[str, CausalGap],
    gap_analysis: CausalGapAnalysis,
    contracts_by_id: Mapping[str, BehaviorContract],
) -> List[DependencyViolation]:
    consumer_step = hop.get("consumer_step")
    producer_step = hop.get("producer_step")
    if consumer_step is None or producer_step is None:
        return []

    consumer = consumer_step.behavior_id
    producer = producer_step.behavior_id
    state_key = hop.get("state_key")
    gap_id = hop.get("gap_id")
    gap = gap_by_id.get(str(gap_id)) if gap_id else None
    tick = consumer_step.tick if consumer_step else producer_step.tick
    ref_prov = {"reference_tick": tick}

    violations: List[DependencyViolation] = []
    expected_base = _contract_expectation(consumer, producer, state_key, contracts_by_id)
    observed_gap = _gap_observed(gap)

    effect_gap = gap if gap is not None and gap.gap_type in _EFFECT_GAP_TYPES else None
    if effect_gap is None and producer_step.participation == PARTICIPATION_EXECUTED:
        effect_gap = _find_effect_gap(
            gap_analysis,
            consumer=consumer,
            producer=producer,
            state_key=state_key,
        )

    if gap is not None and gap.gap_type in _STATE_GAP_TYPES:
        complete = bool(gap.observed_available or gap.gap_type != GAP_MISSING_OBSERVATION)
        violations.append(
            DependencyViolation(
                violation_id=_violation_id(
                    VIOLATION_REQUIRED_STATE_NOT_ESTABLISHED,
                    consumer,
                    producer,
                    state_key,
                    tick,
                ),
                violation_type=VIOLATION_REQUIRED_STATE_NOT_ESTABLISHED,
                failure_anchor=failure_anchor,
                dependency_path_id=path_id,
                expected_relation={
                    **expected_base,
                    "relation": "consumer_requires_state",
                    "expected": gap.expected,
                },
                observed_relation=observed_gap,
                involved_behaviors=[b for b in [consumer, producer] if b],
                involved_state=state_key,
                evidence_complete=complete,
                provenance={
                    **ref_prov,
                    "referenced_gap_id": gap.gap_id,
                    "referenced_gap_type": gap.gap_type,
                    "source": PROVENANCE_CAUSAL_GAP,
                },
            )
        )

    if gap is not None and gap.gap_type == GAP_PRODUCER_NOT_EXECUTED:
        participation = producer_step.participation or PARTICIPATION_NOT_EXECUTED
        reachability = producer_step.reachability or REACHABILITY_UNKNOWN
        violations.append(
            DependencyViolation(
                violation_id=_violation_id(
                    VIOLATION_PRODUCER_DID_NOT_PARTICIPATE,
                    consumer,
                    producer,
                    state_key,
                    tick,
                ),
                violation_type=VIOLATION_PRODUCER_DID_NOT_PARTICIPATE,
                failure_anchor=failure_anchor,
                dependency_path_id=path_id,
                expected_relation={
                    **_contract_expectation(consumer, producer, state_key, contracts_by_id),
                    "relation": "producer_participates_to_establish_state",
                },
                observed_relation={
                    **observed_gap,
                    "participation": participation,
                    "reachability": reachability,
                    "source": PROVENANCE_PHASE3_PARTICIPATION,
                },
                involved_behaviors=[b for b in [consumer, producer] if b],
                involved_state=state_key,
                evidence_complete=participation != PARTICIPATION_UNKNOWN,
                provenance={
                    **ref_prov,
                    "referenced_gap_id": gap.gap_id,
                    "referenced_gap_type": gap.gap_type,
                    "source": PROVENANCE_CAUSAL_GAP,
                },
            )
        )
    elif (
        producer_step.participation == PARTICIPATION_NOT_EXECUTED
        and gap is not None
        and gap.gap_type not in _EFFECT_GAP_TYPES
        and gap.gap_type != GAP_PRODUCER_NOT_EXECUTED
    ):
        violations.append(
            DependencyViolation(
                violation_id=_violation_id(
                    VIOLATION_PRODUCER_DID_NOT_PARTICIPATE,
                    consumer,
                    producer,
                    state_key,
                    tick,
                ),
                violation_type=VIOLATION_PRODUCER_DID_NOT_PARTICIPATE,
                failure_anchor=failure_anchor,
                dependency_path_id=path_id,
                expected_relation={
                    **_contract_expectation(consumer, producer, state_key, contracts_by_id),
                    "relation": "producer_participates_to_establish_state",
                },
                observed_relation={
                    "participation": producer_step.participation,
                    "reachability": producer_step.reachability,
                    "source": PROVENANCE_PHASE3_PARTICIPATION,
                },
                involved_behaviors=[b for b in [consumer, producer] if b],
                involved_state=state_key,
                evidence_complete=producer_step.participation != PARTICIPATION_UNKNOWN,
                provenance={**ref_prov, "source": PROVENANCE_PHASE3_PARTICIPATION},
            )
        )

    if effect_gap is not None:
        violations.append(
            DependencyViolation(
                violation_id=_violation_id(
                    VIOLATION_PRODUCER_EFFECT_NOT_REALIZED,
                    consumer,
                    producer,
                    state_key,
                    tick,
                ),
                violation_type=VIOLATION_PRODUCER_EFFECT_NOT_REALIZED,
                failure_anchor=failure_anchor,
                dependency_path_id=path_id,
                expected_relation={
                    **_contract_expectation(consumer, producer, state_key, contracts_by_id),
                    "relation": "producer_execution_establishes_state",
                },
                observed_relation={
                    **_gap_observed(effect_gap),
                    "participation": producer_step.participation,
                },
                involved_behaviors=[b for b in [consumer, producer] if b],
                involved_state=state_key,
                evidence_complete=bool(effect_gap.observed_available),
                provenance={
                    **ref_prov,
                    "referenced_gap_id": effect_gap.gap_id,
                    "referenced_gap_type": effect_gap.gap_type,
                    "source": PROVENANCE_CAUSAL_GAP,
                },
            )
        )

    if producer_step.reachability == REACHABILITY_BLOCKED:
        violations.append(
            DependencyViolation(
                violation_id=_violation_id(
                    VIOLATION_CONTROL_PATH,
                    consumer,
                    producer,
                    state_key,
                    tick,
                ),
                violation_type=VIOLATION_CONTROL_PATH,
                failure_anchor=failure_anchor,
                dependency_path_id=path_id,
                expected_relation={
                    **_contract_expectation(consumer, producer, state_key, contracts_by_id),
                    "relation": "producer_participates_on_observed_path",
                },
                observed_relation={
                    "participation": producer_step.participation,
                    "reachability": producer_step.reachability,
                    "control_context": dict(producer_step.control_context or {}),
                    "source": PROVENANCE_PHASE3_REACHABILITY,
                },
                involved_behaviors=[b for b in [consumer, producer] if b],
                involved_state=state_key,
                evidence_complete=True,
                provenance={
                    **ref_prov,
                    "source": PROVENANCE_PHASE3_REACHABILITY,
                    "control_context": dict(producer_step.control_context or {}),
                },
            )
        )

    temporal = dict(producer_step.temporal_context or {})
    precedence = temporal.get("observed_precedence")
    contract_exp = _contract_expectation(consumer, producer, state_key, contracts_by_id)
    if (
        precedence == PRECEDENCE_CONSUMER_FIRST
        and contract_exp.get("consumer_requires")
        and contract_exp.get("producer_provides")
    ):
        pt = temporal.get("producer_tick")
        ct = temporal.get("consumer_tick")
        complete = pt is not None and ct is not None
        violations.append(
            DependencyViolation(
                violation_id=_violation_id(
                    VIOLATION_PRECEDENCE,
                    consumer,
                    producer,
                    state_key,
                    tick,
                ),
                violation_type=VIOLATION_PRECEDENCE,
                failure_anchor=failure_anchor,
                dependency_path_id=path_id,
                expected_relation={
                    **contract_exp,
                    "relation": "producer_establishes_state_before_consumer_requires",
                    "source": PROVENANCE_BEHAVIOR_CONTRACT,
                },
                observed_relation={
                    "observed_precedence": precedence,
                    "producer_tick": pt,
                    "consumer_tick": ct,
                    "source": PROVENANCE_PHASE3_TEMPORAL,
                },
                involved_behaviors=[b for b in [consumer, producer] if b],
                involved_state=state_key,
                evidence_complete=complete,
                provenance={**ref_prov, "source": PROVENANCE_PHASE3_TEMPORAL, **temporal},
            )
        )

    return violations


def _merge_violations(raw: Sequence[DependencyViolation]) -> List[DependencyViolation]:
    merged: Dict[Tuple[str, str, str, str, str], DependencyViolation] = {}
    for v in raw:
        consumer = v.involved_behaviors[0] if v.involved_behaviors else ""
        producer = v.involved_behaviors[1] if len(v.involved_behaviors) > 1 else ""
        key = _semantic_key(
            v.violation_type,
            consumer,
            producer,
            v.involved_state,
            v.provenance.get("reference_tick"),
        )
        if key not in merged:
            merged[key] = DependencyViolation(
                violation_id=v.violation_id,
                violation_type=v.violation_type,
                failure_anchor=v.failure_anchor,
                dependency_path_id=v.dependency_path_id,
                expected_relation=dict(v.expected_relation),
                observed_relation=dict(v.observed_relation),
                involved_behaviors=list(v.involved_behaviors),
                involved_state=v.involved_state,
                evidence_complete=v.evidence_complete,
                provenance={
                    **dict(v.provenance),
                    "supporting_path_ids": [v.dependency_path_id],
                    "referenced_gap_ids": [
                        x
                        for x in [v.provenance.get("referenced_gap_id")]
                        if x
                    ],
                },
            )
            continue
        cur = merged[key]
        paths = list(cur.provenance.get("supporting_path_ids") or [])
        if v.dependency_path_id not in paths:
            paths.append(v.dependency_path_id)
        cur.provenance["supporting_path_ids"] = paths
        gap_ids = list(cur.provenance.get("referenced_gap_ids") or [])
        ref = v.provenance.get("referenced_gap_id")
        if ref and ref not in gap_ids:
            gap_ids.append(ref)
        cur.provenance["referenced_gap_ids"] = gap_ids
        cur.evidence_complete = cur.evidence_complete and v.evidence_complete
    out = list(merged.values())
    out.sort(key=lambda x: (x.violation_type, x.violation_id))
    return out


def extract_dependency_violations(
    *,
    paths: Sequence[Any],
    failure_anchor: Optional[str],
    gap_analysis: CausalGapAnalysis,
    contracts: Sequence[BehaviorContract],
) -> Tuple[List[DependencyViolation], Dict[str, Any]]:
    gap_by_id = {g.gap_id: g for g in gap_analysis.gaps or []}
    contracts_by_id = {c.behavior_id: c for c in contracts}
    raw: List[DependencyViolation] = []

    for path in paths or []:
        for hop in _hops_from_path(path):
            raw.extend(
                _violations_for_hop(
                    hop,
                    path_id=path.path_id,
                    failure_anchor=failure_anchor,
                    gap_by_id=gap_by_id,
                    gap_analysis=gap_analysis,
                    contracts_by_id=contracts_by_id,
                )
            )

    violations = _merge_violations(raw)
    by_type: Dict[str, int] = {}
    complete_n = 0
    incomplete_n = 0
    path_ids: Set[str] = set()
    for v in violations:
        by_type[v.violation_type] = by_type.get(v.violation_type, 0) + 1
        if v.evidence_complete:
            complete_n += 1
        else:
            incomplete_n += 1
        for pid in v.provenance.get("supporting_path_ids") or [v.dependency_path_id]:
            path_ids.add(str(pid))

    metrics = {
        "total_violations": len(violations),
        "violations_by_type": dict(sorted(by_type.items())),
        "violations_with_complete_evidence": complete_n,
        "violations_with_incomplete_evidence": incomplete_n,
        "unique_paths_supporting_violations": len(path_ids),
    }
    return violations, metrics
