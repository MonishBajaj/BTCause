"""Registry persistence for successful KIOS repairs (P9.6)."""

from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Mapping, Optional
from uuid import uuid4

from bt_registry.shared.plan_schema import LIFECYCLE_ACTIVE, SOURCE_REPAIRED
from bt_registry.shared.provenance import SCHEMA_VERSION_DOCUMENT_CURRENT
from bt_registry.shared.records import (
    ExperienceRecord,
    PlanRecord,
    RegistryDocument,
    RepairLineageRecord,
    observed_execution_provenance,
    repair_lineage_provenance,
)
from bt_registry.shared.validation import validate_document, validate_plan
from bt_registry.store.registry_store import load_document, save_document
from bt_registry.store.tree_storage import save_kios_json_to_library, stable_artifact_hash

from integration.kios_registry_loop.models import (
    KIOSRepairOutcome,
    KIOSRepairPersistenceResult,
    KIOSTaskExecutionResult,
)
from integration.kios_registry_loop.tree_adapter import build_kios_plan_metadata


def _remove_child_plan(cards_dir: str, plan_id: str) -> None:
    path = Path(cards_dir) / f"{plan_id}.json"
    if path.is_file():
        try:
            path.unlink()
        except OSError:
            pass


def _diagnosis_artifact_path(task_result: KIOSTaskExecutionResult) -> Optional[str]:
    refs = task_result.diagnosis_artifact_refs or {}
    return refs.get("step16_final_causal_diagnosis")


def _structural_refs_from_diagnosis(diagnosis: Any) -> list[str]:
    if diagnosis is None:
        return []
    structural = getattr(diagnosis, "structural_interventions", None) or []
    refs: list[str] = []
    for item in structural:
        if isinstance(item, dict):
            label = item.get("grounding_status") or item.get("status")
            node = item.get("node_name") or item.get("target_node")
            path = item.get("structural_path") or item.get("path")
            parts = [p for p in (label, node, path) if p]
            if parts:
                refs.append("|".join(str(p) for p in parts))
        elif item is not None:
            refs.append(str(item))
    return refs


def _build_lineage_metadata(
    *,
    repair_outcome: KIOSRepairOutcome,
    task_result: KIOSTaskExecutionResult,
    artifact_hash: str,
    artifact_identical_to_parent: bool,
) -> Dict[str, Any]:
    prov = repair_outcome.provenance
    diagnosis = repair_outcome.diagnosis
    meta: Dict[str, Any] = {
        "repair_run_id": repair_outcome.repair_run_id,
        "artifact_hash": artifact_hash,
        "artifact_identical_to_parent": artifact_identical_to_parent,
        "validation_passed": (
            prov.validation_passed if prov is not None else None
        ),
    }
    if prov is not None:
        meta["forwarded_hypothesis_ids"] = list(prov.forwarded_hypothesis_ids)
        meta["causal_statuses"] = dict(prov.causal_statuses)
        meta["intervention_types"] = dict(prov.intervention_types)
        meta["guidance_status"] = prov.guidance_status
    if diagnosis is not None:
        meta["final_btrace_status"] = getattr(diagnosis, "final_status", None)
        meta["diagnosis_id"] = getattr(diagnosis, "diagnosis_id", None)
        meta["trace_run_id"] = getattr(diagnosis, "trace_run_id", None)
        if getattr(diagnosis, "confirmed_root_cause", None) is not None:
            meta["confirmed_hypothesis_id"] = (
                diagnosis.confirmed_root_cause.hypothesis_id
                or diagnosis.confirmed_root_cause.cause_id
            )
    gen = repair_outcome.repair_generation
    if gen is not None and gen.repair_metadata:
        meta["repair_metadata"] = dict(gen.repair_metadata)
        if gen.repair_metadata.get("prompt_fingerprint"):
            meta["kios_invoke_fingerprint"] = gen.repair_metadata["prompt_fingerprint"]
    if task_result.writeback:
        meta["parent_failure_execution_id"] = task_result.writeback.get("execution_id")
    return meta


