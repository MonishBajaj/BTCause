"""KIOS plan execution adapter (P9.4)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Mapping, Optional

from btrace.shared.data_types import FailureNode, TickRecord

ExecuteCallable = Callable[[Dict[str, Any], Mapping[str, Any]], Any]


@dataclass
class KIOSExecutionResult:
    """Normalized KIOS symbolic execution output."""

    status: str  # SUCCESS | FAILURE | TIMEOUT | EXECUTION_ERROR
    mission_outcome: str  # SUCCESS | FAILURE
    tree_status: str
    target_satisfied: Optional[bool] = None
    trace: List[TickRecord] = field(default_factory=list)
    final_world_state: Dict[str, Any] = field(default_factory=dict)
    failed_node: Optional[Dict[str, Any]] = None
    loop_count: int = 0
    runtime_error: Optional[str] = None
    execution_run_id: str = ""
    structure_map: Dict[str, FailureNode] = field(default_factory=dict)
    summary: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "mission_outcome": self.mission_outcome,
            "tree_status": self.tree_status,
            "target_satisfied": self.target_satisfied,
            "trace_count": len(self.trace),
            "failed_node": self.failed_node,
            "loop_count": self.loop_count,
            "runtime_error": self.runtime_error,
            "execution_run_id": self.execution_run_id,
            "summary": self.summary,
        }


def _map_kios_result(result: str) -> tuple[str, str]:
    key = str(result or "").strip().lower()
    if key == "success":
        return "SUCCESS", "SUCCESS"
    if key == "timeout":
        return "TIMEOUT", "FAILURE"
    if key == "failure":
        return "FAILURE", "FAILURE"
    return "EXECUTION_ERROR", "FAILURE"


def execute_kios_plan(
    *,
    tree: Mapping[str, Any],
    initial_world_state: Mapping[str, Any],
    loop_max: int = 100,
    execute_fn: Optional[ExecuteCallable] = None,
    fault_config: Optional[Mapping[str, Any]] = None,
) -> KIOSExecutionResult:
    """Execute a KIOS JSON tree using existing symbolic runtime.

    Production path calls ``run_kios_skeleton`` without fault injection.
    Tests may inject ``execute_fn`` or optional ``fault_config`` keys only.
    """
    run_id = uuid.uuid4().hex
    if execute_fn is not None:
        try:
            raw = execute_fn(dict(tree), initial_world_state)
        except Exception as exc:
            return KIOSExecutionResult(
                status="EXECUTION_ERROR",
                mission_outcome="FAILURE",
                tree_status="error",
                runtime_error=str(exc),
                execution_run_id=run_id,
            )
        if isinstance(raw, KIOSExecutionResult):
            if not raw.execution_run_id:
                raw.execution_run_id = run_id
            return raw
        return _from_symbolic_run(raw, run_id)

    try:
        from btrace.integrations.kios.symbolic_runner import run_kios_skeleton

        kwargs: Dict[str, Any] = {
            "skeleton": dict(tree),
            "world_state": dict(initial_world_state),
            "loop_max": loop_max,
        }
        if fault_config:
            kwargs.update(dict(fault_config))
        raw = run_kios_skeleton(**kwargs)
    except Exception as exc:
        return KIOSExecutionResult(
            status="EXECUTION_ERROR",
            mission_outcome="FAILURE",
            tree_status="error",
            runtime_error=str(exc),
            execution_run_id=run_id,
        )
    return _from_symbolic_run(raw, run_id)


def _from_symbolic_run(raw: Any, run_id: str) -> KIOSExecutionResult:
    status, mission = _map_kios_result(getattr(raw, "result", ""))
    return KIOSExecutionResult(
        status=status,
        mission_outcome=mission,
        tree_status=str(getattr(raw, "result", "")),
        target_satisfied=(status == "SUCCESS"),
        trace=list(getattr(raw, "tick_records", []) or []),
        final_world_state=dict(getattr(raw, "world_state", {}) or {}),
        failed_node=getattr(raw, "final_node", None),
        loop_count=int(getattr(raw, "tick_count", 0) or 0),
        execution_run_id=run_id,
        structure_map=dict(getattr(raw, "structure_map", {}) or {}),
        summary=str(getattr(raw, "summary", "") or ""),
    )
