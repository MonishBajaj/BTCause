"""Registry execution writeback for KIOS integration (P9.4)."""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional

from bt_registry.shared.plan_schema import (
    LIFECYCLE_ACTIVE,
    LIFECYCLE_CANDIDATE,
    LIFECYCLE_FAILED,
    SOURCE_GENERATED,
)
from bt_registry.store.api import append_execution_with_optional_diagnostic
from bt_registry.store.registry_store import load_document

from integration.kios_registry_loop.btrace_adapter import KIOSBtraceDiagnosisResult
from integration.kios_registry_loop.execution_adapter import KIOSExecutionResult
from integration.kios_registry_loop.lifecycle_adapter import transition_plan_lifecycle


def _root_cause_name(diagnosis: Optional[KIOSBtraceDiagnosisResult]) -> Optional[str]:
    if diagnosis is None or diagnosis.root_cause is None:
        return None
    name = diagnosis.root_cause.get("node_name")
    return str(name) if name is not None else None


def handle_kios_execution_success(
    *,
    plan_id: str,
    cards_dir: str,
    execution: KIOSExecutionResult,
    lifecycle_before: str,
    source_kind: str,
) -> Dict[str, Any]:
    """Record success experience; promote GENERATED CANDIDATE → ACTIVE."""
    lifecycle_after = lifecycle_before
    if lifecycle_before == LIFECYCLE_CANDIDATE and source_kind == SOURCE_GENERATED:
        transition_plan_lifecycle(
            plan_id,
            expected_state=LIFECYCLE_CANDIDATE,
            new_state=LIFECYCLE_ACTIVE,
            cards_dir=cards_dir,
        )
        lifecycle_after = LIFECYCLE_ACTIVE

    exp = append_execution_with_optional_diagnostic(
        plan_id=plan_id,
        cards_dir=cards_dir,
        outcome="SUCCESS",
        root_cause=None,
        merit_score=None,
        diagnostic_system="kios_execution",
        diagnostic_version="p94",
    )
    doc = load_document(cards_dir, plan_id)
    return {
        "execution_id": exp.execution_id,
        "lifecycle_before": lifecycle_before,
        "lifecycle_after": lifecycle_after,
        "success_rate": doc.derived_success_rate() if doc else None,
    }


def handle_kios_execution_failure(
    *,
    plan_id: str,
    cards_dir: str,
    execution: KIOSExecutionResult,
    lifecycle_before: str,
    source_kind: str,
    diagnosis: Optional[KIOSBtraceDiagnosisResult] = None,
) -> Dict[str, Any]:
    """Record failure experience and quarantined diagnostic; apply lifecycle policy."""
    lifecycle_after = lifecycle_before
    if lifecycle_before == LIFECYCLE_CANDIDATE and source_kind == SOURCE_GENERATED:
        transition_plan_lifecycle(
            plan_id,
            expected_state=LIFECYCLE_CANDIDATE,
            new_state=LIFECYCLE_FAILED,
            cards_dir=cards_dir,
        )
        lifecycle_after = LIFECYCLE_FAILED

    root_cause = _root_cause_name(diagnosis)
    exp = append_execution_with_optional_diagnostic(
        plan_id=plan_id,
        cards_dir=cards_dir,
        outcome="FAILURE",
        root_cause=root_cause,
        merit_score=getattr(getattr(diagnosis, "artifacts", None), "merit_composite", None),
        diagnostic_system="btrace",
        diagnostic_version="p94",
    )
    doc = load_document(cards_dir, plan_id)
    diag = None
    if doc is not None:
        diag = next((d for d in doc.diagnostics if d.execution_id == exp.execution_id), None)
    if diag is not None and diagnosis is not None and diagnosis.causal_status is not None:
        diag.causal_status = diagnosis.causal_status
        from bt_registry.store.registry_store import save_document

        save_document(doc, cards_dir)

    return {
        "execution_id": exp.execution_id,
        "lifecycle_before": lifecycle_before,
        "lifecycle_after": lifecycle_after,
        "diagnosis_artifact_refs": dict(diagnosis.artifact_refs) if diagnosis else {},
        "causal_status": diagnosis.causal_status if diagnosis else None,
        "success_rate": doc.derived_success_rate() if doc else None,
    }
