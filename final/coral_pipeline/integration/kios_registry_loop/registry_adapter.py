"""KIOS Registry retrieval wrapper and execution payload isolation (P9.2)."""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional

from bt_registry.matching.structural import (
    combined_score,
    find_best_match,
    historical_score,
    score_candidate,
)
from bt_registry.shared.data_types import BTCard
from bt_registry.shared.records import RegistryDocument

from integration.kios_registry_loop.eligibility import filter_kios_eligible_cards
from integration.kios_registry_loop.goal_adapter import build_kios_registry_query
from integration.kios_registry_loop.models import (
    KIOSRegistryLookupResult,
    KiosExecutionPayload,
)
from integration.kios_registry_loop.tree_adapter import (
    KiosPlanLoadError,
    load_kios_tree_from_plan,
)

_FORBIDDEN_EXECUTION_KEYS = frozenset(
    {
        "diagnostics",
        "diagnostic_annotations",
        "repair_lineage",
        "repair_lineage_records",
        "root_cause",
        "causal_diagnosis",
        "CausalDiagnosisPackage",
        "DiagnosticAnnotation",
        "RepairLineageRecord",
    }
)


def _safe_provenance_from_document(doc: Optional[RegistryDocument]) -> Dict[str, Any]:
    """Orchestrator logging only — never merge into KIOS/BTRACE execution inputs."""
    if doc is None:
        return {}
    return {
        "plan_id": doc.plan.plan_id,
        "schema_version": doc.schema_version,
        "experience_count": len(doc.experiences),
        "diagnostic_count": len(doc.diagnostics),
        "lineage_record_count": len(doc.repair_lineage),
    }


def build_kios_execution_payload(
    *,
    target: str,
    initial_world_state: Mapping[str, Any],
    tree: Mapping[str, Any],
    plan_metadata: Optional[Any] = None,
    plan_id: Optional[str] = None,
    registry_document: Optional[RegistryDocument] = None,
) -> KiosExecutionPayload:
    """Build machine-facing KIOS input without FORBIDDEN_CAUSAL Registry fields."""
    payload = KiosExecutionPayload(
        target=str(target),
        initial_world_state=dict(initial_world_state),
        behavior_tree=dict(tree),
        plan_id=plan_id,
        plan_metadata=plan_metadata,
        provenance_log=_safe_provenance_from_document(registry_document),
    )
    serialized = payload.to_dict()
    for key in _FORBIDDEN_EXECUTION_KEYS:
        if key in serialized:
            raise ValueError(f"FORBIDDEN_CAUSAL field leaked into execution payload: {key}")
    return payload


def find_kios_registry_match(
    *,
    target: str,
    initial_world_state: Optional[Mapping[str, Any]] = None,
    cards: List[BTCard],
    threshold: float = 0.6,
    include_candidates: bool = False,
    allow_cross_domain: bool = False,
) -> KIOSRegistryLookupResult:
    """KIOS-specific Registry lookup — does not invoke generation on miss."""
    query = build_kios_registry_query(
        target=target,
        initial_world_state=initial_world_state,
        threshold=threshold,
        include_candidates=include_candidates,
        allow_cross_domain=allow_cross_domain,
    )
    eligible = filter_kios_eligible_cards(cards, query)
    match = find_best_match(
        query.goal_predicates,
        eligible,
        threshold=query.threshold,
        request_key_objects=query.key_objects,
        request_domain_id=query.domain_id,
        allow_cross_domain=query.allow_cross_domain,
    )
    if match is None:
        return KIOSRegistryLookupResult(status="MISS")

    structural = score_candidate(query.goal_predicates, match)
    hist = historical_score(match)
    comb = combined_score(structural, hist)
    try:
        tree, meta = load_kios_tree_from_plan(
            match, include_candidates=include_candidates
        )
    except KiosPlanLoadError as exc:
        return KIOSRegistryLookupResult(
            status="INVALID_ARTIFACT",
            plan_id=match.bt_id,
            structural_score=structural,
            combined_score=comb,
            error=str(exc),
        )
    return KIOSRegistryLookupResult(
        status="HIT",
        plan_id=match.bt_id,
        tree=tree,
        structural_score=structural,
        combined_score=comb,
        plan_metadata=meta,
    )
