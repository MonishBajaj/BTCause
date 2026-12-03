"""KIOS task provision → execute → writeback/diagnosis orchestration (P9.4)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Mapping, Optional

from bt_registry.shared.plan_schema import LIFECYCLE_ACTIVE, SOURCE_PLANNED

from integration.kios_registry_loop.btrace_adapter import (
    BtraceCallable,
    run_failure_btrace_diagnosis,
)
from integration.kios_registry_loop.execution_adapter import (
    ExecuteCallable,
    KIOSExecutionResult,
    execute_kios_plan,
)
from integration.kios_registry_loop.generation_adapter import GeneratorCallable
from integration.kios_registry_loop.goal_adapter import normalize_kios_goal
from integration.kios_registry_loop.models import (
    KIOSRegistryProvisionResult,
    KIOSTaskExecutionResult,
)
from integration.kios_registry_loop.provision import get_or_generate_kios_tree
from integration.kios_registry_loop.writeback_adapter import (
    handle_kios_execution_failure,
    handle_kios_execution_success,
)


def provision_and_execute_kios_task(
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
    btrace_fn: Optional[BtraceCallable] = None,
    check_vocabulary: bool = True,
) -> KIOSTaskExecutionResult:
    """Full P9.4 flow: provision → execute → success writeback or failure BTRACE."""
    provision = get_or_generate_kios_tree(
        target=target,
        initial_world_state=initial_world_state,
        cards_dir=cards_dir,
        trees_dir=trees_dir,
        threshold=threshold,
        generate_fn=generate_fn,
        check_vocabulary=check_vocabulary,
    )
    if provision.status not in {"REGISTRY_HIT", "GENERATED_CANDIDATE"}:
        return KIOSTaskExecutionResult(
            status="PROVISION_FAILED",
            provisioning_status=provision.status,
            provision=provision,
            error=provision.error or provision.status,
        )
    if provision.tree is None or not provision.plan_id:
        return KIOSTaskExecutionResult(
            status="PROVISION_FAILED",
            provisioning_status=provision.status,
            provision=provision,
            error="missing tree or plan_id after provisioning",
        )

    meta = provision.plan_metadata
    lifecycle_before = meta.lifecycle_state if meta is not None else LIFECYCLE_ACTIVE
    source_kind = meta.source_kind if meta is not None else SOURCE_PLANNED

    execution = execute_kios_plan(
        tree=provision.tree,
        initial_world_state=initial_world_state,
        execute_fn=execute_fn,
    )
    if execution.status == "EXECUTION_ERROR":
        return KIOSTaskExecutionResult(
            status="EXECUTION_ERROR",
            provisioning_status=provision.status,
            execution_status=execution.status,
            mission_outcome=execution.mission_outcome,
            plan_id=provision.plan_id,
            lifecycle_before=lifecycle_before,
            lifecycle_after=lifecycle_before,
            tree=provision.tree,
            execution_result=execution,
            provision=provision,
            error=execution.runtime_error,
        )

    if execution.mission_outcome == "SUCCESS":
        writeback = handle_kios_execution_success(
            plan_id=provision.plan_id,
            cards_dir=cards_dir,
            execution=execution,
            lifecycle_before=lifecycle_before,
            source_kind=source_kind,
        )
        return KIOSTaskExecutionResult(
            status="TASK_SUCCESS",
            provisioning_status=provision.status,
            execution_status=execution.status,
            mission_outcome=execution.mission_outcome,
            plan_id=provision.plan_id,
            lifecycle_before=lifecycle_before,
            lifecycle_after=writeback.get("lifecycle_after", lifecycle_before),
            tree=provision.tree,
            execution_result=execution,
            human_explanation={
                "mission_outcome": "SUCCESS",
                "summary": execution.summary,
                "loop_count": execution.loop_count,
            },
            provision=provision,
            writeback=writeback,
        )

    diagnosis = run_failure_btrace_diagnosis(
        execution=execution,
        out_dir=Path(btrace_out_dir),
        scenario_name=scenario_name,
        goal_predicates=normalize_kios_goal(target),
        btrace_fn=btrace_fn,
    )
    writeback = handle_kios_execution_failure(
        plan_id=provision.plan_id,
        cards_dir=cards_dir,
        execution=execution,
        lifecycle_before=lifecycle_before,
        source_kind=source_kind,
        diagnosis=diagnosis,
    )
    task_status = (
        "TASK_FAILURE_DIAGNOSED"
        if diagnosis.error is None or diagnosis.causal_package is not None
        else "TASK_FAILURE_UNDIAGNOSED"
    )
    return KIOSTaskExecutionResult(
        status=task_status,
        provisioning_status=provision.status,
        execution_status=execution.status,
        mission_outcome=execution.mission_outcome,
        plan_id=provision.plan_id,
        lifecycle_before=lifecycle_before,
        lifecycle_after=writeback.get("lifecycle_after", lifecycle_before),
        tree=provision.tree,
        execution_result=execution,
        diagnosis=diagnosis.causal_package,
        human_explanation=diagnosis.human_explanation,
        diagnosis_artifact_refs=dict(diagnosis.artifact_refs),
        provision=provision,
        writeback=writeback,
        error=diagnosis.error,
    )
