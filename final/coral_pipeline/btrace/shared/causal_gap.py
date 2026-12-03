"""Causal-gap data model. Evidence only; never an HP actual cause."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional

from btrace.shared.state_model import StatePredicate

GAP_UNSATISFIED_REQUIREMENT = "UNSATISFIED_REQUIREMENT"
GAP_MISSING_OBSERVATION = "MISSING_OBSERVATION"
GAP_EXPECTED_EFFECT_MISSING = "EXPECTED_EFFECT_MISSING"
GAP_UNEXPLAINED_STATE_CHANGE = "UNEXPLAINED_STATE_CHANGE"
GAP_ESTABLISHED_STATE_LOST = "ESTABLISHED_STATE_LOST"
GAP_UNESTABLISHED_REQUIRED_STATE = "UNESTABLISHED_REQUIRED_STATE"
GAP_PRODUCER_NOT_EXECUTED = "PRODUCER_NOT_EXECUTED"
GAP_PRODUCER_EXECUTED_NO_EFFECT = "PRODUCER_EXECUTED_NO_EFFECT"
GAP_PRODUCER_GROUNDING_MISMATCH = "PRODUCER_GROUNDING_MISMATCH"

# Prior-truth provenance for ESTABLISHED_STATE_LOST (observation ≠ producer proof).
PRIOR_SOURCE_OBSERVED = "OBSERVED_STATE"
PRIOR_SOURCE_COMMITTED_EFFECT = "COMMITTED_EFFECT"

STATUS_CONFIRMED_OBSERVATION = "CONFIRMED_OBSERVATION"
STATUS_MODEL_SUPPORTED = "MODEL_SUPPORTED"
STATUS_AMBIGUOUS = "AMBIGUOUS"
STATUS_INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"

ACTUAL_CAUSE_UNTESTED = "UNTESTED"

ABSENT_MEANS_UNAVAILABLE = "UNAVAILABLE"
ABSENT_MEANS_FALSE = "FALSE"

TEMPORAL_TICK_LEVEL = "TICK_LEVEL"

REASON_NO_CONTRACT_PROVIDER = "NO_CONTRACT_PROVIDER"
PRODUCER_KNOWLEDGE_INCOMPLETE = "INCOMPLETE"
PRODUCER_KNOWLEDGE_CATALOGUE = "CATALOGUE"


@dataclass
class CausalGap:
    gap_id: str
    gap_type: str
    consumer_behavior: Optional[str] = None
    producer_behavior: Optional[str] = None
    state_predicate: Optional[StatePredicate] = None
    expected: Any = None
    observed: Any = None
    observed_available: bool = True
    producer_candidates: List[str] = field(default_factory=list)
    evidence: Dict[str, Any] = field(default_factory=dict)
    tick: Optional[int] = None
    confidence: float = 1.0
    status: str = STATUS_CONFIRMED_OBSERVATION
    gap_detected: bool = True
    actual_cause: str = ACTUAL_CAUSE_UNTESTED
    is_actual_cause: bool = False
    state_role: Optional[str] = None
    semantic_role: Optional[str] = None
    linked_gap_ids: List[str] = field(default_factory=list)
    temporal_resolution: str = TEMPORAL_TICK_LEVEL

    def __post_init__(self) -> None:
        self.is_actual_cause = False
        self.actual_cause = ACTUAL_CAUSE_UNTESTED
        self.gap_detected = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "gap_id": self.gap_id,
            "gap_type": self.gap_type,
            "consumer_behavior": self.consumer_behavior,
            "producer_behavior": self.producer_behavior,
            "state_predicate": None if self.state_predicate is None else self.state_predicate.to_dict(),
            "expected": self.expected,
            "observed": self.observed,
            "observed_available": self.observed_available,
            "producer_candidates": list(self.producer_candidates),
            "evidence": dict(self.evidence),
            "tick": self.tick,
            "confidence": self.confidence,
            "status": self.status,
            "gap_detected": True,
            "actual_cause": ACTUAL_CAUSE_UNTESTED,
            "is_actual_cause": False,
            "state_role": self.state_role,
            "semantic_role": self.semantic_role,
            "linked_gap_ids": list(self.linked_gap_ids),
            "temporal_resolution": self.temporal_resolution,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CausalGap":
        pred = payload.get("state_predicate")
        return cls(
            gap_id=str(payload["gap_id"]),
            gap_type=str(payload["gap_type"]),
            consumer_behavior=payload.get("consumer_behavior"),
            producer_behavior=payload.get("producer_behavior"),
            state_predicate=StatePredicate.from_dict(pred) if pred else None,
            expected=payload.get("expected"),
            observed=payload.get("observed"),
            observed_available=bool(payload.get("observed_available", True)),
            producer_candidates=list(payload.get("producer_candidates") or []),
            evidence=dict(payload.get("evidence") or {}),
            tick=payload.get("tick"),
            confidence=float(payload.get("confidence", 1.0)),
            status=str(payload.get("status") or STATUS_CONFIRMED_OBSERVATION),
            state_role=payload.get("state_role"),
            semantic_role=payload.get("semantic_role"),
            linked_gap_ids=list(payload.get("linked_gap_ids") or []),
            temporal_resolution=str(payload.get("temporal_resolution") or TEMPORAL_TICK_LEVEL),
        )


@dataclass
class CausalGapAnalysis:
    analysis_available: bool
    reason: Optional[str] = None
    gaps: List[CausalGap] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)
    coverage: Dict[str, Any] = field(default_factory=dict)
    structural_unknown: List[Dict[str, Any]] = field(default_factory=list)
    consumed_by_hp: bool = False
    domain_catalogue_available: bool = False
    populations: Dict[str, Any] = field(default_factory=dict)
    producer_candidates: List[Dict[str, Any]] = field(default_factory=list)
    effect_commit_evidence: List[Dict[str, Any]] = field(default_factory=list)
    qualification_metrics: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "analysis_available": self.analysis_available,
            "reason": self.reason,
            "gaps": [g.to_dict() for g in self.gaps],
            "metrics": dict(self.metrics),
            "coverage": dict(self.coverage),
            "structural_unknown": list(self.structural_unknown),
            "consumed_by_hp": False,
            "causal_gap_analysis_available": self.analysis_available,
            "domain_catalogue_available": self.domain_catalogue_available,
            "populations": dict(self.populations),
            "producer_candidates": list(self.producer_candidates),
            "effect_commit_evidence": list(self.effect_commit_evidence),
            "qualification_metrics": dict(self.qualification_metrics),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CausalGapAnalysis":
        return cls(
            analysis_available=bool(payload.get("analysis_available")),
            reason=payload.get("reason"),
            gaps=[CausalGap.from_dict(g) for g in payload.get("gaps") or []],
            metrics=dict(payload.get("metrics") or {}),
            coverage=dict(payload.get("coverage") or {}),
            structural_unknown=list(payload.get("structural_unknown") or []),
            domain_catalogue_available=bool(payload.get("domain_catalogue_available")),
            populations=dict(payload.get("populations") or {}),
            producer_candidates=list(payload.get("producer_candidates") or []),
            effect_commit_evidence=list(payload.get("effect_commit_evidence") or []),
            qualification_metrics=dict(payload.get("qualification_metrics") or {}),
        )


def unavailable_analysis(reason: str = REASON_NO_CONTRACT_PROVIDER) -> CausalGapAnalysis:
    return CausalGapAnalysis(
        analysis_available=False,
        reason=reason,
        metrics={},
        coverage={},
    )
