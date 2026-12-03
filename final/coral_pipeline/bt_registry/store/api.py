"""Explicit Registry APIs (R1) — plan / experience / diagnostic separation."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional
from uuid import uuid4

from bt_registry.shared.data_types import document_to_bt_card
from bt_registry.shared.provenance import (
    DOMAIN_UNKNOWN,
    SCHEMA_VERSION_DOCUMENT_CURRENT,
    SOURCE_GENERATED_UNVERIFIED,
    make_provenance,
)
from bt_registry.shared.records import (
    DiagnosticAnnotation,
    ExperienceRecord,
    PlanRecord,
    RegistryDocument,
    diagnostic_provenance,
    observed_execution_provenance,
)
from bt_registry.shared.validation import (
    RegistryValidationError,
    validate_diagnostic,
    validate_document,
    validate_experience,
    validate_plan,
)
from bt_registry.store.registry_store import load_document, save_document


def register_plan(plan: PlanRecord, cards_dir: str) -> PlanRecord:
    validate_plan(plan)
    existing = load_document(cards_dir, plan.plan_id)
    experiences = existing.experiences if existing is not None else []
    diagnostics = existing.diagnostics if existing is not None else []
    repair_lineage = existing.repair_lineage if existing is not None else []
    doc = RegistryDocument(
        schema_version=SCHEMA_VERSION_DOCUMENT_CURRENT,
        plan=plan,
        experiences=experiences,
        diagnostics=diagnostics,
        repair_lineage=repair_lineage,
    )
    validate_document(doc)
    save_document(doc, cards_dir)
    return plan


def get_plan(plan_id: str, cards_dir: str) -> Optional[PlanRecord]:
    doc = load_document(cards_dir, plan_id)
    return None if doc is None else doc.plan


def record_execution(
    experience: ExperienceRecord,
    cards_dir: str,
    *,
    allow_dangling_plan: bool = False,
) -> ExperienceRecord:
    doc = load_document(cards_dir, experience.plan_id)
    if doc is None:
        if not allow_dangling_plan:
            raise RegistryValidationError(
                f"cannot record execution for missing plan: {experience.plan_id}"
            )
        raise RegistryValidationError("dangling plan not permitted without explicit plan create")
    validate_experience(experience, plan=doc.plan)
    # Replace same execution_id if re-recorded
    experiences = [e for e in doc.experiences if e.execution_id != experience.execution_id]
    experiences.append(experience)
    experiences.sort(key=lambda e: (e.timestamp.isoformat(), e.execution_id))
    doc.experiences = experiences
    doc.plan.updated_at = datetime.now(timezone.utc)
    validate_document(doc)
    save_document(doc, cards_dir)
    return experience


def list_executions(plan_id: str, cards_dir: str) -> List[ExperienceRecord]:
    doc = load_document(cards_dir, plan_id)
    if doc is None:
        return []
    return list(doc.experiences)


def record_diagnostic(annotation: DiagnosticAnnotation, cards_dir: str) -> DiagnosticAnnotation:
    doc = load_document(cards_dir, annotation.plan_id)
    if doc is None:
        raise RegistryValidationError(
            f"cannot record diagnostic for missing plan: {annotation.plan_id}"
        )
    validate_diagnostic(annotation)
    exec_ids = {e.execution_id for e in doc.experiences}
    if annotation.execution_id not in exec_ids:
        raise RegistryValidationError(
            f"diagnostic references missing execution_id: {annotation.execution_id}"
        )
    diagnostics = [
        d
        for d in doc.diagnostics
        if not (
            d.execution_id == annotation.execution_id
            and d.annotation_id == annotation.annotation_id
        )
    ]
    diagnostics.append(annotation)
    diagnostics.sort(key=lambda d: (d.timestamp.isoformat(), d.annotation_id))
    doc.diagnostics = diagnostics
    doc.plan.updated_at = datetime.now(timezone.utc)
    validate_document(doc)
    save_document(doc, cards_dir)
    return annotation


def list_diagnostics(execution_id: str, cards_dir: str, *, plan_id: str) -> List[DiagnosticAnnotation]:
    doc = load_document(cards_dir, plan_id)
    if doc is None:
        return []
    return [d for d in doc.diagnostics if d.execution_id == execution_id]


def append_execution_with_optional_diagnostic(
    *,
    plan_id: str,
    cards_dir: str,
    outcome: str,
    root_cause: Optional[str],
    merit_score: Optional[float],
    diagnostic_system: str = "btrace",
    diagnostic_version: str = "unknown",
) -> ExperienceRecord:
    """Write experience; quarantine root_cause into DiagnosticAnnotation when present."""
    doc = load_document(cards_dir, plan_id)
    if doc is None:
        raise RegistryValidationError(f"missing plan: {plan_id}")
    now = datetime.now(timezone.utc)
    execution_id = uuid4().hex
    exp = ExperienceRecord(
        execution_id=execution_id,
        plan_id=plan_id,
        domain_id=doc.plan.domain_id,
        outcome=outcome,
        merit_score=merit_score,
        timestamp=now,
        provenance=observed_execution_provenance(doc.plan.domain_id, created_at=now),
    )
    record_execution(exp, cards_dir)
    if root_cause is not None:
        record_diagnostic(
            DiagnosticAnnotation(
                annotation_id=uuid4().hex,
                execution_id=execution_id,
                plan_id=plan_id,
                diagnostic_system=diagnostic_system,
                diagnostic_version=diagnostic_version,
                root_cause=root_cause,
                causal_status=None,
                timestamp=now,
                provenance=diagnostic_provenance(doc.plan.domain_id, created_at=now),
            ),
            cards_dir,
        )
    return exp
