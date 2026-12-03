"""KiosRepairContext — preserves original kios-main fields; adds optional BTRACE package."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from btrace.integrations.kios_repair.dto import CausalDiagnosisPackage
from btrace.integrations.kios_repair.guidance import (
    AssistedAuthority,
    resolve_assisted_authority,
)

ARM_ORIGINAL = "ORIGINAL_KIOS_MAIN"
ARM_ASSISTED = "BTRACE_ASSISTED_KIOS"
ARM_BTRACE_ONLY = "BTRACE_ONLY"


@dataclass
class KiosRepairContext:
    """Superset of iterative_generation_chain inputs + optional diagnosis.

    Original kios-main fields (exact names used by iterative prompts):
      target, initial_world_state, runtime_world_state,
      last_behavior_tree, last_failed_node

    Extended (optional / orchestration):
      execution_summary, past_steps, human_feedback, action_sequence,
      btrace_diagnosis, experiment_arm
    """

    target: str
    initial_world_state: Dict[str, Any]
    runtime_world_state: Optional[Dict[str, Any]]
    last_behavior_tree: Dict[str, Any]
    last_failed_node: Optional[Dict[str, Any]]
    execution_summary: Optional[str] = None
    past_steps: Optional[List[Any]] = None
    human_feedback: Optional[str] = None
    action_sequence: Optional[List[str]] = None
    btrace_diagnosis: Optional[CausalDiagnosisPackage] = None
    experiment_arm: str = ARM_ORIGINAL
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "target": self.target,
            "initial_world_state": deepcopy(self.initial_world_state),
            "runtime_world_state": deepcopy(self.runtime_world_state),
            "last_behavior_tree": deepcopy(self.last_behavior_tree),
            "last_failed_node": deepcopy(self.last_failed_node),
            "execution_summary": self.execution_summary,
            "past_steps": deepcopy(self.past_steps),
            "human_feedback": self.human_feedback,
            "action_sequence": deepcopy(self.action_sequence),
            "btrace_diagnosis": (
                self.btrace_diagnosis.to_dict() if self.btrace_diagnosis else None
            ),
            "experiment_arm": self.experiment_arm,
            "metadata": dict(self.metadata or {}),
        }


def to_iterative_prompt_payload(ctx: KiosRepairContext) -> Dict[str, Any]:
    """Exact 5-field shape expected by iterative_generation_chain / prompt_payload.

    Does NOT include btrace_diagnosis (future assisted prompt composes separately).
    Does NOT invoke any LLM.
    """
    return {
        "target": ctx.target,
        "initial_world_state": deepcopy(ctx.initial_world_state),
        "runtime_world_state": deepcopy(ctx.runtime_world_state),
        "last_behavior_tree": deepcopy(ctx.last_behavior_tree),
        "last_failed_node": deepcopy(ctx.last_failed_node),
    }


def build_original_context(
    *,
    target: str,
    initial_world_state: Dict[str, Any],
    runtime_world_state: Optional[Dict[str, Any]],
    last_behavior_tree: Dict[str, Any],
    last_failed_node: Optional[Dict[str, Any]],
    execution_summary: Optional[str] = None,
    past_steps: Optional[List[Any]] = None,
    **kwargs: Any,
) -> KiosRepairContext:
    """ORIGINAL_KIOS_MAIN arm: btrace_diagnosis is always None."""
    return KiosRepairContext(
        target=target,
        initial_world_state=deepcopy(initial_world_state),
        runtime_world_state=deepcopy(runtime_world_state),
        last_behavior_tree=deepcopy(last_behavior_tree),
        last_failed_node=deepcopy(last_failed_node),
        execution_summary=execution_summary,
        past_steps=deepcopy(past_steps),
        btrace_diagnosis=None,
        experiment_arm=ARM_ORIGINAL,
        metadata={"arm": ARM_ORIGINAL, **kwargs},
    )


def build_assisted_context(
    *,
    target: str,
    initial_world_state: Dict[str, Any],
    runtime_world_state: Optional[Dict[str, Any]],
    last_behavior_tree: Dict[str, Any],
    last_failed_node: Optional[Dict[str, Any]],
    btrace_diagnosis: CausalDiagnosisPackage,
    execution_summary: Optional[str] = None,
    past_steps: Optional[List[Any]] = None,
    **kwargs: Any,
) -> KiosRepairContext:
    """BTRACE_ASSISTED_KIOS: identical runtime fields + diagnosis package."""
    return KiosRepairContext(
        target=target,
        initial_world_state=deepcopy(initial_world_state),
        runtime_world_state=deepcopy(runtime_world_state),
        last_behavior_tree=deepcopy(last_behavior_tree),
        last_failed_node=deepcopy(last_failed_node),
        execution_summary=execution_summary,
        past_steps=deepcopy(past_steps),
        btrace_diagnosis=btrace_diagnosis,
        experiment_arm=ARM_ASSISTED,
        metadata={"arm": ARM_ASSISTED, **kwargs},
    )


def fair_comparison_runtime_fields_equal(
    a: KiosRepairContext, b: KiosRepairContext
) -> bool:
    """True iff non-BTRACE runtime fields match (for ORIGINAL vs ASSISTED)."""
    return (
        a.target == b.target
        and a.initial_world_state == b.initial_world_state
        and a.runtime_world_state == b.runtime_world_state
        and a.last_behavior_tree == b.last_behavior_tree
        and a.last_failed_node == b.last_failed_node
        and a.execution_summary == b.execution_summary
    )


def assisted_authority_from_context(ctx: KiosRepairContext) -> Optional[AssistedAuthority]:
    if ctx.btrace_diagnosis is None:
        return None
    return resolve_assisted_authority(ctx.btrace_diagnosis)
