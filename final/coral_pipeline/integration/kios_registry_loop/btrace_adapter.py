"""Failure-gated BTRACE adapter for KIOS execution (P9.4)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional

from integration.kios_registry_loop.execution_adapter import KIOSExecutionResult

BtraceCallable = Callable[..., Any]

_BTRACE_ARTIFACT_FILES = (
    "step0_metadata.json",
    "step1_tick_capture.json",
    "step11_semantic_hypotheses.json",
    "step13_semantic_actual_causes.json",
    "step14_causal_evidence_ledger.json",
    "step15_executable_replay.json",
    "step15b_counterfactual_escalation.json",
    "step16_final_causal_diagnosis.json",
)


@dataclass
class KIOSBtraceDiagnosisResult:
    """BTRACE outputs for a failed KIOS execution (no repair)."""

    mission_outcome: str
    root_cause: Optional[Dict[str, Any]] = None
    causal_status: Optional[str] = None
    human_explanation: Optional[Dict[str, Any]] = None
    causal_package: Optional[Any] = None
    artifact_refs: Dict[str, str] = field(default_factory=dict)
    artifacts: Optional[Any] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mission_outcome": self.mission_outcome,
            "root_cause": self.root_cause,
            "causal_status": self.causal_status,
            "human_explanation": self.human_explanation is not None,
            "causal_package": self.causal_package is not None,
            "artifact_refs": dict(self.artifact_refs),
            "error": self.error,
        }


def load_btrace_artifacts_from_dir(out_dir: Path) -> Dict[str, Any]:
    """Load exported step artifacts from a BTRACE output directory."""
    out: Dict[str, Any] = {"scenario_dir": str(out_dir.resolve())}
    for filename in _BTRACE_ARTIFACT_FILES:
        path = out_dir / filename
        if path.is_file():
            key = filename.replace(".json", "")
            out[key] = json.loads(path.read_text(encoding="utf-8"))
    return out


def run_failure_btrace_diagnosis(
    *,
    execution: KIOSExecutionResult,
    out_dir: Path,
    scenario_name: str,
    goal_predicates: Optional[List[str]] = None,
    btrace_fn: Optional[BtraceCallable] = None,
    openai_api_key: Optional[str] = None,
) -> KIOSBtraceDiagnosisResult:
    """Run FAILURE-gated BTRACE on current execution evidence only."""
    if execution.mission_outcome == "SUCCESS":
        return KIOSBtraceDiagnosisResult(
            mission_outcome="SUCCESS",
            error="BTRACE skipped for SUCCESS execution",
        )
    if execution.status == "EXECUTION_ERROR":
        return KIOSBtraceDiagnosisResult(
            mission_outcome="FAILURE",
            error="BTRACE skipped for EXECUTION_ERROR",
        )

    metadata: Dict[str, Any] = {
        "scenario": scenario_name,
        "domain": "kios_assembly",
        "execution_run_id": execution.execution_run_id,
        "kios_tree_result": {"result": execution.tree_status},
        "goal_predicates": list(goal_predicates or []),
        "failed_node": execution.failed_node,
        "trigger": "FAILURE_GATED",
    }

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    if btrace_fn is not None:
        artifacts = btrace_fn(
            tick_records=execution.trace,
            structure_map=execution.structure_map,
            out_dir=out_dir,
            scenario_name=scenario_name,
            metadata=metadata,
            runtime_result=execution.tree_status,
            openai_api_key=openai_api_key,
        )
    else:
        from btrace.integrations.kios.pipeline import run_btrace_on_kios_trace

        artifacts = run_btrace_on_kios_trace(
            tick_records=execution.trace,
            structure_map=execution.structure_map,
            out_dir=out_dir,
            scenario_name=scenario_name,
            metadata=metadata,
            runtime_result=execution.tree_status,
            openai_api_key=openai_api_key,
            write_matrix=False,
        )

    artifact_map = {k: str(Path(v).resolve()) for k, v in (artifacts.paths or {}).items()}
    step16_path = out_dir / "step16_final_causal_diagnosis.json"
    if step16_path.is_file():
        artifact_map["step16_final_causal_diagnosis"] = str(step16_path.resolve())

    causal_status = None
    causal_package = None
    try:
        from btrace.integrations.kios_repair.diagnosis_adapter import build_causal_diagnosis_package

        loaded = load_btrace_artifacts_from_dir(out_dir)
        causal_package = build_causal_diagnosis_package(
            loaded,
            failed_node_override=execution.failed_node,
            validate=True,
        )
        causal_status = getattr(causal_package, "final_status", None)
    except Exception:
        causal_package = None

    step16 = {}
    if step16_path.is_file():
        step16 = json.loads(step16_path.read_text(encoding="utf-8"))
    primary_v2 = step16.get("primary_root_cause_v2") if isinstance(step16, dict) else None
    if causal_status is None and isinstance(primary_v2, dict):
        causal_status = primary_v2.get("status")

    root_cause = artifacts.root_cause
    if root_cause is None and isinstance(step16, dict):
        primary = step16.get("primary_root_cause")
        if isinstance(primary, dict):
            root_cause = primary

    human = {
        "mission_outcome": artifacts.mission_outcome,
        "root_cause": root_cause,
        "merit_composite": artifacts.merit_composite,
        "scenario": scenario_name,
    }

    return KIOSBtraceDiagnosisResult(
        mission_outcome=str(artifacts.mission_outcome or "FAILURE"),
        root_cause=root_cause if isinstance(root_cause, dict) else None,
        causal_status=str(causal_status) if causal_status is not None else None,
        human_explanation=human,
        causal_package=causal_package,
        artifact_refs=artifact_map,
        artifacts=artifacts,
    )
