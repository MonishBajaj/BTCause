"""Causal identity and monotonic V2 hypothesis integration (Phase 9.1).

General causal-inference helpers — no benchmark-specific logic.
"""

from __future__ import annotations

import copy
from typing import Any, Callable, Dict, List, Sequence, Set, Tuple

from btrace.shared.semantic_fault import (
    CONF_INSUFFICIENT,
    HYP_EFFECT,
    HYP_EXECUTION,
    HYP_ORDER,
    HYP_REACH,
    HYP_STATE,
    HYP_UNMODELED,
    PROVENANCE_TRACE,
    SemanticFaultHypothesis,
    SemanticHypothesisAnalysis,
)

FIDELITY_VALID = "VALID"
FIDELITY_INVALID = "INVALID"
FIDELITY_UNKNOWN = "UNKNOWN"

_IMMUTABLE_FIELDS = frozenset(
    {
        "hypothesis_type",
        "subject",
        "related_requirement",
        "related_behavior",
        "proposed_binding",
        "objective",
        "evidence_class",
    }
)


def infer_causal_variable(hyp: SemanticFaultHypothesis) -> str:
    """Canonical causal-variable string for a hypothesis proposition."""
    behavior = hyp.related_behavior or hyp.subject or ""
    req = hyp.related_requirement or hyp.subject or ""
    if hyp.hypothesis_type == HYP_EXECUTION:
        return f"BehaviorOutcome({behavior})"
    if hyp.hypothesis_type == HYP_EFFECT:
        missing = list((hyp.evidence or {}).get("missing_effects") or [])
        if not missing:
            missing = list((hyp.evidence or {}).get("grounded_effect_keys") or [])
        effect_tail = missing[0] if missing else req or behavior
        return f"BehaviorEffectRealization({behavior},{effect_tail})"
    if hyp.hypothesis_type in {HYP_STATE, "MID_RUN_STATE_LOSS", "ENVIRONMENTAL_STATE_FAILURE"}:
        return f"StateValue({req or hyp.subject or ''})"
    if hyp.hypothesis_type == HYP_REACH:
        return f"BehaviorReachability({behavior},{req})"
    if hyp.hypothesis_type == HYP_ORDER:
        ev = hyp.evidence or {}
        return f"BehaviorOrdering({ev.get('producer') or behavior},{ev.get('consumer') or ''},{req})"
    if hyp.hypothesis_type == HYP_UNMODELED:
        return f"Unmodeled({hyp.subject or behavior or req or 'unknown'})"
    return f"{hyp.hypothesis_type}({behavior or req or hyp.subject or ''})"


def causal_identity(hyp: SemanticFaultHypothesis) -> Tuple[Any, ...]:
    """Identity key for semantic equivalence — distinct causal propositions stay separate."""
    ev = hyp.evidence or {}
    base: Tuple[Any, ...] = (
        hyp.hypothesis_type,
        infer_causal_variable(hyp),
        tuple(sorted((hyp.proposed_binding or {}).items())),
        hyp.evidence_class or "",
    )
    if hyp.hypothesis_type == "MID_RUN_STATE_LOSS":
        return base + (
            ev.get("last_true_tick"),
            ev.get("first_false_tick"),
            ev.get("consumer") or hyp.related_behavior or "",
        )
    if hyp.hypothesis_type == "UNEXPECTED_STRUCTURE_CANDIDATE":
        return base + (
            ev.get("blocker_node") or hyp.subject or "",
            ev.get("checked_predicate") or hyp.related_requirement or "",
            ev.get("blocked_path") or hyp.related_behavior or "",
            ev.get("child_index"),
        )
    if hyp.hypothesis_type == "PARAMETER_GROUNDING_MISMATCH":
        return base + (
            ev.get("parameter_name") or "",
            ev.get("localization") or "",
            ev.get("ambiguity_group_id") or "",
        )
    if hyp.hypothesis_type == HYP_UNMODELED:
        return base + (ev.get("reason") or "",)
    return base


def causal_variable_fidelity(hyp: SemanticFaultHypothesis) -> str:
    """Validate hypothesis type ↔ causal variable alignment (assertion-only)."""
    cv = infer_causal_variable(hyp)
    if hyp.hypothesis_type == HYP_EXECUTION:
        return FIDELITY_VALID if cv.startswith("BehaviorOutcome(") else FIDELITY_INVALID
    if hyp.hypothesis_type == HYP_EFFECT:
        return FIDELITY_VALID if cv.startswith("BehaviorEffectRealization(") else FIDELITY_INVALID
    if hyp.hypothesis_type == HYP_STATE:
        return FIDELITY_VALID if cv.startswith("StateValue(") else FIDELITY_INVALID
    if hyp.hypothesis_type == HYP_UNMODELED:
        return FIDELITY_UNKNOWN
    return FIDELITY_UNKNOWN


