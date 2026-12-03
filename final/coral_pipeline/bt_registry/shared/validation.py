"""Write-time validation for Registry R1/v2 records."""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Set

from bt_registry.shared.plan_schema import (
    EXPECTED_EXTENSIONS,
    LIFECYCLE_STATES,
    REPAIR_LINEAGE_CAUSAL_USAGE,
    REPRESENTATION_TYPES,
    SOURCE_KINDS,
)
from bt_registry.shared.provenance import (
    DOMAIN_UNKNOWN,
    SCHEMA_VERSION_CURRENT,
    SCHEMA_VERSION_DOCUMENT_V1,
    SCHEMA_VERSION_DOCUMENT_V2,
    SOURCE_TYPES,
    TRUST_CLASSES,
    TRUST_FORBIDDEN_CAUSAL,
)
from bt_registry.shared.records import (
    DiagnosticAnnotation,
    ExperienceRecord,
    PlanRecord,
    RegistryDocument,
    RepairLineageRecord,
)

VALID_OUTCOMES = frozenset({"SUCCESS", "FAILURE"})


class RegistryValidationError(ValueError):
    """Malformed Registry record rejected at write/read boundary."""


def validate_representation_path(representation_type: str, artifact_path: str) -> None:
    """Reject obviously mismatched representation/extension pairs."""
    if representation_type not in REPRESENTATION_TYPES:
        raise RegistryValidationError(f"unknown representation_type: {representation_type}")
    path = str(artifact_path or "").strip()
    if not path:
        raise RegistryValidationError("artifact_path must be non-empty")
    suffix = Path(path).suffix.lower()
    allowed = EXPECTED_EXTENSIONS[representation_type]
    if suffix and suffix not in allowed:
        raise RegistryValidationError(
            f"representation {representation_type} incompatible with extension {suffix!r}; "
            f"expected one of {allowed}"
        )


