"""Bounded BTRACE → KIOS repair → re-execution orchestration (P9.5)."""

from __future__ import annotations

from typing import Any, Callable, Mapping, Optional

from btrace.integrations.kios_repair.dto import CausalDiagnosisPackage

from integration.kios_registry_loop.execution_adapter import (
    ExecuteCallable,
    execute_kios_plan,
)
from integration.kios_registry_loop.generation_adapter import GeneratorCallable
from integration.kios_registry_loop.models import (
    MAX_REPAIR_ATTEMPTS,
    InMemoryRepairProvenance,
    KIOSRepairOutcome,
    KIOSTaskExecutionResult,
    KIOSTaskRepairExecutionResult,
)
from integration.kios_registry_loop.repair_adapter import (
    RepairCallable,
    collect_repair_provenance_metadata,
    is_repair_eligible,
    repair_kios_plan_from_btrace,
)
from integration.kios_registry_loop.task_execution import provision_and_execute_kios_task
from integration.kios_registry_loop.validation_adapter import validate_kios_repair_candidate


def handle_bounded_kios_repair(
    *,
    target: str,
    initial_world_state: Mapping[str, Any],
    failed_tree: Mapping[str, Any],
    original_execution: Any,
    diagnosis: CausalDiagnosisPackage,
    parent_plan_id: Optional[str] = None,
    repair_fn: Optional[RepairCallable] = None,
    reexecute_fn: Optional[ExecuteCallable] = None,
    check_vocabulary: bool = True,
    fault_config: Optional[Mapping[str, Any]] = None,
) -> KIOSRepairOutcome:
    """Single repair attempt + validation + one re-execution. No Registry writes."""
    if not is_repair_eligible(diagnosis):
        return KIOSRepairOutcome(
            status="NO_ELIGIBLE_GUIDANCE",
            parent_plan_id=parent_plan_id,
            diagnosis=diagnosis,
            original_execution=original_execution,
            provenance=InMemoryRepairProvenance(
                parent_plan_id=parent_plan_id,
                diagnosis_id=diagnosis.diagnosis_id,
                guidance_status=collect_repair_provenance_metadata(diagnosis).get(
                    "guidance_status"
                ),
            ),
        )

    generation = repair_kios_plan_from_btrace(
        target=target,
        initial_world_state=initial_world_state,
        failed_tree=failed_tree,
        execution=original_execution,
        diagnosis=diagnosis,
        parent_plan_id=parent_plan_id,
        repair_fn=repair_fn,
    )
    prov_meta = generation.repair_metadata or collect_repair_provenance_metadata(diagnosis)
    provenance = InMemoryRepairProvenance(
        parent_plan_id=parent_plan_id,
        diagnosis_id=diagnosis.diagnosis_id,
        forwarded_hypothesis_ids=list(prov_meta.get("forwarded_hypothesis_ids") or []),
        causal_statuses=dict(prov_meta.get("causal_statuses") or {}),
        intervention_types=dict(prov_meta.get("intervention_types") or {}),
        guidance_status=prov_meta.get("guidance_status"),
        repair_run_id=generation.repair_run_id,
    )

    if generation.status == "NO_ELIGIBLE_CAUSAL_GUIDANCE":
        return KIOSRepairOutcome(
            status="NO_ELIGIBLE_GUIDANCE",
            parent_plan_id=parent_plan_id,
            diagnosis=diagnosis,
            original_execution=original_execution,
            repair_generation=generation,
            provenance=provenance,
            error=generation.error,
        )
    if generation.status in {"REPAIR_GENERATION_FAILED", "REPAIR_UNAVAILABLE"}:
        return KIOSRepairOutcome(
            status="REPAIR_GENERATION_FAILED",
            parent_plan_id=parent_plan_id,
            diagnosis=diagnosis,
            original_execution=original_execution,
            repair_generation=generation,
            provenance=provenance,
            error=generation.error,
        )
    if generation.status != "REPAIR_GENERATED" or generation.repaired_tree is None:
        return KIOSRepairOutcome(
            status="REPAIR_INVALID",
            parent_plan_id=parent_plan_id,
            diagnosis=diagnosis,
            original_execution=original_execution,
            repair_generation=generation,
            provenance=provenance,
            error=generation.error or generation.status,
        )

    validation = validate_kios_repair_candidate(
        generation.repaired_tree,
        check_vocabulary=check_vocabulary,
    )
    provenance.validation_passed = validation.valid
    if not validation.valid:
        return KIOSRepairOutcome(
            status="REPAIR_INVALID",
            parent_plan_id=parent_plan_id,
            diagnosis=diagnosis,
            original_execution=original_execution,
            repair_generation=generation,
            repair_validation=validation,
            repaired_tree=generation.repaired_tree,
            provenance=provenance,
            error="; ".join(validation.errors) or "repair validation failed",
        )

    repaired_tree = validation.normalized_tree or generation.repaired_tree
    # P8/P84 re-execution policy: reset to original initial world state.
    exec_kwargs: dict[str, Any] = {}
    if fault_config:
        exec_kwargs["fault_config"] = dict(fault_config)
    repair_execution = execute_kios_plan(
        tree=repaired_tree,
        initial_world_state=initial_world_state,
        execute_fn=reexecute_fn,
        **exec_kwargs,
    )
    provenance.repair_execution_status = repair_execution.status

    if repair_execution.status == "EXECUTION_ERROR":
        return KIOSRepairOutcome(
            status="REPAIR_EXECUTION_ERROR",
            parent_plan_id=parent_plan_id,
            diagnosis=diagnosis,
            original_execution=original_execution,
            repair_generation=generation,
            repair_validation=validation,
            repair_execution=repair_execution,
            repaired_tree=repaired_tree,
            provenance=provenance,
            repair_run_id=generation.repair_run_id,
            error=repair_execution.runtime_error,
        )

    if repair_execution.mission_outcome == "SUCCESS":
        return KIOSRepairOutcome(
            status="REPAIR_EXECUTION_SUCCESS",
            parent_plan_id=parent_plan_id,
            diagnosis=diagnosis,
            original_execution=original_execution,
            repair_generation=generation,
            repair_validation=validation,
            repair_execution=repair_execution,
            repaired_tree=repaired_tree,
            provenance=provenance,
            repair_run_id=generation.repair_run_id,
        )

    return KIOSRepairOutcome(
        status="REPAIR_EXECUTION_FAILURE",
        parent_plan_id=parent_plan_id,
        diagnosis=diagnosis,
        original_execution=original_execution,
        repair_generation=generation,
        repair_validation=validation,
        repair_execution=repair_execution,
        repaired_tree=repaired_tree,
        provenance=provenance,
        repair_run_id=generation.repair_run_id,
    )


