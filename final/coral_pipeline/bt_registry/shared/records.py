"""Authoritative Registry records (R1 + v2 plan fields / repair lineage)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Set

from bt_registry.shared.plan_schema import (
    LIFECYCLE_DEFAULT_LEGACY,
    LIFECYCLE_STATES,
    REPAIR_LINEAGE_CAUSAL_USAGE,
    REPRESENTATION_BTML,
    REPRESENTATION_TYPES,
    SOURCE_DEFAULT_LEGACY,
    SOURCE_KINDS,
)
from bt_registry.shared.provenance import (
    DOMAIN_UNKNOWN,
    SCHEMA_VERSION_DOCUMENT_CURRENT,
    SCHEMA_VERSION_DOCUMENT_V1,
    SOURCE_DIAGNOSTIC_HISTORY,
    SOURCE_LEGACY_IMPORTED,
    SOURCE_OBSERVED_EXECUTION,
    TRUST_FORBIDDEN_CAUSAL,
    RegistryProvenance,
    make_provenance,
)


@dataclass
class PlanRecord:
    """Reusable plan/template — not a causal conclusion.

    Schema v2 adds representation-neutral artifact fields. Legacy v1 payloads
    with only ``btml_path`` deserialize with ``representation_type=BTML`` and
    ``artifact_path`` resolved from ``btml_path``.
    """

    plan_id: str
    domain_id: str
    btml_path: str
    goal_predicates: Optional[Set[str]]
    node_signature: Set[str]  # planning fingerprint only
    nl_description: str
    key_objects: Optional[List[str]]
    provenance: RegistryProvenance
    created_at: datetime
    updated_at: datetime
    metadata: Dict[str, Any] = field(default_factory=dict)
    # --- schema v2 (defaults preserve legacy retrieval behavior) ---
    representation_type: str = REPRESENTATION_BTML
    artifact_path: str = ""
    lifecycle_state: str = LIFECYCLE_DEFAULT_LEGACY
    source_kind: str = SOURCE_DEFAULT_LEGACY
    parent_plan_id: Optional[str] = None
    artifact_hash: Optional[str] = None

    def resolved_artifact_path(self) -> str:
        """Canonical on-disk artifact path (v2 ``artifact_path`` or legacy ``btml_path``)."""
        return (self.artifact_path or self.btml_path or "").strip()

    def sync_path_aliases(self) -> None:
        """Keep legacy ``btml_path`` aligned with ``artifact_path`` for BTML records."""
        path = self.resolved_artifact_path()
        self.artifact_path = path
        if self.representation_type == REPRESENTATION_BTML:
            self.btml_path = path

    def to_dict(self) -> Dict[str, Any]:
        self.sync_path_aliases()
        payload: Dict[str, Any] = {
            "plan_id": self.plan_id,
            "domain_id": self.domain_id,
            "goal_predicates": (
                sorted(self.goal_predicates) if self.goal_predicates is not None else None
            ),
            "node_signature": sorted(self.node_signature),
            "nl_description": self.nl_description,
            "key_objects": list(self.key_objects) if self.key_objects is not None else None,
            "provenance": self.provenance.to_dict(),
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "metadata": dict(self.metadata),
            "representation_type": self.representation_type,
            "artifact_path": self.artifact_path,
            "lifecycle_state": self.lifecycle_state,
            "source_kind": self.source_kind,
            "parent_plan_id": self.parent_plan_id,
            "artifact_hash": self.artifact_hash,
        }
        # Legacy alias: BTML records always emit btml_path for v1 readers.
        if self.representation_type == REPRESENTATION_BTML:
            payload["btml_path"] = self.btml_path
        elif self.btml_path:
            payload["btml_path"] = self.btml_path
        return payload

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PlanRecord":
        raw_goal = data.get("goal_predicates")
        raw_objs = data.get("key_objects")
        legacy_btml = str(data.get("btml_path") or "").strip()
        artifact_path = str(data.get("artifact_path") or legacy_btml).strip()
        representation = str(
            data.get("representation_type") or REPRESENTATION_BTML
        ).strip()
        lifecycle = str(
            data.get("lifecycle_state") or LIFECYCLE_DEFAULT_LEGACY
        ).strip()
        source = str(data.get("source_kind") or SOURCE_DEFAULT_LEGACY).strip()
        parent = data.get("parent_plan_id")
        record = cls(
            plan_id=str(data["plan_id"]),
            domain_id=str(data.get("domain_id") or DOMAIN_UNKNOWN),
            btml_path=legacy_btml or artifact_path,
            goal_predicates=set(raw_goal) if raw_goal is not None else None,
            node_signature=set(data.get("node_signature") or []),
            nl_description=str(data.get("nl_description") or ""),
            key_objects=list(raw_objs) if raw_objs is not None else None,
            provenance=RegistryProvenance.from_dict(data["provenance"]),
            created_at=datetime.fromisoformat(str(data["created_at"])),
            updated_at=datetime.fromisoformat(str(data["updated_at"])),
            metadata=dict(data.get("metadata") or {}),
            representation_type=representation,
            artifact_path=artifact_path,
            lifecycle_state=lifecycle,
            source_kind=source,
            parent_plan_id=(str(parent) if parent is not None else None),
            artifact_hash=(
                str(data["artifact_hash"]) if data.get("artifact_hash") is not None else None
            ),
        )
        record.sync_path_aliases()
        return record


@dataclass
class RepairLineageRecord:
    """Observational repair provenance — NOT BTRACE causal evidence.

    ``causal_usage`` is always ``FORBIDDEN_CAUSAL``. The Registry may persist
    this record for audit and future writeback workflows. BTRACE hypothesis
    discovery, intervention generation, replay, and AC tests MUST NOT consume
    repair lineage fields.
    """

    repair_id: str
    parent_plan_id: str
    child_plan_id: str
    timestamp: datetime
    provenance: RegistryProvenance
    causal_usage: str = REPAIR_LINEAGE_CAUSAL_USAGE
    parent_execution_id: Optional[str] = None
    child_execution_id: Optional[str] = None
    diagnosis_id: Optional[str] = None
    diagnosis_artifact_path: Optional[str] = None
    trace_run_id: Optional[str] = None
    causal_hypothesis_id: Optional[str] = None
    causal_status: Optional[str] = None
    intervention_kind: Optional[str] = None
    structural_intervention_refs: List[str] = field(default_factory=list)
    kios_invoke_fingerprint: Optional[str] = None
    kios_response_fingerprint: Optional[str] = None
    validation_outcome: Optional[str] = None
    execution_outcome: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.causal_usage != REPAIR_LINEAGE_CAUSAL_USAGE:
            raise ValueError(
                f"RepairLineageRecord.causal_usage must be {REPAIR_LINEAGE_CAUSAL_USAGE!r}"
            )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "repair_id": self.repair_id,
            "parent_plan_id": self.parent_plan_id,
            "child_plan_id": self.child_plan_id,
            "parent_execution_id": self.parent_execution_id,
            "child_execution_id": self.child_execution_id,
            "diagnosis_id": self.diagnosis_id,
            "diagnosis_artifact_path": self.diagnosis_artifact_path,
            "trace_run_id": self.trace_run_id,
            "causal_hypothesis_id": self.causal_hypothesis_id,
            "causal_status": self.causal_status,
            "intervention_kind": self.intervention_kind,
            "structural_intervention_refs": list(self.structural_intervention_refs or []),
            "kios_invoke_fingerprint": self.kios_invoke_fingerprint,
            "kios_response_fingerprint": self.kios_response_fingerprint,
            "validation_outcome": self.validation_outcome,
            "execution_outcome": self.execution_outcome,
            "causal_usage": self.causal_usage,
            "timestamp": self.timestamp.isoformat(),
            "provenance": self.provenance.to_dict(),
            "metadata": dict(self.metadata or {}),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RepairLineageRecord":
        return cls(
            repair_id=str(data["repair_id"]),
            parent_plan_id=str(data["parent_plan_id"]),
            child_plan_id=str(data["child_plan_id"]),
            parent_execution_id=(
                str(data["parent_execution_id"])
                if data.get("parent_execution_id") is not None
                else None
            ),
            child_execution_id=(
                str(data["child_execution_id"])
                if data.get("child_execution_id") is not None
                else None
            ),
            diagnosis_id=(
                str(data["diagnosis_id"]) if data.get("diagnosis_id") is not None else None
            ),
            diagnosis_artifact_path=(
                str(data["diagnosis_artifact_path"])
                if data.get("diagnosis_artifact_path") is not None
                else None
            ),
            trace_run_id=(
                str(data["trace_run_id"]) if data.get("trace_run_id") is not None else None
            ),
            causal_hypothesis_id=(
                str(data["causal_hypothesis_id"])
                if data.get("causal_hypothesis_id") is not None
                else None
            ),
            causal_status=(
                str(data["causal_status"]) if data.get("causal_status") is not None else None
            ),
            intervention_kind=(
                str(data["intervention_kind"])
                if data.get("intervention_kind") is not None
                else None
            ),
            structural_intervention_refs=list(data.get("structural_intervention_refs") or []),
            kios_invoke_fingerprint=(
                str(data["kios_invoke_fingerprint"])
                if data.get("kios_invoke_fingerprint") is not None
                else None
            ),
            kios_response_fingerprint=(
                str(data["kios_response_fingerprint"])
                if data.get("kios_response_fingerprint") is not None
                else None
            ),
            validation_outcome=(
                str(data["validation_outcome"])
                if data.get("validation_outcome") is not None
                else None
            ),
            execution_outcome=(
                str(data["execution_outcome"])
                if data.get("execution_outcome") is not None
                else None
            ),
            causal_usage=str(data.get("causal_usage") or REPAIR_LINEAGE_CAUSAL_USAGE),
            timestamp=datetime.fromisoformat(str(data["timestamp"])),
            provenance=RegistryProvenance.from_dict(data["provenance"]),
            metadata=dict(data.get("metadata") or {}),
        )


@dataclass
class ExperienceRecord:
    """Observed execution of a plan — planning statistics only."""

    execution_id: str
    plan_id: str
    domain_id: str
    outcome: str
    timestamp: datetime
    provenance: RegistryProvenance
    merit_score: Optional[float] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "execution_id": self.execution_id,
            "plan_id": self.plan_id,
            "domain_id": self.domain_id,
            "outcome": self.outcome,
            "merit_score": self.merit_score,
            "timestamp": self.timestamp.isoformat(),
            "provenance": self.provenance.to_dict(),
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ExperienceRecord":
        return cls(
            execution_id=str(data["execution_id"]),
            plan_id=str(data["plan_id"]),
            domain_id=str(data.get("domain_id") or DOMAIN_UNKNOWN),
            outcome=str(data["outcome"]),
            merit_score=(
                float(data["merit_score"]) if data.get("merit_score") is not None else None
            ),
            timestamp=datetime.fromisoformat(str(data["timestamp"])),
            provenance=RegistryProvenance.from_dict(data["provenance"]),
            metadata=dict(data.get("metadata") or {}),
        )


@dataclass
class DiagnosticAnnotation:
    """Non-authoritative diagnostic conclusion about an execution.

    Forbidden from retrieval scoring and BTRACE causal payloads.
    """

    annotation_id: str
    execution_id: str
    plan_id: str
    diagnostic_system: str
    diagnostic_version: str
    timestamp: datetime
    provenance: RegistryProvenance
    root_cause: Optional[str] = None
    causal_status: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "annotation_id": self.annotation_id,
            "execution_id": self.execution_id,
            "plan_id": self.plan_id,
            "diagnostic_system": self.diagnostic_system,
            "diagnostic_version": self.diagnostic_version,
            "root_cause": self.root_cause,
            "causal_status": self.causal_status,
            "timestamp": self.timestamp.isoformat(),
            "provenance": self.provenance.to_dict(),
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "DiagnosticAnnotation":
        return cls(
            annotation_id=str(data["annotation_id"]),
            execution_id=str(data["execution_id"]),
            plan_id=str(data["plan_id"]),
            diagnostic_system=str(data["diagnostic_system"]),
            diagnostic_version=str(data.get("diagnostic_version") or "unknown"),
            root_cause=(
                str(data["root_cause"]) if data.get("root_cause") is not None else None
            ),
            causal_status=(
                str(data["causal_status"]) if data.get("causal_status") is not None else None
            ),
            timestamp=datetime.fromisoformat(str(data["timestamp"])),
            provenance=RegistryProvenance.from_dict(data["provenance"]),
            metadata=dict(data.get("metadata") or {}),
        )


@dataclass
class RegistryDocument:
    """Single-source-of-truth envelope for one plan + its experience/diagnostics."""

    schema_version: int
    plan: PlanRecord
    experiences: List[ExperienceRecord] = field(default_factory=list)
    diagnostics: List[DiagnosticAnnotation] = field(default_factory=list)
    repair_lineage: List[RepairLineageRecord] = field(default_factory=list)

    def derived_success_rate(self) -> float:
        if not self.experiences:
            return 0.0
        successes = sum(1 for e in self.experiences if e.outcome == "SUCCESS")
        return successes / len(self.experiences)

    def diagnostic_for_execution(self, execution_id: str) -> Optional[DiagnosticAnnotation]:
        matches = [d for d in self.diagnostics if d.execution_id == execution_id]
        if not matches:
            return None
        return sorted(
            matches,
            key=lambda d: (d.timestamp.isoformat(), d.annotation_id),
        )[-1]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": int(self.schema_version),
            "plan": self.plan.to_dict(),
            "experiences": [e.to_dict() for e in self.experiences],
            "diagnostics": [d.to_dict() for d in self.diagnostics],
            "repair_lineage": [r.to_dict() for r in self.repair_lineage],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RegistryDocument":
        return cls(
            schema_version=int(data["schema_version"]),
            plan=PlanRecord.from_dict(data["plan"]),
            experiences=[ExperienceRecord.from_dict(e) for e in (data.get("experiences") or [])],
            diagnostics=[
                DiagnosticAnnotation.from_dict(d) for d in (data.get("diagnostics") or [])
            ],
            repair_lineage=[
                RepairLineageRecord.from_dict(r) for r in (data.get("repair_lineage") or [])
            ],
        )


def legacy_import_provenance(domain_id: str, *, created_at: datetime) -> RegistryProvenance:
    return make_provenance(
        source_type=SOURCE_LEGACY_IMPORTED,
        domain_id=domain_id or DOMAIN_UNKNOWN,
        created_by="bt_registry.legacy_loader",
        created_at=created_at,
        metadata={"migrated_from": "BTCard_v0"},
    )


def observed_execution_provenance(domain_id: str, *, created_at: datetime) -> RegistryProvenance:
    return make_provenance(
        source_type=SOURCE_OBSERVED_EXECUTION,
        domain_id=domain_id,
        created_at=created_at,
    )


def diagnostic_provenance(domain_id: str, *, created_at: datetime) -> RegistryProvenance:
    return make_provenance(
        source_type=SOURCE_DIAGNOSTIC_HISTORY,
        domain_id=domain_id,
        created_at=created_at,
        trust_class=TRUST_FORBIDDEN_CAUSAL,
    )


def repair_lineage_provenance(domain_id: str, *, created_at: datetime) -> RegistryProvenance:
    """Provenance for repair lineage rows — always FORBIDDEN_CAUSAL."""
    return make_provenance(
        source_type=SOURCE_DIAGNOSTIC_HISTORY,
        domain_id=domain_id,
        created_at=created_at,
        trust_class=TRUST_FORBIDDEN_CAUSAL,
        created_by="bt_registry.repair_lineage",
        metadata={"record_type": "repair_lineage"},
    )
