"""P9.6 orchestrator: bounded repair + Registry persistence."""

from __future__ import annotations

from typing import Any, Callable, Mapping, Optional

from bt_registry.store.api import get_plan

from integration.kios_registry_loop.generation_adapter import GeneratorCallable
from integration.kios_registry_loop.execution_adapter import ExecuteCallable
from integration.kios_registry_loop.models import KIOSClosedLoopResult
from integration.kios_registry_loop.repair_adapter import RepairCallable
from integration.kios_registry_loop.repair_flow import provision_execute_and_repair_kios_task
from integration.kios_registry_loop.repair_registration_adapter import (
    register_successful_kios_repair,
)


def provision_execute_repair_and_persist_kios_task(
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
) -> KIOSClosedLoopResult:
    """P9.6: P9.5 bounded repair loop + Registry child/lineage writeback on success."""
    task = provision_execute_and_repair_kios_task(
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
        repair_fn=repair_fn,
        reexecute_fn=reexecute_fn,
        check_vocabulary=check_vocabulary,
        fault_config=fault_config,
    )

    if task.status != "TASK_REPAIRED_SUCCESS" or task.repair is None:
        return KIOSClosedLoopResult(task=task, status=task.status)

    parent_plan_id = task.base.plan_id
    if not parent_plan_id:
        return KIOSClosedLoopResult(
            task=task,
            status="REPAIR_PERSISTENCE_FAILED",
            persistence=None,
        )

    parent_plan = get_plan(parent_plan_id, cards_dir)
    if parent_plan is None:
        return KIOSClosedLoopResult(task=task, status="REPAIR_PERSISTENCE_FAILED")

    persistence = register_successful_kios_repair(
        parent_plan=parent_plan,
        target=target,
        initial_world_state=initial_world_state,
        repair_outcome=task.repair,
        task_result=task.base,
        cards_dir=cards_dir,
        trees_dir=trees_dir,
    )

    status_map = {
        "REPAIR_CHILD_REGISTERED": "TASK_REPAIRED_AND_PERSISTED",
        "DUPLICATE_REPAIR_ARTIFACT": "TASK_REPAIRED_DUPLICATE_SKIPPED",
        "REPAIR_PERSISTENCE_FAILED": "REPAIR_PERSISTENCE_FAILED",
    }
    final_status = status_map.get(persistence.status, task.status)
    return KIOSClosedLoopResult(
        task=task,
        persistence=persistence,
        status=final_status,
    )
