"""Causal semantic frontier — local, provenance-backed role context (Prompt 3.6).

Builds a bounded view of semantic facts relevant to one unresolved producer role.
Does not plan repairs, rank producers, or select root causes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from btrace.shared.behavior_contract import BehaviorContract
from btrace.shared.causal_gap import (
    GAP_EXPECTED_EFFECT_MISSING,
    GAP_PRODUCER_EXECUTED_NO_EFFECT,
    GAP_PRODUCER_NOT_EXECUTED,
    GAP_UNESTABLISHED_REQUIRED_STATE,
    GAP_UNSATISFIED_REQUIREMENT,
    CausalGap,
    CausalGapAnalysis,
)
from btrace.shared.requirement_graph import RequirementGraphForest
from btrace.shared.state_model import ROLE_OUTCOME

SOURCE_FOCAL_GAP = "FOCAL_GAP"
SOURCE_SAME_CONSUMER_GAP = "SAME_CONSUMER_GAP"
SOURCE_DOWNSTREAM_GAP_FROM_CONSUMER = "DOWNSTREAM_GAP_FROM_CONSUMER"
SOURCE_EXCLUDED_OUTCOME = "EXCLUDED_OUTCOME_CONTEXT"
SOURCE_EXCLUDED_OTHER_CONSUMER = "EXCLUDED_OTHER_CONSUMER"
SOURCE_EXCLUDED_UNRELATED = "EXCLUDED_UNRELATED"

_GAP_TYPES_ROLE = frozenset(
    {
        GAP_UNSATISFIED_REQUIREMENT,
        GAP_UNESTABLISHED_REQUIRED_STATE,
        GAP_PRODUCER_NOT_EXECUTED,
        GAP_PRODUCER_EXECUTED_NO_EFFECT,
        GAP_EXPECTED_EFFECT_MISSING,
    }
)


@dataclass
class FrontierFact:
    predicate: str
    source: str
    provenance: Dict[str, Any] = field(default_factory=dict)
    semantic_role: Optional[str] = None
    explanandum_excluded: bool = False
    gap_ids: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "predicate": self.predicate,
            "source": self.source,
            "provenance": dict(self.provenance),
            "semantic_role": self.semantic_role,
            "explanandum_excluded": self.explanandum_excluded,
            "gap_ids": list(self.gap_ids),
        }


@dataclass
class CausalSemanticFrontier:
    """Smallest bounded set of semantic facts for one producer-role context."""

    focal_predicate: str
    consumer: Optional[str]
    facts: List[FrontierFact] = field(default_factory=list)
    excluded: List[FrontierFact] = field(default_factory=list)
    gap_ids: List[str] = field(default_factory=list)
    grouped_gap_ids: List[str] = field(default_factory=list)
    truncated: bool = False
    ambiguities: List[str] = field(default_factory=list)
    bounds: Dict[str, Any] = field(default_factory=dict)

    def coverage_predicates(self) -> Set[str]:
        """Predicates usable for producer effect coverage (excludes OUTCOME)."""
        out: Set[str] = set()
        for fact in self.facts:
            if fact.explanandum_excluded or fact.semantic_role == ROLE_OUTCOME:
                continue
            if not fact.predicate or str(fact.predicate).startswith("__"):
                continue
            out.add(str(fact.predicate))
        return out

    def to_dict(self) -> Dict[str, Any]:
        return {
            "focal_predicate": self.focal_predicate,
            "consumer": self.consumer,
            "facts": [f.to_dict() for f in self.facts],
            "excluded": [f.to_dict() for f in self.excluded],
            "gap_ids": list(self.gap_ids),
            "grouped_gap_ids": list(self.grouped_gap_ids),
            "truncated": self.truncated,
            "ambiguities": list(self.ambiguities),
            "bounds": dict(self.bounds),
            "coverage_predicates": sorted(self.coverage_predicates()),
        }


def _gap_pred(gap: CausalGap) -> Optional[str]:
    if gap.state_predicate is None:
        return None
    key = gap.state_predicate.key
    if not key or str(key).startswith("__"):
        return None
    return str(key)


def _is_outcome(gap: CausalGap) -> bool:
    if gap.semantic_role == ROLE_OUTCOME:
        return True
    meta = (gap.state_predicate.metadata or {}) if gap.state_predicate else {}
    return meta.get("semantic_role") == ROLE_OUTCOME


def group_gaps_for_consumer(
    analysis: CausalGapAnalysis,
    consumer: Optional[str],
) -> List[CausalGap]:
    """Gaps for one consumer that describe unresolved dependency/state/effects.

    Does not group across different consumers. Requires explicit consumer match.
    """
    if not consumer:
        return []
    out: List[CausalGap] = []
    for gap in analysis.gaps:
        if gap.consumer_behavior != consumer:
            continue
        if gap.gap_type not in _GAP_TYPES_ROLE:
            continue
        if _gap_pred(gap) is None:
            continue
        out.append(gap)
    out.sort(key=lambda g: (str(_gap_pred(g)), g.gap_id))
    return out


def build_causal_semantic_frontier(
    analysis: CausalGapAnalysis,
    *,
    focal_predicate: str,
    consumer: Optional[str],
    forest: Optional[RequirementGraphForest] = None,
    contracts: Sequence[BehaviorContract] = (),
    max_facts: int = 12,
    max_depth: int = 3,
) -> CausalSemanticFrontier:
    """Construct a local frontier for producer-role context around (q, C).

    Inclusion:
      - focal predicate q
      - other same-consumer role gaps (explicit causal evidence)
      - downstream gaps whose producer is the focal consumer C
        (C failed to establish a further predicate)

    Exclusion:
      - other consumers' gaps
      - synthetic __* keys
      - ROLE_OUTCOME predicates from coverage (recorded as excluded context
        only when they share the consumer, never as coverage credit)
    """
    frontier = CausalSemanticFrontier(
        focal_predicate=str(focal_predicate),
        consumer=consumer,
        bounds={
            "max_facts": max_facts,
            "max_depth": max_depth,
            "forest_available": forest is not None,
            "note": "local_consumer_scoped_no_global_mission_walk",
        },
    )
    if not focal_predicate:
        frontier.ambiguities.append("missing_focal_predicate")
        return frontier

    seen: Set[str] = set()
    grouped = group_gaps_for_consumer(analysis, consumer)
    frontier.grouped_gap_ids = [g.gap_id for g in grouped]

    def _add(
        predicate: str,
        source: str,
        *,
        gap: Optional[CausalGap] = None,
        extra: Optional[Mapping[str, Any]] = None,
        as_excluded: bool = False,
    ) -> None:
        nonlocal seen
        if predicate in seen and not as_excluded:
            return
        if len(frontier.facts) >= max_facts and not as_excluded:
            frontier.truncated = True
            frontier.ambiguities.append("max_facts")
            return
        role = None if gap is None else gap.semantic_role
        outcome = bool(gap is not None and _is_outcome(gap))
        fact = FrontierFact(
            predicate=predicate,
            source=source,
            provenance={
                "consumer": consumer,
                "focal_predicate": focal_predicate,
                **dict(extra or {}),
            },
            semantic_role=ROLE_OUTCOME if outcome else role,
            explanandum_excluded=outcome,
            gap_ids=[] if gap is None else [gap.gap_id],
        )
        if as_excluded or outcome:
            # Outcome may be recorded for diagnostics but never coverage.
            if outcome:
                fact.source = SOURCE_EXCLUDED_OUTCOME
                fact.explanandum_excluded = True
            frontier.excluded.append(fact)
            return
        seen.add(predicate)
        frontier.facts.append(fact)
        if gap is not None and gap.gap_id not in frontier.gap_ids:
            frontier.gap_ids.append(gap.gap_id)

    # 1) Focal
    focal_gaps = [
        g
        for g in analysis.gaps
        if _gap_pred(g) == focal_predicate
        and (consumer is None or g.consumer_behavior == consumer)
        and g.gap_type in _GAP_TYPES_ROLE
    ]
    if not focal_gaps:
        focal_gaps = [
            g for g in analysis.gaps if _gap_pred(g) == focal_predicate and g.gap_type in _GAP_TYPES_ROLE
        ]
    if focal_gaps:
        g0 = sorted(focal_gaps, key=lambda g: g.gap_id)[0]
        _add(
            focal_predicate,
            SOURCE_FOCAL_GAP,
            gap=g0,
            extra={"causal_relation": "FOCAL_REQUIRED_PREDICATE", "gap_type": g0.gap_type},
        )
    else:
        _add(
            focal_predicate,
            SOURCE_FOCAL_GAP,
            extra={"causal_relation": "FOCAL_REQUIRED_PREDICATE", "note": "no_matching_gap_row"},
        )

    # 2) Same-consumer related role gaps
    for gap in grouped:
        pred = _gap_pred(gap)
        if pred is None or pred == focal_predicate:
            continue
        if _is_outcome(gap):
            _add(
                pred,
                SOURCE_EXCLUDED_OUTCOME,
                gap=gap,
                extra={"causal_relation": "SAME_CONSUMER_BUT_OUTCOME"},
                as_excluded=True,
            )
            continue
        _add(
            pred,
            SOURCE_SAME_CONSUMER_GAP,
            gap=gap,
            extra={
                "causal_relation": "SAME_CONSUMER_DEPENDENCY",
                "gap_type": gap.gap_type,
            },
        )

    # 3) Downstream from consumer as producer (bounded)
    if consumer:
        downstream = [
            g
            for g in analysis.gaps
            if g.producer_behavior == consumer
            and g.gap_type in _GAP_TYPES_ROLE
            and _gap_pred(g) is not None
        ]
        downstream.sort(key=lambda g: (str(_gap_pred(g)), g.gap_id))
        for gap in downstream[:max_facts]:
            pred = _gap_pred(gap)
            if pred is None or pred in seen:
                continue
            if _is_outcome(gap):
                _add(
                    pred,
                    SOURCE_EXCLUDED_OUTCOME,
                    gap=gap,
                    extra={
                        "causal_relation": "DOWNSTREAM_FROM_CONSUMER_BUT_OUTCOME",
                        "path": f"{focal_predicate} → {consumer} → {pred}",
                    },
                    as_excluded=True,
                )
                continue
            _add(
                pred,
                SOURCE_DOWNSTREAM_GAP_FROM_CONSUMER,
                gap=gap,
                extra={
                    "causal_relation": "DOWNSTREAM_FROM_CONSUMER",
                    "path": f"{focal_predicate} → {consumer} → {pred}",
                    "gap_type": gap.gap_type,
                    "max_depth": max_depth,
                },
            )

    # 4) Record other-consumer exclusions (diagnostics only, capped)
    other_preds: Set[str] = set()
    for gap in analysis.gaps:
        pred = _gap_pred(gap)
        if pred is None or pred in seen:
            continue
        if gap.gap_type not in _GAP_TYPES_ROLE:
            continue
        if consumer and gap.consumer_behavior and gap.consumer_behavior != consumer:
            if pred not in other_preds and len(frontier.excluded) < max_facts:
                other_preds.add(pred)
                frontier.excluded.append(
                    FrontierFact(
                        predicate=pred,
                        source=SOURCE_EXCLUDED_OTHER_CONSUMER,
                        provenance={
                            "consumer": gap.consumer_behavior,
                            "focal_consumer": consumer,
                            "reason": "different_consumer_not_in_local_frontier",
                            "gap_id": gap.gap_id,
                        },
                        gap_ids=[gap.gap_id],
                    )
                )

    # contracts unused for blind inclusion — relevance requires a gap (conservative).
    _ = contracts
    return frontier
