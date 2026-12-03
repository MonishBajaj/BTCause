"""K2 unit tests (no live LLM required)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
CORAL = REPO / "coral_pipeline"
if str(CORAL) not in sys.path:
    sys.path.insert(0, str(CORAL))

from btrace.integrations.kios_repair.assisted_prompt import (
    NoBtraceGuidedRepairTarget,
    compose_assisted_target,
    build_invoke_request,
)
from btrace.integrations.kios_repair.context import ARM_ASSISTED, ARM_ORIGINAL
from btrace.integrations.kios_repair.diagnosis_adapter import build_package_for_scenario
from btrace.integrations.kios_repair.dto import (
    FINAL_UNKNOWN,
    GUIDANCE_NONE,
    CausalDiagnosisPackage,
)
from btrace.integrations.kios_repair.guidance import resolve_assisted_authority
from btrace.integrations.kios_repair.isolation import (
    assert_no_repair_feedback_apis,
    kios_main_imports_btrace,
    shared_causal_imports_kios_repair,
)


PHASE33 = (
    CORAL
    / "btrace_outputs"
    / "baselines"
    / "phase33_corrected_benchmark_fidelity"
)


def test_assisted_prompt_confirmed_contains_authority():
    pkg = build_package_for_scenario("delete_change_tool_branch", root=PHASE33)
    text = compose_assisted_target("assemble lamp", pkg)
    assert "BTRACE-ASSISTED REPAIR MODE" in text
    assert "assemble lamp" in text
    assert "causally confirmed" in text.lower() or "Confirmed root cause" in text
    assert "failed execution node" in text.lower()


def test_assisted_prompt_possible_preserves_unconfirmed():
    pkg = build_package_for_scenario("wrong_gripper_param", root=PHASE33)
    text = compose_assisted_target("assemble lamp", pkg)
    assert "did not confirm" in text.lower() or "unconfirmed" in text.lower()
    assert "causally confirmed" not in text.lower().split("did not confirm")[0]


def test_no_guidance_raises_not_silent_baseline():
    pkg = CausalDiagnosisPackage(
        diagnosis_id="x",
        trace_run_id="t",
        final_status=FINAL_UNKNOWN,
        confirmed_root_cause=None,
        possible_root_causes=[],
        excluded_root_causes=[],
        failed_execution_node=None,
        causal_guidance_available=False,
    )
    auth = resolve_assisted_authority(pkg)
    assert auth.guidance_status == GUIDANCE_NONE
    with pytest.raises(NoBtraceGuidedRepairTarget):
        compose_assisted_target("task", pkg)


def test_baseline_invoke_has_no_btrace():
    req = build_invoke_request(
        target="task",
        initial_world_state={},
        runtime_world_state={},
        last_behavior_tree={"name": "x"},
        last_failed_node=None,
        arm=ARM_ORIGINAL,
    )
    assert "BTRACE" not in req["target"]


def test_assisted_invoke_differs_only_in_target():
    pkg = build_package_for_scenario("delete_change_tool_branch", root=PHASE33)
    base = build_invoke_request(
        target="task",
        initial_world_state={"a": 1},
        runtime_world_state={"b": 2},
        last_behavior_tree={"name": "root"},
        last_failed_node={"name": "tip"},
        arm=ARM_ORIGINAL,
    )
    assisted = build_invoke_request(
        target="task",
        initial_world_state={"a": 1},
        runtime_world_state={"b": 2},
        last_behavior_tree={"name": "root"},
        last_failed_node={"name": "tip"},
        arm=ARM_ASSISTED,
        btrace_diagnosis=pkg,
    )
    assert base["initial_world_state"] == assisted["initial_world_state"]
    assert base["last_behavior_tree"] == assisted["last_behavior_tree"]
    assert base["last_failed_node"] == assisted["last_failed_node"]
    assert base["target"] != assisted["target"]


def test_dependency_isolation():
    assert_no_repair_feedback_apis()
    assert kios_main_imports_btrace() == []
    assert shared_causal_imports_kios_repair() == []