def clone_hypothesis(hyp: SemanticFaultHypothesis) -> SemanticFaultHypothesis:
    """Deep copy preserving immutable causal identity fields."""
    return SemanticFaultHypothesis(
        hypothesis_id="",
        hypothesis_type=hyp.hypothesis_type,
        subject=hyp.subject,
        related_requirement=hyp.related_requirement,
        related_behavior=hyp.related_behavior,
        proposed_binding=dict(hyp.proposed_binding or {}),
        evidence=copy.deepcopy(hyp.evidence or {}),
        confidence_class=hyp.confidence_class,
        source_gap_ids=list(hyp.source_gap_ids or []),
        source_requirement_graph_nodes=list(hyp.source_requirement_graph_nodes or []),
        evidence_class=hyp.evidence_class,
        provenance=list(hyp.provenance or []),
        objective=hyp.objective,
    )


def snapshot_legacy_hypotheses(hypotheses: Sequence[SemanticFaultHypothesis]) -> List[SemanticFaultHypothesis]:
    return [clone_hypothesis(h) for h in hypotheses]


def _has_identity(hypotheses: Sequence[SemanticFaultHypothesis], key: Tuple[Any, ...]) -> bool:
    return any(causal_identity(h) == key for h in hypotheses)


def supplement_coexistent_effect_propositions(
    out: SemanticHypothesisAnalysis,
    add: Callable[[SemanticFaultHypothesis], SemanticFaultHypothesis],
) -> int:
    """When effect-commit evidence is ambiguous, retain BEHAVIOR_EFFECT alongside UNMODELED.

    Applies only on the V2 ACTIVE integration path (caller gates on dependency_trace).
    Does not remove or retype existing hypotheses.
    """
    added = 0
    for hyp in list(out.hypotheses):
        if hyp.hypothesis_type != HYP_UNMODELED:
            continue
        if (hyp.evidence or {}).get("reason") != "effect_commit_unknown_or_unchecked":
            continue
        producer = hyp.related_behavior or hyp.subject
        if not producer:
            continue
        probe = SemanticFaultHypothesis(
            hypothesis_id="",
            hypothesis_type=HYP_EFFECT,
            subject=producer,
            related_behavior=producer,
            evidence={"missing_effects": [], "effect_commit_ambiguous": True},
        )
        if _has_identity(out.hypotheses, causal_identity(probe)):
            continue
        grounded = list((hyp.evidence or {}).get("grounded_effect_candidates") or [])
        add(
            SemanticFaultHypothesis(
                hypothesis_id="",
                hypothesis_type=HYP_EFFECT,
                subject=producer,
                related_behavior=producer,
                evidence={
                    "missing_effects": [],
                    "grounded_effect_keys": grounded,
                    "grounded_effect_candidates": list(grounded),
                    "commit_observed": False,
                    "effect_commit_ambiguous": True,
                    "note": "coexistent_with_unmodeled_until_counterfactual_validation",
                    "paired_unmodeled_reason": "effect_commit_unknown_or_unchecked",
                    "source_unmodeled_gaps": list((hyp.evidence or {}).get("gaps") or []),
                },
                confidence_class=CONF_INSUFFICIENT,
                source_gap_ids=list(hyp.source_gap_ids or []),
                provenance=list(hyp.provenance or []) + [PROVENANCE_TRACE],
                objective=producer,
            )
        )
        added += 1
    return added


def ensure_monotonic_legacy_preservation(
    out: SemanticHypothesisAnalysis,
    legacy_snapshots: Sequence[SemanticFaultHypothesis],
    add: Callable[[SemanticFaultHypothesis], SemanticFaultHypothesis],
) -> Dict[str, Any]:
    """Re-inject any legacy causal identity missing after V2 integration."""
    restored = 0
    present = {causal_identity(h) for h in out.hypotheses}
    for leg in legacy_snapshots:
        key = causal_identity(leg)
        if key in present:
            continue
        add(clone_hypothesis(leg))
        present.add(key)
        restored += 1
    return {
        "v2_legacy_identities_preserved": len(legacy_snapshots),
        "v2_legacy_identities_restored": restored,
        "v2_hypothesis_monotonicity": restored == 0,
    }


def annotate_causal_variable_fidelity(hypotheses: Sequence[SemanticFaultHypothesis]) -> None:
    """Attach fidelity metadata to evidence (ACTIVE path only — caller gated)."""
    for hyp in hypotheses:
        ev = dict(hyp.evidence or {})
        ev["causal_variable"] = infer_causal_variable(hyp)
        ev["causal_variable_fidelity"] = causal_variable_fidelity(hyp)
        hyp.evidence = ev


def identities(hypotheses: Sequence[SemanticFaultHypothesis]) -> Set[Tuple[Any, ...]]:
    return {causal_identity(h) for h in hypotheses}
