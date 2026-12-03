"""BTRACE-assisted KIOS repair adapter (P9.5)."""

from __future__ import annotations

import uuid
from copy import deepcopy
from typing import Any, Callable, Dict, Mapping, Optional

from btrace.integrations.kios_repair.assisted_prompt import NoBtraceGuidedRepairTarget
from btrace.integrations.kios_repair.context import ARM_ASSISTED
from btrace.integrations.kios_repair.dto import CausalDiagnosisPackage
from btrace.integrations.kios_repair.guidance import resolve_assisted_authority

from integration.kios_registry_loop.execution_adapter import KIOSExecutionResult
from integration.kios_registry_loop.models import KIOSRepairGenerationResult

RepairCallable = Callable[..., Any]


def is_repair_eligible(diagnosis: CausalDiagnosisPackage) -> bool:
    """Deterministic eligibility from frozen assisted-authority semantics."""
    authority = resolve_assisted_authority(diagnosis)
    return authority.has_btrace_repair_target


def collect_repair_provenance_metadata(
    diagnosis: CausalDiagnosisPackage,
) -> Dict[str, Any]:
    """In-memory provenance for P9.6 — no ranking or status inflation."""
    authority = resolve_assisted_authority(diagnosis)
    ids: list[str] = []
    statuses: Dict[str, str] = {}
    interventions: Dict[str, str] = {}
    for cand in authority.primary_candidates:
        hid = str(cand.hypothesis_id or cand.cause_id or "")
        if hid:
            ids.append(hid)
            statuses[hid] = str(cand.causal_status)
            if cand.validated_intervention_kind:
                interventions[hid] = str(cand.validated_intervention_kind)
    return {
        "diagnosis_id": diagnosis.diagnosis_id,
        "final_status": diagnosis.final_status,
        "guidance_status": authority.guidance_status,
        "forwarded_hypothesis_ids": ids,
        "causal_statuses": statuses,
        "intervention_types": interventions,
        "excluded_count": len(authority.excluded_candidates),
    }


