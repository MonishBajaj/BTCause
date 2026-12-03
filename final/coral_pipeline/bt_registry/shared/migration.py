"""Legacy BTCard JSON ↔ R1 RegistryDocument conversion."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Mapping, Optional
from uuid import uuid4

from bt_registry.shared.provenance import (
    SCHEMA_VERSION_CURRENT,
    SCHEMA_VERSION_DOCUMENT_CURRENT,
    SCHEMA_VERSION_DOCUMENT_V1,
    SCHEMA_VERSION_DOCUMENT_V2,
    SCHEMA_VERSION_LEGACY,
    SOURCE_GENERATED_UNVERIFIED,
    make_provenance,
)
from bt_registry.shared.records import (
    DiagnosticAnnotation,
    ExperienceRecord,
    PlanRecord,
    RegistryDocument,
    diagnostic_provenance,
    legacy_import_provenance,
    observed_execution_provenance,
)
from bt_registry.shared.validation import RegistryValidationError


def is_legacy_card_payload(data: Mapping[str, Any]) -> bool:
    if "schema_version" not in data:
        return "bt_id" in data and "plan" not in data
    return int(data.get("schema_version", SCHEMA_VERSION_LEGACY)) == SCHEMA_VERSION_LEGACY


def is_v1_document_payload(data: Mapping[str, Any]) -> bool:
    version = int(data.get("schema_version", -1))
    return version == SCHEMA_VERSION_DOCUMENT_V1 and "plan" in data


def is_v2_document_payload(data: Mapping[str, Any]) -> bool:
    version = int(data.get("schema_version", -1))
    return version == SCHEMA_VERSION_DOCUMENT_V2 and "plan" in data


def is_registry_document_payload(data: Mapping[str, Any]) -> bool:
    return is_v1_document_payload(data) or is_v2_document_payload(data)


def migrate_legacy_card_dict(data: Mapping[str, Any]) -> RegistryDocument:
    """Deterministic conversion of pre-R1 BTCard JSON → RegistryDocument."""
    if "bt_id" not in data:
        raise RegistryValidationError("legacy card missing bt_id")
    bt_id = str(data["bt_id"])
    domain_id = str(data.get("domain_id") or "UNKNOWN")
    created_at = datetime.fromisoformat(str(data["created_at"]))
    updated_at = datetime.fromisoformat(str(data["updated_at"]))
    raw_goal = data.get("goal_predicates")
    raw_objs = data.get("key_objects")

    plan = PlanRecord(
        plan_id=bt_id,
        domain_id=domain_id,
        btml_path=str(data["btml_path"]),
        goal_predicates=set(raw_goal) if raw_goal is not None else None,
        node_signature=set(data.get("node_signature") or []),
        nl_description=str(data.get("nl_description") or ""),
        key_objects=list(raw_objs) if raw_objs is not None else None,
        provenance=legacy_import_provenance(domain_id, created_at=created_at),
        created_at=created_at,
        updated_at=updated_at,
        metadata={"legacy_success_rate_field": data.get("success_rate")},
    )

    experiences: List[ExperienceRecord] = []
    diagnostics: List[DiagnosticAnnotation] = []
    for row in data.get("execution_history") or []:
        execution_id = str(row.get("run_id") or uuid4().hex)
        ts = datetime.fromisoformat(str(row["timestamp"]))
        outcome = str(row["outcome"])
        experiences.append(
            ExperienceRecord(
                execution_id=execution_id,
                plan_id=bt_id,
                domain_id=domain_id,
                outcome=outcome,
                merit_score=(
                    float(row["merit_score"]) if row.get("merit_score") is not None else None
                ),
                timestamp=ts,
                provenance=observed_execution_provenance(domain_id, created_at=ts),
                metadata={"legacy_imported": True},
            )
        )
        root_cause = row.get("root_cause")
        if root_cause is not None:
            diagnostics.append(
                DiagnosticAnnotation(
                    annotation_id=f"legacy-{execution_id}",
                    execution_id=execution_id,
                    plan_id=bt_id,
                    diagnostic_system="legacy_btcard",
                    diagnostic_version="v0",
                    root_cause=str(root_cause),
                    causal_status=None,
                    timestamp=ts,
                    provenance=diagnostic_provenance(domain_id, created_at=ts),
                    metadata={"legacy_imported": True},
                )
            )

    return RegistryDocument(
        schema_version=SCHEMA_VERSION_DOCUMENT_V1,
        plan=plan,
        experiences=experiences,
        diagnostics=diagnostics,
    )


def document_from_payload(data: Mapping[str, Any]) -> RegistryDocument:
    if is_registry_document_payload(data):
        version = int(data["schema_version"])
        if version > SCHEMA_VERSION_DOCUMENT_V2:
            raise RegistryValidationError(f"unsupported schema_version: {version}")
        return RegistryDocument.from_dict(dict(data))
    if is_legacy_card_payload(data):
        return migrate_legacy_card_dict(data)
    raise RegistryValidationError(
        "unrecognized Registry payload (need legacy BTCard or schema_version=1 document)"
    )


def plan_provenance_for_new_registration(domain_id: str, created_at: datetime):
    return make_provenance(
        source_type=SOURCE_GENERATED_UNVERIFIED,
        domain_id=domain_id,
        created_by="bt_registry.register_vh_tree",
        created_at=created_at,
    )