def _find_duplicate_child(
    parent_doc: RegistryDocument,
    *,
    repair_run_id: Optional[str],
    artifact_hash: str,
) -> Optional[RepairLineageRecord]:
    for record in parent_doc.repair_lineage:
        meta = record.metadata or {}
        if repair_run_id and meta.get("repair_run_id") == repair_run_id:
            return record
        if meta.get("artifact_hash") == artifact_hash and record.child_plan_id:
            return record
    return None


def register_successful_kios_repair(
    *,
    parent_plan: PlanRecord,
    target: str,
    initial_world_state: Mapping[str, Any],
    repair_outcome: KIOSRepairOutcome,
    task_result: KIOSTaskExecutionResult,
    cards_dir: str,
    trees_dir: str,
) -> KIOSRepairPersistenceResult:
    """Persist ACTIVE repaired child + RepairLineageRecord on parent.

  Only call when ``repair_outcome.status == REPAIR_EXECUTION_SUCCESS``.
    """
    parent_plan_id = parent_plan.plan_id
    if repair_outcome.status != "REPAIR_EXECUTION_SUCCESS":
        return KIOSRepairPersistenceResult(
            status="NO_SUCCESSFUL_REPAIR_TO_REGISTER",
            parent_plan_id=parent_plan_id,
        )
    if repair_outcome.repaired_tree is None or repair_outcome.repair_execution is None:
        return KIOSRepairPersistenceResult(
            status="NO_SUCCESSFUL_REPAIR_TO_REGISTER",
            parent_plan_id=parent_plan_id,
            error="missing repaired tree or execution",
        )

    parent_doc = load_document(cards_dir, parent_plan_id)
    if parent_doc is None:
        return KIOSRepairPersistenceResult(
            status="REPAIR_PERSISTENCE_FAILED",
            parent_plan_id=parent_plan_id,
            error=f"parent plan not found: {parent_plan_id}",
        )

    repaired_tree = repair_outcome.repaired_tree
    artifact_hash = stable_artifact_hash(
        representation_type=parent_plan.representation_type, tree=repaired_tree
    )
    artifact_identical = (
        parent_plan.artifact_hash is not None
        and parent_plan.artifact_hash == artifact_hash
    )

    duplicate = _find_duplicate_child(
        parent_doc,
        repair_run_id=repair_outcome.repair_run_id,
        artifact_hash=artifact_hash,
    )
    if duplicate is not None:
        return KIOSRepairPersistenceResult(
            status="DUPLICATE_REPAIR_ARTIFACT",
            parent_plan_id=parent_plan_id,
            child_plan_id=duplicate.child_plan_id,
            parent_lifecycle_after=parent_doc.plan.lifecycle_state,
            child_lifecycle=LIFECYCLE_ACTIVE,
            lineage_record_id=duplicate.repair_id,
            child_artifact_hash=artifact_hash,
            artifact_identical_to_parent=artifact_identical,
        )

    os.makedirs(trees_dir, exist_ok=True)
    os.makedirs(cards_dir, exist_ok=True)

    artifact_id: Optional[str] = None
    artifact_path: Optional[str] = None
    child_plan_id = f"{parent_plan_id}-rep-{uuid4().hex[:10]}"
    child_doc: Optional[RegistryDocument] = None

    try:
        artifact_id, artifact_path = save_kios_json_to_library(repaired_tree, trees_dir)
        child_plan = build_kios_plan_metadata(
            tree=repaired_tree,
            target=target,
            initial_world_state=initial_world_state,
            plan_id=child_plan_id,
            artifact_path=artifact_path,
            source_kind=SOURCE_REPAIRED,
            lifecycle_state=LIFECYCLE_ACTIVE,
            parent_plan_id=parent_plan_id,
            domain_id=parent_plan.domain_id,
            artifact_hash=artifact_hash,
        )
        validate_plan(child_plan)

        now = datetime.now(timezone.utc)
        repair_exec = repair_outcome.repair_execution
        execution_id = (
            getattr(repair_exec, "execution_run_id", None) or uuid4().hex
        )
        child_exp = ExperienceRecord(
            execution_id=execution_id,
            plan_id=child_plan_id,
            domain_id=parent_plan.domain_id,
            outcome="SUCCESS",
            merit_score=None,
            timestamp=now,
            provenance=observed_execution_provenance(parent_plan.domain_id, created_at=now),
            metadata={"source": "repair_reexecution", "parent_plan_id": parent_plan_id},
        )
        child_doc = RegistryDocument(
            schema_version=SCHEMA_VERSION_DOCUMENT_CURRENT,
            plan=child_plan,
            experiences=[child_exp],
            diagnostics=[],
            repair_lineage=[],
        )
        validate_document(child_doc)
        save_document(child_doc, cards_dir)

        repair_id = uuid4().hex
        diagnosis = repair_outcome.diagnosis
        lineage_meta = _build_lineage_metadata(
            repair_outcome=repair_outcome,
            task_result=task_result,
            artifact_hash=artifact_hash,
            artifact_identical_to_parent=artifact_identical,
        )
        prov = repair_outcome.provenance
        intervention_kind = None
        if prov and prov.intervention_types:
            intervention_kind = next(iter(prov.intervention_types.values()), None)

        lineage = RepairLineageRecord(
            repair_id=repair_id,
            parent_plan_id=parent_plan_id,
            child_plan_id=child_plan_id,
            parent_execution_id=task_result.writeback.get("execution_id")
            if task_result.writeback
            else None,
            child_execution_id=execution_id,
            diagnosis_id=getattr(diagnosis, "diagnosis_id", None) if diagnosis else None,
            diagnosis_artifact_path=_diagnosis_artifact_path(task_result),
            trace_run_id=getattr(diagnosis, "trace_run_id", None) if diagnosis else None,
            causal_hypothesis_id=(
                prov.forwarded_hypothesis_ids[0]
                if prov and prov.forwarded_hypothesis_ids
                else None
            ),
            causal_status=(
                getattr(diagnosis, "final_status", None) if diagnosis else None
            ),
            intervention_kind=intervention_kind,
            structural_intervention_refs=_structural_refs_from_diagnosis(diagnosis),
            kios_invoke_fingerprint=lineage_meta.get("kios_invoke_fingerprint"),
            validation_outcome="VALID_REPAIR_CANDIDATE",
            execution_outcome="SUCCESS",
            timestamp=now,
            provenance=repair_lineage_provenance(parent_plan.domain_id, created_at=now),
            metadata=lineage_meta,
        )

        parent_doc = load_document(cards_dir, parent_plan_id)
        if parent_doc is None:
            raise RuntimeError("parent disappeared during child registration")
        parent_doc.repair_lineage = list(parent_doc.repair_lineage) + [lineage]
        parent_doc.plan.updated_at = now
        validate_document(parent_doc)
        save_document(parent_doc, cards_dir)

    except Exception as exc:
        if child_plan_id:
            _remove_child_plan(cards_dir, child_plan_id)
        return KIOSRepairPersistenceResult(
            status="REPAIR_PERSISTENCE_FAILED",
            parent_plan_id=parent_plan_id,
            error=str(exc),
        )

    parent_after = load_document(cards_dir, parent_plan_id)
    return KIOSRepairPersistenceResult(
        status="REPAIR_CHILD_REGISTERED",
        parent_plan_id=parent_plan_id,
        child_plan_id=child_plan_id,
        parent_lifecycle_after=parent_after.plan.lifecycle_state if parent_after else None,
        child_lifecycle=LIFECYCLE_ACTIVE,
        child_artifact_path=artifact_path,
        child_artifact_hash=artifact_hash,
        lineage_record_id=repair_id,
        artifact_identical_to_parent=artifact_identical,
    )