def provision_execute_and_repair_kios_task(
    *,
    target: str,
    initial_world_state: Mapping[str, Any],
    cards_dir: str,
    trees_dir: str,
    btrace_out_dir: str,
    scenario_name: str = "kios_integration_run",
    threshold: float = 0.6,
    generate_fn: Optional[GeneratorCallable] = None,
    execute_fn: Optional[ExecuteCallable] = None,
    btrace_fn: Optional[Any] = None,
    repair_fn: Optional[RepairCallable] = None,
    reexecute_fn: Optional[ExecuteCallable] = None,
    check_vocabulary: bool = True,
    fault_config: Optional[Mapping[str, Any]] = None,
) -> KIOSTaskRepairExecutionResult:
    """P9.5 orchestrator: provision + execute + at most one bounded repair cycle."""
    base = provision_and_execute_kios_task(
        target=target,
        initial_world_state=initial_world_state,
        cards_dir=cards_dir,
        trees_dir=trees_dir,
        btrace_out_dir=btrace_out_dir,
        scenario_name=scenario_name,
        threshold=threshold,
        generate_fn=generate_fn,
        execute_fn=execute_fn,
        btrace_fn=btrace_fn,
        check_vocabulary=check_vocabulary,
    )

    if base.status == "TASK_SUCCESS":
        return KIOSTaskRepairExecutionResult(
            base=base, status="TASK_SUCCESS", repair_attempts=0
        )
    if base.status in {"EXECUTION_ERROR", "PROVISION_FAILED"}:
        return KIOSTaskRepairExecutionResult(
            base=base, status=base.status, repair_attempts=0
        )
    if base.status not in {"TASK_FAILURE_DIAGNOSED", "TASK_FAILURE_UNDIAGNOSED"}:
        return KIOSTaskRepairExecutionResult(
            base=base, status=base.status, repair_attempts=0
        )
    if base.diagnosis is None or not isinstance(base.diagnosis, CausalDiagnosisPackage):
        return KIOSTaskRepairExecutionResult(
            base=base,
            status="TASK_FAILURE_DIAGNOSED_NO_REPAIR",
            repair_attempts=0,
        )

    repair = handle_bounded_kios_repair(
        target=target,
        initial_world_state=initial_world_state,
        failed_tree=base.tree or {},
        original_execution=base.execution_result,
        diagnosis=base.diagnosis,
        parent_plan_id=base.plan_id,
        repair_fn=repair_fn,
        reexecute_fn=reexecute_fn,
        check_vocabulary=check_vocabulary,
        fault_config=fault_config,
    )

    repair_attempted = is_repair_eligible(base.diagnosis)

    status_map = {
        "NO_ELIGIBLE_GUIDANCE": "TASK_FAILURE_DIAGNOSED_NO_REPAIR",
        "REPAIR_GENERATION_FAILED": "REPAIR_GENERATION_FAILED",
        "REPAIR_INVALID": "REPAIR_INVALID",
        "REPAIR_EXECUTION_SUCCESS": "TASK_REPAIRED_SUCCESS",
        "REPAIR_EXECUTION_FAILURE": "TASK_REPAIR_FAILED",
        "REPAIR_EXECUTION_ERROR": "REPAIR_EXECUTION_ERROR",
    }
    final_status = status_map.get(repair.status, "TASK_FAILURE_DIAGNOSED")
    return KIOSTaskRepairExecutionResult(
        base=base,
        repair=repair,
        status=final_status,
        repair_attempts=1 if repair_attempted else 0,
    )
