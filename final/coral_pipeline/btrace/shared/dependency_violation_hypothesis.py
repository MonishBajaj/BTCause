"""Integrate V2 dependency violations into SemanticHypothesisAnalyzer (Phase 5).

Maps failure-directed violations to existing hypothesis families only. Does not
confirm causes or introduce benchmark-specific logic.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from btrace.shared.dependency_violation import (
    VIOLATION_CONTROL_PATH,
    VIOLATION_PRECEDENCE,
    VIOLATION_PRODUCER_DID_NOT_PARTICIPATE,
    VIOLATION_PRODUCER_EFFECT_NOT_REALIZED,
    VIOLATION_REQUIRED_STATE_NOT_ESTABLISHED,
)
from btrace.shared.execution_path_control import REACHABILITY_BLOCKED, REACHABILITY_UNKNOWN
from btrace.shared.semantic_fault import (
    CONF_MODEL,
    EVIDENCE_PARTIAL,
    HYP_EFFECT,
    HYP_ORDER,
    HYP_REACH,
    HYP_STATE,
    PROVENANCE_TRACE,
    SemanticFaultHypothesis,
    SemanticHypothesisAnalysis,
)

PROVENANCE_V2_DEPENDENCY_TRACE = "FAILURE_DIRECTED_DEPENDENCY_TRACE"
PROVENANCE_STATE = "OBSERVED_STATE"

_V2_SUPPORT_KEY = "v2_dependency_support"


def _consumer_producer(violation: Mapping[str, Any]) -> Tuple[Optional[str], Optional[str]]:
    behaviors = list(violation.get("involved_behaviors") or [])
    consumer = behaviors[0] if behaviors else None
    producer = behaviors[1] if len(behaviors) > 1 else None
    return consumer, producer


def _path_ids(violation: Mapping[str, Any]) -> List[str]:
    prov = violation.get("provenance") or {}
    ids = list(prov.get("supporting_path_ids") or [])
    dep = violation.get("dependency_path_id")
    if dep and dep not in ids:
        ids.append(str(dep))
    return ids


def _v2_support_record(
    violation: Mapping[str, Any],
    *,
    failure_anchor: Optional[str],
    upstream_from_failure: bool,
) -> Dict[str, Any]:
    consumer, producer = _consumer_producer(violation)
    return {
        "violation_id": violation.get("violation_id"),
        "violation_type": violation.get("violation_type"),
        "dependency_path_ids": _path_ids(violation),
        "failure_anchor": failure_anchor,
        "consumer": consumer,
        "producer": producer,
        "involved_state": violation.get("involved_state"),
        "upstream_from_failure": upstream_from_failure,
        "evidence_complete": bool(violation.get("evidence_complete")),
        "expected_relation": dict(violation.get("expected_relation") or {}),
        "observed_relation": dict(violation.get("observed_relation") or {}),
        "referenced_gap_ids": list((violation.get("provenance") or {}).get("referenced_gap_ids") or []),
        "note": "dependency_violation_not_causal_proof",
    }


def _append_v2_support(hyp: SemanticFaultHypothesis, record: Mapping[str, Any]) -> None:
    ev = dict(hyp.evidence or {})
    supports = list(ev.get(_V2_SUPPORT_KEY) or [])
    sig = (
        record.get("violation_id"),
        record.get("violation_type"),
        record.get("consumer"),
        record.get("producer"),
        record.get("involved_state"),
    )
    existing_sigs = {
        (
            r.get("violation_id"),
            r.get("violation_type"),
            r.get("consumer"),
            r.get("producer"),
            r.get("involved_state"),
        )
        for r in supports
    }
    if sig in existing_sigs:
        return
    supports.append(dict(record))
    ev[_V2_SUPPORT_KEY] = supports
    hyp.evidence = ev
    if PROVENANCE_V2_DEPENDENCY_TRACE not in hyp.provenance:
        hyp.provenance = list(hyp.provenance) + [PROVENANCE_V2_DEPENDENCY_TRACE]
    for gid in record.get("referenced_gap_ids") or []:
        if gid and gid not in hyp.source_gap_ids:
            hyp.source_gap_ids.append(str(gid))


def _find_state_hyp(
    hypotheses: Sequence[SemanticFaultHypothesis],
    state_key: str,
    consumer: Optional[str] = None,
) -> Optional[SemanticFaultHypothesis]:
    for hyp in hypotheses:
        if hyp.hypothesis_type != HYP_STATE:
            continue
        if hyp.subject != state_key and hyp.related_requirement != state_key:
            continue
        if consumer is not None and (hyp.evidence or {}).get("consumer") not in (None, consumer):
            continue
        return hyp
    return None


def _find_effect_hyp(
    hypotheses: Sequence[SemanticFaultHypothesis],
    producer: str,
) -> Optional[SemanticFaultHypothesis]:
    for hyp in hypotheses:
        if hyp.hypothesis_type == HYP_EFFECT and hyp.related_behavior == producer:
            return hyp
    return None


def _find_reach_hyp(
    hypotheses: Sequence[SemanticFaultHypothesis],
    producer: str,
    req_key: Optional[str] = None,
) -> Optional[SemanticFaultHypothesis]:
    for hyp in hypotheses:
        if hyp.hypothesis_type != HYP_REACH:
            continue
        if hyp.related_behavior != producer:
            continue
        if req_key is not None and hyp.related_requirement not in (None, req_key):
            continue
        return hyp
    return None


def _find_order_hyp(
    hypotheses: Sequence[SemanticFaultHypothesis],
    *,
    producer: str,
    consumer: Optional[str],
    req_key: str,
) -> Optional[SemanticFaultHypothesis]:
    for hyp in hypotheses:
        if hyp.hypothesis_type != HYP_ORDER:
            continue
        if hyp.related_requirement != req_key:
            continue
        ev = hyp.evidence or {}
        prod = hyp.related_behavior or ev.get("producer")
        if prod != producer:
            continue
        if consumer is not None and ev.get("consumer") not in (None, consumer):
            continue
        return hyp
    return None


def _merge_gap_ids(hyp: SemanticFaultHypothesis, violation: Mapping[str, Any]) -> None:
    prov = violation.get("provenance") or {}
    for gid in prov.get("referenced_gap_ids") or []:
        if gid and gid not in hyp.source_gap_ids:
            hyp.source_gap_ids.append(str(gid))
    ref = prov.get("referenced_gap_id")
    if ref and ref not in hyp.source_gap_ids:
        hyp.source_gap_ids.append(str(ref))


def integrate_dependency_violations(
    out: SemanticHypothesisAnalysis,
    dependency_trace: Mapping[str, Any],
    add: Callable[[SemanticFaultHypothesis], SemanticFaultHypothesis],
) -> Dict[str, Any]:
    """Apply V2 violation evidence to existing hypothesis families."""
    violations = list(dependency_trace.get("violations") or [])
    failure_anchor = dependency_trace.get("failure_anchor")
    metrics: Dict[str, Any] = {
        "v2_violations_processed": len(violations),
        "v2_hypotheses_enriched": 0,
        "v2_hypotheses_created": 0,
        "v2_duplicates_prevented": 0,
        "v2_ambiguity_preserved": 0,
    }
    if not violations:
        return metrics

    enriched_ids: Set[str] = set()
    created_before = {h.hypothesis_id for h in out.hypotheses}

    for violation in violations:
        vtype = str(violation.get("violation_type") or "")
        consumer, producer = _consumer_producer(violation)
        state_key = violation.get("involved_state")
        complete = bool(violation.get("evidence_complete"))
        upstream = bool(consumer and failure_anchor and consumer != failure_anchor)
        support = _v2_support_record(
            violation,
            failure_anchor=failure_anchor,
            upstream_from_failure=upstream,
        )

        if vtype == VIOLATION_REQUIRED_STATE_NOT_ESTABLISHED and state_key:
            existing = _find_state_hyp(out.hypotheses, str(state_key), consumer)
            if existing is not None:
                _append_v2_support(existing, support)
                _merge_gap_ids(existing, violation)
                enriched_ids.add(existing.hypothesis_id)
                continue
            if not complete:
                metrics["v2_ambiguity_preserved"] += 1
                continue
            if upstream:
                hyp = SemanticFaultHypothesis(
                    hypothesis_id="",
                    hypothesis_type=HYP_STATE,
                    subject=str(state_key),
                    related_requirement=str(state_key),
                    related_behavior=consumer,
                    evidence={
                        "predicate_key": state_key,
                        "consumer": consumer,
                        "producer": producer,
                        "upstream_failure_directed": True,
                        "failure_anchor": failure_anchor,
                        _V2_SUPPORT_KEY: [support],
                        "note": "upstream_state_requirement_from_failure_directed_trace",
                    },
                    confidence_class=CONF_MODEL,
                    source_gap_ids=list(support.get("referenced_gap_ids") or []),
                    provenance=[PROVENANCE_STATE, PROVENANCE_V2_DEPENDENCY_TRACE],
                    objective=str(state_key),
                )
                _merge_gap_ids(hyp, violation)
                add(hyp)
            continue

        if vtype == VIOLATION_PRODUCER_EFFECT_NOT_REALIZED and producer:
            existing = _find_effect_hyp(out.hypotheses, producer)
            if existing is not None:
                _append_v2_support(existing, support)
                _merge_gap_ids(existing, violation)
                enriched_ids.add(existing.hypothesis_id)
                continue
            if not complete:
                metrics["v2_ambiguity_preserved"] += 1
                continue
            hyp = SemanticFaultHypothesis(
                hypothesis_id="",
                hypothesis_type=HYP_EFFECT,
                subject=producer,
                related_behavior=producer,
                related_requirement=state_key,
                evidence={
                    "missing_effects": [state_key] if state_key else [],
                    "consumer": consumer,
                    "upstream_failure_directed": upstream,
                    _V2_SUPPORT_KEY: [support],
                    "note": "effect_failure_from_failure_directed_trace",
                },
                confidence_class=CONF_MODEL,
                source_gap_ids=list(support.get("referenced_gap_ids") or []),
                provenance=[PROVENANCE_TRACE, PROVENANCE_V2_DEPENDENCY_TRACE],
                objective=producer,
            )
            _merge_gap_ids(hyp, violation)
            add(hyp)
            continue

        if vtype == VIOLATION_PRODUCER_DID_NOT_PARTICIPATE:
            reach = (violation.get("observed_relation") or {}).get("reachability")
            if reach == REACHABILITY_UNKNOWN or not complete:
                if state_key:
                    existing = _find_state_hyp(out.hypotheses, str(state_key), consumer)
                    if existing is not None:
                        amb = dict(support)
                        amb["note"] = "participation_unknown_preserved_as_ambiguity"
                        _append_v2_support(existing, amb)
                        enriched_ids.add(existing.hypothesis_id)
                metrics["v2_ambiguity_preserved"] += 1
                continue
            if state_key:
                existing = _find_state_hyp(out.hypotheses, str(state_key), consumer)
                if existing is not None:
                    _append_v2_support(existing, support)
                    enriched_ids.add(existing.hypothesis_id)
            continue

        if vtype == VIOLATION_CONTROL_PATH and producer:
            if not complete:
                metrics["v2_ambiguity_preserved"] += 1
                continue
            observed = violation.get("observed_relation") or {}
            if observed.get("reachability") != REACHABILITY_BLOCKED:
                continue
            existing = _find_reach_hyp(
                out.hypotheses,
                producer,
                str(state_key) if state_key else None,
            )
            if existing is not None:
                _append_v2_support(existing, support)
                enriched_ids.add(existing.hypothesis_id)
                continue
            control_ctx = dict(observed.get("control_context") or {})
            hyp = SemanticFaultHypothesis(
                hypothesis_id="",
                hypothesis_type=HYP_REACH,
                subject=producer,
                related_requirement=str(state_key) if state_key else None,
                related_behavior=producer,
                evidence={
                    "in_current_tree": True,
                    "executed": False,
                    "evidence_class": EVIDENCE_PARTIAL,
                    "control_context": control_ctx,
                    "consumer": consumer,
                    "producer": producer,
                    "upstream_failure_directed": upstream,
                    _V2_SUPPORT_KEY: [support],
                    "note": (
                        "blocked_on_observed_path_not_structural_misplacement; "
                        "required_producer_could_not_participate_on_observed_execution_path"
                    ),
                },
                confidence_class=CONF_MODEL,
                source_gap_ids=list(support.get("referenced_gap_ids") or []),
                evidence_class=EVIDENCE_PARTIAL,
                provenance=[PROVENANCE_TRACE, PROVENANCE_V2_DEPENDENCY_TRACE],
                objective=str(state_key) if state_key else producer,
            )
            _merge_gap_ids(hyp, violation)
            add(hyp)
            continue

        if vtype == VIOLATION_PRECEDENCE and producer and state_key:
            expected = violation.get("expected_relation") or {}
            if not (
                expected.get("consumer_requires")
                and expected.get("producer_provides")
            ):
                continue
            if not complete:
                metrics["v2_ambiguity_preserved"] += 1
                continue
            observed = violation.get("observed_relation") or {}
            if observed.get("observed_precedence") != "CONSUMER_BEFORE_PRODUCER":
                continue
            existing = _find_order_hyp(
                out.hypotheses,
                producer=producer,
                consumer=consumer,
                req_key=str(state_key),
            )
            if existing is not None:
                _append_v2_support(existing, support)
                enriched_ids.add(existing.hypothesis_id)
                continue
            hyp = SemanticFaultHypothesis(
                hypothesis_id="",
                hypothesis_type=HYP_ORDER,
                subject=producer,
                related_requirement=str(state_key),
                related_behavior=producer,
                evidence={
                    "producer": producer,
                    "consumer": consumer,
                    "producer_first_tick": observed.get("producer_tick"),
                    "consumer_tick": observed.get("consumer_tick"),
                    "localization": "failure_directed_precedence",
                    "upstream_failure_directed": upstream,
                    _V2_SUPPORT_KEY: [support],
                    "note": (
                        "observational_precedence_with_grounded_dependency; "
                        "not_causal_proof"
                    ),
                },
                confidence_class=CONF_MODEL,
                source_gap_ids=list(support.get("referenced_gap_ids") or []),
                provenance=[PROVENANCE_TRACE, PROVENANCE_V2_DEPENDENCY_TRACE],
                objective=str(state_key),
            )
            _merge_gap_ids(hyp, violation)
            add(hyp)

    metrics["v2_hypotheses_enriched"] = len(enriched_ids)
    created_after = {h.hypothesis_id for h in out.hypotheses}
    metrics["v2_hypotheses_created"] = len(created_after - created_before)
    metrics["v2_duplicates_prevented"] = max(
        0,
        metrics["v2_violations_processed"]
        - metrics["v2_hypotheses_enriched"]
        - metrics["v2_hypotheses_created"]
        - metrics["v2_ambiguity_preserved"],
    )
    return metrics