def _extract_repaired_tree(raw: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    tree = raw.get("behavior_tree")
    if isinstance(tree, dict) and tree.get("name"):
        return deepcopy(tree)
    return None


def repair_kios_plan_from_btrace(
    *,
    target: str,
    initial_world_state: Mapping[str, Any],
    failed_tree: Mapping[str, Any],
    execution: KIOSExecutionResult,
    diagnosis: CausalDiagnosisPackage,
    parent_plan_id: Optional[str] = None,
    repair_fn: Optional[RepairCallable] = None,
    model: Optional[str] = None,
    temperature: float = 0.0,
    dry_run: bool = False,
) -> KIOSRepairGenerationResult:
    """Invoke existing BTRACE-assisted KIOS repair once (in-memory only)."""
    run_id = uuid.uuid4().hex
    if not is_repair_eligible(diagnosis):
        return KIOSRepairGenerationResult(
            status="NO_ELIGIBLE_CAUSAL_GUIDANCE",
            original_plan_id=parent_plan_id,
            original_tree=dict(failed_tree),
            diagnosis_reference=diagnosis.diagnosis_id,
            repair_run_id=run_id,
            repair_metadata=collect_repair_provenance_metadata(diagnosis),
        )

    invoke_kwargs = dict(
        arm=ARM_ASSISTED,
        target=str(target),
        initial_world_state=dict(initial_world_state),
        runtime_world_state=dict(execution.final_world_state),
        last_behavior_tree=dict(failed_tree),
        last_failed_node=execution.failed_node,
        btrace_diagnosis=diagnosis,
        model=model,
        temperature=temperature,
        dry_run=dry_run,
    )

    meta_base = collect_repair_provenance_metadata(diagnosis)

    if repair_fn is not None:
        try:
            invoke = repair_fn(**invoke_kwargs)
        except NoBtraceGuidedRepairTarget as exc:
            return KIOSRepairGenerationResult(
                status="NO_ELIGIBLE_CAUSAL_GUIDANCE",
                original_plan_id=parent_plan_id,
                original_tree=dict(failed_tree),
                diagnosis_reference=diagnosis.diagnosis_id,
                repair_run_id=run_id,
                error=str(exc),
                repair_metadata=meta_base,
            )
        except Exception as exc:
            return KIOSRepairGenerationResult(
                status="REPAIR_GENERATION_FAILED",
                original_plan_id=parent_plan_id,
                original_tree=dict(failed_tree),
                diagnosis_reference=diagnosis.diagnosis_id,
                repair_run_id=run_id,
                error=str(exc),
                repair_metadata=meta_base,
            )
    else:
        from btrace.integrations.kios_repair.live_chain import invoke_live_repair

        try:
            invoke = invoke_live_repair(**invoke_kwargs)
        except NoBtraceGuidedRepairTarget as exc:
            return KIOSRepairGenerationResult(
                status="NO_ELIGIBLE_CAUSAL_GUIDANCE",
                original_plan_id=parent_plan_id,
                original_tree=dict(failed_tree),
                diagnosis_reference=diagnosis.diagnosis_id,
                repair_run_id=run_id,
                error=str(exc),
                repair_metadata=meta_base,
            )
        except Exception as exc:
            return KIOSRepairGenerationResult(
                status="REPAIR_GENERATION_FAILED",
                original_plan_id=parent_plan_id,
                original_tree=dict(failed_tree),
                diagnosis_reference=diagnosis.diagnosis_id,
                repair_run_id=run_id,
                error=str(exc),
                repair_metadata=meta_base,
            )

        if getattr(invoke, "error_kind", None) == "MODEL_UNAVAILABLE":
            return KIOSRepairGenerationResult(
                status="REPAIR_UNAVAILABLE",
                original_plan_id=parent_plan_id,
                original_tree=dict(failed_tree),
                diagnosis_reference=diagnosis.diagnosis_id,
                repair_run_id=run_id,
                error=getattr(invoke, "error", None),
                repair_metadata=meta_base,
            )
        if getattr(invoke, "error", None) or getattr(invoke, "raw_response", None) is None:
            return KIOSRepairGenerationResult(
                status="REPAIR_GENERATION_FAILED",
                original_plan_id=parent_plan_id,
                original_tree=dict(failed_tree),
                diagnosis_reference=diagnosis.diagnosis_id,
                repair_run_id=run_id,
                error=getattr(invoke, "error", None) or "repair returned no tree",
                repair_metadata=meta_base,
            )

    if isinstance(invoke, dict):
        raw = invoke
        prompt_fp = None
    else:
        raw = getattr(invoke, "raw_response", None)
        prompt_fp = getattr(invoke, "prompt_fingerprint", None)
        if raw is None and hasattr(invoke, "get"):
            raw = invoke

    if not isinstance(raw, Mapping):
        return KIOSRepairGenerationResult(
            status="INVALID_REPAIR_OUTPUT",
            original_plan_id=parent_plan_id,
            original_tree=dict(failed_tree),
            diagnosis_reference=diagnosis.diagnosis_id,
            repair_run_id=run_id,
            error=f"unexpected repair response type: {type(raw)!r}",
            repair_metadata=collect_repair_provenance_metadata(diagnosis),
        )

    tree = _extract_repaired_tree(raw)
    if tree is None:
        return KIOSRepairGenerationResult(
            status="INVALID_REPAIR_OUTPUT",
            original_plan_id=parent_plan_id,
            original_tree=dict(failed_tree),
            diagnosis_reference=diagnosis.diagnosis_id,
            repair_run_id=run_id,
            raw_repair_output=dict(raw),
            error="missing behavior_tree in repair response",
            repair_metadata=collect_repair_provenance_metadata(diagnosis),
        )

    meta = dict(meta_base)
    meta["repair_mode"] = ARM_ASSISTED
    if prompt_fp is not None:
        meta["prompt_fingerprint"] = prompt_fp
    return KIOSRepairGenerationResult(
        status="REPAIR_GENERATED",
        repaired_tree=tree,
        original_plan_id=parent_plan_id,
        original_tree=dict(failed_tree),
        diagnosis_reference=diagnosis.diagnosis_id,
        repair_run_id=run_id,
        repair_metadata=meta,
        raw_repair_output=dict(raw),
    )
