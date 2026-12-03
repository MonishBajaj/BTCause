"""Compatibility façade types (BTCard / ExecutionRecord) over R1 records.

Authoritative storage is :class:`RegistryDocument` (plan + experiences + diagnostics).
``ExecutionRecord.root_cause`` is a NON-AUTHORITATIVE compatibility view assembled
from :class:`DiagnosticAnnotation` for legacy callers.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Set
from uuid import uuid4

from bt_registry.shared.migration import document_from_payload, plan_provenance_for_new_registration
from bt_registry.shared.provenance import SCHEMA_VERSION_DOCUMENT_CURRENT
from bt_registry.shared.records import (
    DiagnosticAnnotation,
    ExperienceRecord,
    PlanRecord,
    RegistryDocument,
    diagnostic_provenance,
    observed_execution_provenance,
)
from bt_registry.shared.validation import validate_document


@dataclass
class ExecutionRecord:
    """Legacy-compatible execution row.

    ``root_cause`` is a compatibility projection from DiagnosticAnnotation only.
    It must not feed retrieval scoring or causal inference.
    """

    run_id: str
    outcome: str
    root_cause: str | None
    merit_score: float | None
    timestamp: datetime


@dataclass
class BTCard:
    """Compatibility façade over a RegistryDocument.

    Prefer store/API helpers for new code. Mutating ``execution_history`` in-place
    remains supported for legacy writeback; ``save_card`` re-splits diagnostics.
    """

    bt_id: str
    domain_id: str
    btml_path: str
    goal_predicates: set[str] | None
    node_signature: set[str]
    nl_description: str
    execution_history: list[ExecutionRecord]
    success_rate: float
    created_at: datetime
    updated_at: datetime
    key_objects: list[str] | None = None
    # R1 optional carry (not required by legacy callers)
    schema_version: int = SCHEMA_VERSION_DOCUMENT_CURRENT
    _document: Optional[RegistryDocument] = field(default=None, repr=False, compare=False)


def execution_record_to_dict(record: ExecutionRecord) -> dict[str, Any]:
    return {
        "run_id": record.run_id,
        "outcome": record.outcome,
        "root_cause": record.root_cause,
        "merit_score": record.merit_score,
        "timestamp": record.timestamp.isoformat(),
    }


def execution_record_from_dict(data: dict[str, Any]) -> ExecutionRecord:
    return ExecutionRecord(
        run_id=str(data["run_id"]),
        outcome=str(data["outcome"]),
        root_cause=(str(data["root_cause"]) if data.get("root_cause") is not None else None),
        merit_score=(float(data["merit_score"]) if data.get("merit_score") is not None else None),
        timestamp=datetime.fromisoformat(str(data["timestamp"])),
    )


def document_to_bt_card(doc: RegistryDocument) -> BTCard:
    history: list[ExecutionRecord] = []
    for exp in doc.experiences:
        diag = doc.diagnostic_for_execution(exp.execution_id)
        history.append(
            ExecutionRecord(
                run_id=exp.execution_id,
                outcome=exp.outcome,
                root_cause=(diag.root_cause if diag is not None else None),
                merit_score=exp.merit_score,
                timestamp=exp.timestamp,
            )
        )
    card = BTCard(
        bt_id=doc.plan.plan_id,
        domain_id=doc.plan.domain_id,
        btml_path=doc.plan.resolved_artifact_path(),
        goal_predicates=(
            set(doc.plan.goal_predicates) if doc.plan.goal_predicates is not None else None
        ),
        node_signature=set(doc.plan.node_signature),
        nl_description=doc.plan.nl_description,
        execution_history=history,
        success_rate=doc.derived_success_rate(),
        created_at=doc.plan.created_at,
        updated_at=doc.plan.updated_at,
        key_objects=list(doc.plan.key_objects) if doc.plan.key_objects is not None else None,
        schema_version=doc.schema_version,
        _document=doc,
    )
    return card


def bt_card_to_document(card: BTCard) -> RegistryDocument:
    """Split façade into authoritative plan / experience / diagnostic records."""
    if card._document is not None:
        # Prefer refreshing from façade fields so legacy mutations are captured.
        pass
    created = card.created_at
    prior_plan = card._document.plan if card._document is not None else None
    plan = PlanRecord(
        plan_id=card.bt_id,
        domain_id=card.domain_id or "UNKNOWN",
        btml_path=card.btml_path,
        goal_predicates=(
            set(card.goal_predicates) if card.goal_predicates is not None else None
        ),
        node_signature=set(card.node_signature or []),
        nl_description=card.nl_description or "",
        key_objects=list(card.key_objects) if card.key_objects is not None else None,
        provenance=(
            prior_plan.provenance
            if prior_plan is not None
            else plan_provenance_for_new_registration(card.domain_id, created)
        ),
        created_at=card.created_at,
        updated_at=card.updated_at,
        metadata=dict(prior_plan.metadata) if prior_plan is not None else {},
        representation_type=prior_plan.representation_type if prior_plan else "BTML",
        artifact_path=(
            prior_plan.resolved_artifact_path() if prior_plan else card.btml_path
        ),
        lifecycle_state=prior_plan.lifecycle_state if prior_plan else "ACTIVE",
        source_kind=prior_plan.source_kind if prior_plan else "PLANNED",
        parent_plan_id=prior_plan.parent_plan_id if prior_plan else None,
        artifact_hash=prior_plan.artifact_hash if prior_plan else None,
    )
    experiences: list[ExperienceRecord] = []
    diagnostics: list[DiagnosticAnnotation] = []
    prior_diags = {
        d.execution_id: d for d in (card._document.diagnostics if card._document else [])
    }
    for rec in card.execution_history:
        experiences.append(
            ExperienceRecord(
                execution_id=rec.run_id,
                plan_id=card.bt_id,
                domain_id=card.domain_id,
                outcome=rec.outcome,
                merit_score=rec.merit_score,
                timestamp=rec.timestamp,
                provenance=observed_execution_provenance(
                    card.domain_id, created_at=rec.timestamp
                ),
            )
        )
        if rec.root_cause is not None:
            prior = prior_diags.get(rec.run_id)
            diagnostics.append(
                DiagnosticAnnotation(
                    annotation_id=(
                        prior.annotation_id if prior is not None else f"compat-{rec.run_id}"
                    ),
                    execution_id=rec.run_id,
                    plan_id=card.bt_id,
                    diagnostic_system=(
                        prior.diagnostic_system if prior is not None else "compatibility_view"
                    ),
                    diagnostic_version=(
                        prior.diagnostic_version if prior is not None else "compat"
                    ),
                    root_cause=rec.root_cause,
                    causal_status=(prior.causal_status if prior is not None else None),
                    timestamp=rec.timestamp,
                    provenance=diagnostic_provenance(
                        card.domain_id, created_at=rec.timestamp
                    ),
                    metadata={"compatibility_projection": True},
                )
            )
    doc = RegistryDocument(
        schema_version=(
            card._document.schema_version
            if card._document is not None
            else SCHEMA_VERSION_DOCUMENT_CURRENT
        ),
        plan=plan,
        experiences=experiences,
        diagnostics=diagnostics,
        repair_lineage=(
            list(card._document.repair_lineage) if card._document is not None else []
        ),
    )
    validate_document(doc)
    return doc


def bt_card_to_dict(card: BTCard) -> dict[str, Any]:
    """Serialize authoritative R1 document (deterministic key order via to_dict)."""
    doc = bt_card_to_document(card)
    return doc.to_dict()


def bt_card_from_dict(data: dict[str, Any]) -> BTCard:
    doc = document_from_payload(data)
    validate_document(doc)
    return document_to_bt_card(doc)


def recompute_success_rate(card: BTCard) -> float:
    """Derived planning statistic from experience outcomes only (ignores root_cause)."""
    if not card.execution_history:
        card.success_rate = 0.0
        return card.success_rate
    successes = sum(1 for x in card.execution_history if x.outcome == "SUCCESS")
    card.success_rate = successes / len(card.execution_history)
    return card.success_rate
