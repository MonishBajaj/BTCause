"""Integration DTOs for KIOS ↔ Registry adapters (P9.2)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set

from bt_registry.shared.plan_schema import REPRESENTATION_KIOS_JSON

# Stable domain identifier for KIOS assembly tasks (not inferred from scenario names).
KIOS_DOMAIN_ID = "kios_lab"

LookupStatus = str  # HIT | MISS | INVALID_ARTIFACT


@dataclass(frozen=True)
class KIOSRegistryQuery:
    """Representation-neutral Registry lookup request derived from a KIOS task."""

    goal_predicates: Set[str]
    nl_description: str
    key_objects: List[str]
    domain_id: str = KIOS_DOMAIN_ID
    representation_type: str = REPRESENTATION_KIOS_JSON
    threshold: float = 0.6
    allow_cross_domain: bool = False
    include_candidates: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "goal_predicates": sorted(self.goal_predicates),
            "nl_description": self.nl_description,
            "key_objects": list(self.key_objects),
            "domain_id": self.domain_id,
            "representation_type": self.representation_type,
            "threshold": self.threshold,
            "allow_cross_domain": self.allow_cross_domain,
            "include_candidates": self.include_candidates,
        }


@dataclass
class KiosPlanLoadMetadata:
    """Safe plan metadata for orchestrator logging — excludes FORBIDDEN_CAUSAL fields."""

    plan_id: str
    domain_id: str
    representation_type: str
    lifecycle_state: str
    source_kind: str
    artifact_path: str
    artifact_hash: Optional[str]
    parent_plan_id: Optional[str]
    goal_predicates: Optional[Set[str]]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "plan_id": self.plan_id,
            "domain_id": self.domain_id,
            "representation_type": self.representation_type,
            "lifecycle_state": self.lifecycle_state,
            "source_kind": self.source_kind,
            "artifact_path": self.artifact_path,
            "artifact_hash": self.artifact_hash,
            "parent_plan_id": self.parent_plan_id,
            "goal_predicates": (
                sorted(self.goal_predicates) if self.goal_predicates is not None else None
            ),
        }


@dataclass
class KIOSRegistryLookupResult:
    status: LookupStatus
    plan_id: Optional[str] = None
    tree: Optional[Dict[str, Any]] = None
    structural_score: Optional[float] = None
    combined_score: Optional[float] = None
    plan_metadata: Optional[KiosPlanLoadMetadata] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "plan_id": self.plan_id,
            "tree": self.tree is not None,
            "structural_score": self.structural_score,
            "combined_score": self.combined_score,
            "plan_metadata": (
                self.plan_metadata.to_dict() if self.plan_metadata is not None else None
            ),
            "error": self.error,
        }


@dataclass
class KiosExecutionPayload:
    """Machine-facing KIOS execution input — tree + task only (no Registry diagnostics)."""

    target: str
    initial_world_state: Dict[str, Any]
    behavior_tree: Dict[str, Any]
    plan_id: Optional[str] = None
    plan_metadata: Optional[KiosPlanLoadMetadata] = None
    provenance_log: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "target": self.target,
            "initial_world_state": self.initial_world_state,
            "behavior_tree": self.behavior_tree,
            "plan_id": self.plan_id,
            "plan_metadata": (
                self.plan_metadata.to_dict() if self.plan_metadata is not None else None
            ),
            "provenance_log": dict(self.provenance_log),
        }


GenerationStatus = str  # GENERATED | GENERATION_FAILED | INVALID_GENERATION | UNAVAILABLE


@dataclass
class KIOSGenerationResult:
    """Normalized output from the KIOS initial-generation adapter (P9.3)."""

    status: GenerationStatus
    tree: Optional[Dict[str, Any]] = None
    generation_run_id: Optional[str] = None
    generator_metadata: Dict[str, Any] = field(default_factory=dict)
    raw_generator_output: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "tree": self.tree is not None,
            "generation_run_id": self.generation_run_id,
            "generator_metadata": dict(self.generator_metadata),
            "raw_generator_output": self.raw_generator_output is not None,
            "error": self.error,
        }


@dataclass
class KIOSTreeValidationResult:
    """Structural validation for registration (not execution success)."""

    valid: bool
    checks: Dict[str, bool] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
    normalized_tree: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "valid": self.valid,
            "checks": dict(self.checks),
            "errors": list(self.errors),
            "normalized_tree": self.normalized_tree is not None,
        }


ProvisionStatus = str  # REGISTRY_HIT | GENERATED_CANDIDATE | MISS_GENERATION_FAILED | ...


@dataclass
class KIOSRegistryProvisionResult:
    """Result of get_or_generate_kios_tree (P9.3) — stops before execution."""

    status: ProvisionStatus
    tree: Optional[Dict[str, Any]] = None
    plan_id: Optional[str] = None
    source: Optional[str] = None  # registry | generated
    lookup: Optional[KIOSRegistryLookupResult] = None
    validation: Optional[KIOSTreeValidationResult] = None
    generation: Optional[KIOSGenerationResult] = None
    plan_metadata: Optional[KiosPlanLoadMetadata] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "tree": self.tree is not None,
            "plan_id": self.plan_id,
            "source": self.source,
            "lookup": self.lookup.to_dict() if self.lookup is not None else None,
            "validation": self.validation.to_dict() if self.validation is not None else None,
            "generation": self.generation.to_dict() if self.generation is not None else None,
            "plan_metadata": (
                self.plan_metadata.to_dict() if self.plan_metadata is not None else None
            ),
            "error": self.error,
        }


TaskExecutionStatus = str


@dataclass
class KIOSTaskExecutionResult:
    """Provision → execute → writeback/diagnosis result (P9.4)."""

    status: TaskExecutionStatus
    provisioning_status: Optional[str] = None
    execution_status: Optional[str] = None
    mission_outcome: Optional[str] = None
    plan_id: Optional[str] = None
    lifecycle_before: Optional[str] = None
    lifecycle_after: Optional[str] = None
    tree: Optional[Dict[str, Any]] = None
    execution_result: Optional[Any] = None
    diagnosis: Optional[Any] = None
    human_explanation: Optional[Dict[str, Any]] = None
    diagnosis_artifact_refs: Dict[str, str] = field(default_factory=dict)
    provision: Optional[KIOSRegistryProvisionResult] = None
    writeback: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "provisioning_status": self.provisioning_status,
            "execution_status": self.execution_status,
            "mission_outcome": self.mission_outcome,
            "plan_id": self.plan_id,
            "lifecycle_before": self.lifecycle_before,
            "lifecycle_after": self.lifecycle_after,
            "tree": self.tree is not None,
            "execution_result": (
                self.execution_result.to_dict()
                if hasattr(self.execution_result, "to_dict")
                else None
            ),
            "diagnosis": self.diagnosis is not None,
            "human_explanation": self.human_explanation,
            "diagnosis_artifact_refs": dict(self.diagnosis_artifact_refs),
            "provision": self.provision.to_dict() if self.provision is not None else None,
            "writeback": dict(self.writeback or {}),
            "error": self.error,
        }


RepairGenerationStatus = str
RepairOutcomeStatus = str
MAX_REPAIR_ATTEMPTS = 1


@dataclass
class KIOSRepairGenerationResult:
    status: RepairGenerationStatus
    repaired_tree: Optional[Dict[str, Any]] = None
    original_plan_id: Optional[str] = None
    original_tree: Optional[Dict[str, Any]] = None
    diagnosis_reference: Optional[str] = None
    repair_run_id: Optional[str] = None
    repair_metadata: Dict[str, Any] = field(default_factory=dict)
    raw_repair_output: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "repaired_tree": self.repaired_tree is not None,
            "original_plan_id": self.original_plan_id,
            "diagnosis_reference": self.diagnosis_reference,
            "repair_run_id": self.repair_run_id,
            "repair_metadata": dict(self.repair_metadata),
            "error": self.error,
        }


@dataclass
class InMemoryRepairProvenance:
    parent_plan_id: Optional[str]
    diagnosis_id: Optional[str]
    forwarded_hypothesis_ids: List[str] = field(default_factory=list)
    causal_statuses: Dict[str, str] = field(default_factory=dict)
    intervention_types: Dict[str, str] = field(default_factory=dict)
    guidance_status: Optional[str] = None
    repair_run_id: Optional[str] = None
    validation_passed: Optional[bool] = None
    repair_execution_status: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "parent_plan_id": self.parent_plan_id,
            "diagnosis_id": self.diagnosis_id,
            "forwarded_hypothesis_ids": list(self.forwarded_hypothesis_ids),
            "causal_statuses": dict(self.causal_statuses),
            "intervention_types": dict(self.intervention_types),
            "guidance_status": self.guidance_status,
            "repair_run_id": self.repair_run_id,
            "validation_passed": self.validation_passed,
            "repair_execution_status": self.repair_execution_status,
        }


@dataclass
class KIOSRepairOutcome:
    status: RepairOutcomeStatus
    parent_plan_id: Optional[str] = None
    diagnosis: Optional[Any] = None
    original_execution: Optional[Any] = None
    repair_generation: Optional[KIOSRepairGenerationResult] = None
    repair_validation: Optional[KIOSTreeValidationResult] = None
    repair_execution: Optional[Any] = None
    repaired_tree: Optional[Dict[str, Any]] = None
    provenance: Optional[InMemoryRepairProvenance] = None
    repair_run_id: Optional[str] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "parent_plan_id": self.parent_plan_id,
            "diagnosis": self.diagnosis is not None,
            "repair_generation": (
                self.repair_generation.to_dict() if self.repair_generation else None
            ),
            "repair_validation": (
                self.repair_validation.to_dict() if self.repair_validation else None
            ),
            "repair_execution": (
                self.repair_execution.to_dict()
                if hasattr(self.repair_execution, "to_dict")
                else None
            ),
            "repaired_tree": self.repaired_tree is not None,
            "provenance": self.provenance.to_dict() if self.provenance else None,
            "error": self.error,
        }


@dataclass
class KIOSTaskRepairExecutionResult:
    """P9.5 wrapper over P9.4 task result plus optional bounded repair outcome."""

    base: KIOSTaskExecutionResult
    repair: Optional[KIOSRepairOutcome] = None
    status: str = ""
    repair_attempts: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "repair_attempts": self.repair_attempts,
            "base": self.base.to_dict(),
            "repair": self.repair.to_dict() if self.repair else None,
        }


RepairPersistenceStatus = str


@dataclass
class KIOSRepairPersistenceResult:
    """Registry writeback for a successful P9.5 repair (P9.6)."""

    status: RepairPersistenceStatus
    parent_plan_id: Optional[str] = None
    child_plan_id: Optional[str] = None
    parent_lifecycle_after: Optional[str] = None
    child_lifecycle: Optional[str] = None
    child_artifact_path: Optional[str] = None
    child_artifact_hash: Optional[str] = None
    lineage_record_id: Optional[str] = None
    artifact_identical_to_parent: bool = False
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "parent_plan_id": self.parent_plan_id,
            "child_plan_id": self.child_plan_id,
            "parent_lifecycle_after": self.parent_lifecycle_after,
            "child_lifecycle": self.child_lifecycle,
            "child_artifact_path": self.child_artifact_path,
            "child_artifact_hash": self.child_artifact_hash,
            "lineage_record_id": self.lineage_record_id,
            "artifact_identical_to_parent": self.artifact_identical_to_parent,
            "error": self.error,
        }


@dataclass
class KIOSClosedLoopResult:
    """P9.6 wrapper: P9.5 repair execution + optional Registry persistence."""

    task: KIOSTaskRepairExecutionResult
    persistence: Optional[KIOSRepairPersistenceResult] = None
    status: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "task": self.task.to_dict(),
            "persistence": self.persistence.to_dict() if self.persistence else None,
        }