def _require_nonempty(value, field: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise RegistryValidationError(f"{field} must be non-empty")
    return text


def validate_plan(plan: PlanRecord) -> None:
    _require_nonempty(plan.plan_id, "plan_id")
    domain = _require_nonempty(plan.domain_id, "domain_id")
    path = _require_nonempty(plan.resolved_artifact_path(), "artifact_path")
    if plan.representation_type not in REPRESENTATION_TYPES:
        raise RegistryValidationError(f"invalid representation_type: {plan.representation_type}")
    if plan.lifecycle_state not in LIFECYCLE_STATES:
        raise RegistryValidationError(f"invalid lifecycle_state: {plan.lifecycle_state}")
    if plan.source_kind not in SOURCE_KINDS:
        raise RegistryValidationError(f"invalid source_kind: {plan.source_kind}")
    try:
        validate_representation_path(plan.representation_type, path)
    except RegistryValidationError:
        # Allow paths without extension at validation time (pre-write temp paths)
        if Path(path).suffix:
            raise
    if plan.goal_predicates is not None:
        if not isinstance(plan.goal_predicates, set):
            raise RegistryValidationError("goal_predicates must be a set or None")
        for pred in plan.goal_predicates:
            if not str(pred).strip():
                raise RegistryValidationError("goal_predicates entries must be non-empty")
    if not isinstance(plan.node_signature, set):
        raise RegistryValidationError("node_signature must be a set")
    if plan.provenance.domain_id != domain and domain != DOMAIN_UNKNOWN:
        if plan.provenance.domain_id not in (domain, DOMAIN_UNKNOWN):
            raise RegistryValidationError("plan provenance domain_id mismatch")
    if plan.provenance.schema_version != SCHEMA_VERSION_CURRENT:
        if plan.provenance.schema_version > SCHEMA_VERSION_CURRENT:
            raise RegistryValidationError(
                f"unsupported provenance schema_version: {plan.provenance.schema_version}"
            )
    plan.sync_path_aliases()


def validate_repair_lineage(record: RepairLineageRecord) -> None:
    _require_nonempty(record.repair_id, "repair_id")
    _require_nonempty(record.parent_plan_id, "parent_plan_id")
    _require_nonempty(record.child_plan_id, "child_plan_id")
    if record.causal_usage != REPAIR_LINEAGE_CAUSAL_USAGE:
        raise RegistryValidationError(
            f"repair lineage causal_usage must be {REPAIR_LINEAGE_CAUSAL_USAGE!r}"
        )
    if record.provenance.trust_class != TRUST_FORBIDDEN_CAUSAL:
        raise RegistryValidationError("repair lineage provenance must be FORBIDDEN_CAUSAL")
    if record.provenance.source_type not in SOURCE_TYPES:
        raise RegistryValidationError("invalid repair lineage provenance source_type")


def validate_experience(exp: ExperienceRecord, *, plan: Optional[PlanRecord] = None) -> None:
    _require_nonempty(exp.execution_id, "execution_id")
    _require_nonempty(exp.plan_id, "plan_id")
    _require_nonempty(exp.domain_id, "domain_id")
    if exp.outcome not in VALID_OUTCOMES:
        raise RegistryValidationError(f"invalid outcome: {exp.outcome}")
    if "root_cause" in exp.metadata:
        raise RegistryValidationError(
            "root_cause must not be stored on ExperienceRecord; use DiagnosticAnnotation"
        )
    if plan is not None:
        if exp.plan_id != plan.plan_id:
            raise RegistryValidationError("experience plan_id does not match plan")
        if exp.domain_id != plan.domain_id and plan.domain_id != DOMAIN_UNKNOWN:
            raise RegistryValidationError("experience domain incompatible with plan")
    if exp.provenance.source_type not in SOURCE_TYPES:
        raise RegistryValidationError("invalid experience provenance source_type")


def validate_diagnostic(diag: DiagnosticAnnotation) -> None:
    _require_nonempty(diag.annotation_id, "annotation_id")
    _require_nonempty(diag.execution_id, "execution_id")
    _require_nonempty(diag.plan_id, "plan_id")
    _require_nonempty(diag.diagnostic_system, "diagnostic_system")
    _require_nonempty(diag.diagnostic_version, "diagnostic_version")
    if diag.provenance.source_type not in SOURCE_TYPES:
        raise RegistryValidationError("invalid diagnostic provenance source_type")
    if diag.provenance.trust_class not in TRUST_CLASSES:
        raise RegistryValidationError("invalid diagnostic trust_class")
    if diag.provenance.trust_class != TRUST_FORBIDDEN_CAUSAL:
        raise RegistryValidationError(
            "diagnostic annotations must use trust_class=FORBIDDEN_CAUSAL"
        )
    if diag.root_cause is not None and not str(diag.root_cause).strip():
        raise RegistryValidationError("root_cause if present must be non-empty")


def validate_document(doc: RegistryDocument, *, allow_dangling_experience: bool = False) -> None:
    if doc.schema_version > SCHEMA_VERSION_DOCUMENT_V2:
        raise RegistryValidationError(
            f"unsupported schema_version: {doc.schema_version}"
        )
    if doc.schema_version < SCHEMA_VERSION_DOCUMENT_V1:
        raise RegistryValidationError("schema_version must be >= 1 for RegistryDocument")
    validate_plan(doc.plan)
    plan_id = doc.plan.plan_id
    exec_ids: Set[str] = set()
    for exp in doc.experiences:
        validate_experience(exp, plan=doc.plan if not allow_dangling_experience else None)
        if exp.plan_id != plan_id:
            raise RegistryValidationError("experience references foreign plan_id")
        if exp.execution_id in exec_ids:
            raise RegistryValidationError(f"duplicate execution_id: {exp.execution_id}")
        exec_ids.add(exp.execution_id)
    for diag in doc.diagnostics:
        validate_diagnostic(diag)
        if diag.plan_id != plan_id:
            raise RegistryValidationError("diagnostic references foreign plan_id")
        if not allow_dangling_experience and diag.execution_id not in exec_ids:
            raise RegistryValidationError(
                f"diagnostic references missing execution_id: {diag.execution_id}"
            )
    for lineage in doc.repair_lineage:
        validate_repair_lineage(lineage)
        if lineage.parent_plan_id != plan_id and lineage.child_plan_id != plan_id:
            # lineage may reference child plan in a sibling document in future;
            # for same-document storage require parent matches this plan
            if lineage.parent_plan_id != plan_id:
                raise RegistryValidationError(
                    "repair lineage parent_plan_id must match document plan_id"
                )
