"""Audit-only closed-loop lifecycle trace derivation (P9.7 validation)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from integration.kios_registry_loop.models import KIOSClosedLoopResult


@dataclass
class LifecycleTrace:
    """Deterministic state sequence + call counts for validation audits."""

    scenario_id: str = ""
    states: List[str] = field(default_factory=list)
    call_counts: Dict[str, int] = field(default_factory=dict)
    terminal_status: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "scenario_id": self.scenario_id,
            "states": list(self.states),
            "call_counts": dict(self.call_counts),
            "terminal_status": self.terminal_status,
        }


class CallCounter:
    """Wrap injectable callables to count invocations without changing semantics."""

    def __init__(self) -> None:
        self.counts: Dict[str, int] = {
            "registry_lookup": 0,
            "generation": 0,
            "initial_execution": 0,
            "btrace": 0,
            "repair": 0,
            "repair_validation": 0,
            "repair_execution": 0,
            "child_registration": 0,
        }

    def wrap(self, name: str, fn):
        def _wrapped(*args, **kwargs):
            self.counts[name] = self.counts.get(name, 0) + 1
            return fn(*args, **kwargs)

        return _wrapped

    def to_dict(self) -> Dict[str, int]:
        return dict(self.counts)


def derive_lifecycle_trace(
    result: KIOSClosedLoopResult,
    *,
    scenario_id: str = "",
    call_counts: Optional[Dict[str, int]] = None,
) -> LifecycleTrace:
    """Reconstruct lifecycle states from a closed-loop result DTO (audit only)."""
    states: List[str] = ["TASK_RECEIVED", "REGISTRY_LOOKUP"]
    task = result.task
    base = task.base
    prov = base.provision

    if prov is not None:
        if prov.status == "REGISTRY_HIT":
            states.extend(["REGISTRY_HIT", "EXECUTION_STARTED"])
        elif prov.status == "GENERATED_CANDIDATE":
            states.extend(
                [
                    "REGISTRY_MISS",
                    "GENERATION_STARTED",
                    "GENERATION_VALIDATED",
                    "CANDIDATE_REGISTERED",
                    "EXECUTION_STARTED",
                ]
            )
        else:
            states.append(f"PROVISION_{prov.status}")

    if base.status == "PROVISION_FAILED":
        states.append("COMPLETE")
        return LifecycleTrace(
            scenario_id=scenario_id,
            states=states,
            call_counts=call_counts or {},
            terminal_status=result.status,
        )

    if base.status == "EXECUTION_ERROR":
        states.extend(["EXECUTION_ERROR", "COMPLETE"])
        return LifecycleTrace(
            scenario_id=scenario_id,
            states=states,
            call_counts=call_counts or {},
            terminal_status=result.status,
        )

    if base.status == "TASK_SUCCESS":
        states.extend(["EXECUTION_SUCCESS"])
        if prov and prov.status == "GENERATED_CANDIDATE":
            states.append("CANDIDATE_PROMOTED_ACTIVE")
        states.append("COMPLETE")
        return LifecycleTrace(
            scenario_id=scenario_id,
            states=states,
            call_counts=call_counts or {},
            terminal_status=result.status,
        )

    if base.status in {"TASK_FAILURE_DIAGNOSED", "TASK_FAILURE_UNDIAGNOSED"}:
        states.extend(["EXECUTION_FAILURE", "BTRACE_STARTED", "BTRACE_COMPLETE"])

    repair = task.repair
    if repair is None:
        if task.status == "TASK_FAILURE_DIAGNOSED_NO_REPAIR":
            states.extend(["NO_ELIGIBLE_REPAIR_GUIDANCE", "COMPLETE"])
        else:
            states.append("COMPLETE")
        return LifecycleTrace(
            scenario_id=scenario_id,
            states=states,
            call_counts=call_counts or {},
            terminal_status=result.status,
        )

    if repair.status == "NO_ELIGIBLE_GUIDANCE":
        states.extend(["NO_ELIGIBLE_REPAIR_GUIDANCE", "COMPLETE"])
    elif repair.status == "REPAIR_GENERATION_FAILED":
        states.extend(["REPAIR_STARTED", "REPAIR_GENERATION_FAILED", "COMPLETE"])
    elif repair.status == "REPAIR_INVALID":
        states.extend(["REPAIR_STARTED", "REPAIR_GENERATED", "REPAIR_VALIDATION_FAILED", "COMPLETE"])
    elif repair.status == "REPAIR_EXECUTION_ERROR":
        states.extend(
            [
                "REPAIR_STARTED",
                "REPAIR_GENERATED",
                "REPAIR_VALIDATED",
                "REPAIR_EXECUTION_ERROR",
                "COMPLETE",
            ]
        )
    elif repair.status == "REPAIR_EXECUTION_FAILURE":
        states.extend(
            [
                "REPAIR_STARTED",
                "REPAIR_GENERATED",
                "REPAIR_VALIDATED",
                "REPAIR_EXECUTION_FAILURE",
                "COMPLETE",
            ]
        )
    elif repair.status == "REPAIR_EXECUTION_SUCCESS":
        states.extend(
            [
                "REPAIR_STARTED",
                "REPAIR_GENERATED",
                "REPAIR_VALIDATED",
                "REPAIR_EXECUTION_SUCCESS",
            ]
        )
        if result.persistence and result.persistence.status == "REPAIR_CHILD_REGISTERED":
            states.extend(["REPAIR_CHILD_REGISTERED", "COMPLETE"])
        elif result.persistence and result.persistence.status == "DUPLICATE_REPAIR_ARTIFACT":
            states.extend(["REPAIR_CHILD_DUPLICATE_SKIPPED", "COMPLETE"])
        else:
            states.append("COMPLETE")
    else:
        states.append("COMPLETE")

    return LifecycleTrace(
        scenario_id=scenario_id,
        states=states,
        call_counts=call_counts or {},
        terminal_status=result.status,
    )
