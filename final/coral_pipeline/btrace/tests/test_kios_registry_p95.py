"""P9.5 — bounded BTRACE → KIOS repair → validation → re-execution tests."""

from __future__ import annotations

import json
import os
import shutil
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

from btrace.integrations.kios_repair.dto import (
    FINAL_CONFIRMED,
    FINAL_UNKNOWN,
    REPAIR_DIRECT,
    STATUS_CONFIRMED,
    STATUS_CONTRADICTED,
    STATUS_POSSIBLE,
    STATUS_POSSIBLE_UNCONFIRMED,
    CausalCandidate,
    CausalDiagnosisPackage,
)
from btrace.integrations.kios_repair.guidance import resolve_assisted_authority
from bt_registry.store.registry_store import load_document
from integration.kios_registry_loop.execution_adapter import KIOSExecutionResult
from integration.kios_registry_loop.models import MAX_REPAIR_ATTEMPTS
from integration.kios_registry_loop.repair_adapter import (
    collect_repair_provenance_metadata,
    is_repair_eligible,
    repair_kios_plan_from_btrace,
)
from integration.kios_registry_loop.repair_flow import (
    handle_bounded_kios_repair,
    provision_execute_and_repair_kios_task,
)
from integration.kios_registry_loop.task_execution import provision_and_execute_kios_task
from integration.kios_registry_loop.tree_adapter import build_kios_plan_metadata
from integration.kios_registry_loop.validation_adapter import validate_kios_repair_candidate

_REPO = Path(__file__).resolve().parents[3]
_LAMP = _REPO / "kios-main/experiments/lamp/iterative_record/0/result.json"
_KIOS_PKG = _REPO / "kios-main/kios_bt_planning"
_KIOS_DATA = _REPO / "kios-main/data"
_PHASE33 = (
    _REPO
    / "coral_pipeline/btrace_outputs/baselines/phase33_corrected_benchmark_fidelity"
)
_BTRACE_FILES = (
    "step0_metadata.json",
    "step1_tick_capture.json",
    "step11_semantic_hypotheses.json",
    "step13_semantic_actual_causes.json",
    "step14_causal_evidence_ledger.json",
    "step15_executable_replay.json",
    "step15b_counterfactual_escalation.json",
    "step16_final_causal_diagnosis.json",
)


def _kios_runtime_available() -> bool:
    if not _KIOS_PKG.is_dir() or not _LAMP.is_file():
        return False
    if str(_KIOS_PKG) not in sys.path:
        sys.path.insert(0, str(_KIOS_PKG))
    os.environ.setdefault("KIOS_DATA_DIR", str(_KIOS_DATA))
    try:
        import py_trees  # noqa: F401
        from kios_bt.behavior_nodes import ActionNodeSim  # noqa: F401
    except Exception:
        return False
    return True


requires_kios = pytest.mark.skipif(not _kios_runtime_available(), reason="kios runtime unavailable")
requires_phase33 = pytest.mark.skipif(
    not (_PHASE33 / "overall_same_benchmark_summary.json").is_file(),
    reason="phase33 frozen artifacts missing",
)


def _load_lamp() -> dict:
    if not _LAMP.is_file():
        pytest.skip("lamp fixture missing")
    data = json.loads(_LAMP.read_text(encoding="utf-8"))
    return {
        "target": data["problem"]["target"],
        "initial_world_state": data["problem"]["initial_world_state"],
        "behavior_tree": data["behavior_tree"],
    }


def _minimal_tree(name_suffix: str = "") -> dict:
    suffix = name_suffix or ""
    return {
        "name": "selector: root()",
        "summary": "root",
        "children": [
            {"name": "target: is_screwed_to(lampbulb,lampbase)", "summary": "g"},
            {
                "name": "sequence: work()",
                "summary": "w",
                "children": [
                    {"name": "precondition: is_empty(defaultgripper)", "summary": "p"},
                    {
                        "name": f"action: pick_up(left_hand,defaultgripper,lampbulb){suffix}",
                        "summary": "a",
                    },
                ],
            },
        ],
    }


def _fake_gen(tree: dict):
    def _g(target: str, world: dict) -> dict:
        return {"behavior_tree": tree}

    return _g


def _success_exec(_tree, _world):
    return KIOSExecutionResult(
        status="SUCCESS",
        mission_outcome="SUCCESS",
        tree_status="success",
        trace=[],
        final_world_state={"objects": ["mutated"]},
        loop_count=3,
        execution_run_id="exec-ok",
        summary="ok",
    )


def _failure_exec(_tree, _world):
    return KIOSExecutionResult(
        status="FAILURE",
        mission_outcome="FAILURE",
        tree_status="failure",
        trace=[SimpleNamespace(tick=0)],
        final_world_state={"objects": ["failed_state"]},
        failed_node={"name": "action: pick_up(left_hand,defaultgripper,lampbulb)"},
        loop_count=2,
        execution_run_id="exec-fail",
        structure_map={},
        summary="failed",
    )


def _error_exec(_tree, _world):
    return KIOSExecutionResult(
        status="EXECUTION_ERROR",
        mission_outcome="FAILURE",
        tree_status="error",
        runtime_error="boom",
        execution_run_id="exec-err",
    )


def _confirmed_pkg() -> CausalDiagnosisPackage:
    confirmed = CausalCandidate(
        hypothesis_id="H-conf",
        hypothesis_type="MISSING_BEHAVIOR_CANDIDATE",
        subject="change_tool",
        causal_status=STATUS_CONFIRMED,
        validated_intervention_kind="INSERT_BEHAVIOR",
        repairability=REPAIR_DIRECT,
        display="MissingBehavior(change_tool)",
    )
    return CausalDiagnosisPackage(
        diagnosis_id="diag-confirmed",
        trace_run_id="t1",
        final_status=FINAL_CONFIRMED,
        confirmed_root_cause=confirmed,
        possible_root_causes=[],
        excluded_root_causes=[],
        failed_execution_node=None,
        causal_guidance_available=True,
    )


def _unknown_with_possible_pkg() -> CausalDiagnosisPackage:
    p1 = CausalCandidate(
        hypothesis_id="H-p1",
        hypothesis_type="PARAMETER_AMBIGUITY",
        subject="gripper",
        causal_status=STATUS_POSSIBLE_UNCONFIRMED,
        validated_intervention_kind="REPLACE_PARAMETER",
        repairability=REPAIR_DIRECT,
        display="Param(gripper)=defaultgripper",
    )
    p2 = CausalCandidate(
        hypothesis_id="H-p2",
        hypothesis_type="PARAMETER_AMBIGUITY",
        subject="gripper",
        causal_status=STATUS_POSSIBLE,
        validated_intervention_kind="REPLACE_PARAMETER",
        repairability=REPAIR_DIRECT,
        display="Param(gripper)=clampgripper",
    )
    return CausalDiagnosisPackage(
        diagnosis_id="diag-ambiguous",
        trace_run_id="t2",
        final_status=FINAL_UNKNOWN,
        confirmed_root_cause=None,
        possible_root_causes=[p1, p2],
        excluded_root_causes=[],
        failed_execution_node=None,
        causal_guidance_available=True,
    )


def _no_eligible_pkg() -> CausalDiagnosisPackage:
    excluded = CausalCandidate(
        hypothesis_id="H-ex",
        hypothesis_type="BEHAVIOR_EXECUTION_FAILURE",
        subject="screw",
        causal_status=STATUS_CONTRADICTED,
        display="BehaviorOutcome(screw)=FAILURE",
    )
    return CausalDiagnosisPackage(
        diagnosis_id="diag-none",
        trace_run_id="t3",
        final_status=FINAL_UNKNOWN,
        confirmed_root_cause=None,
        possible_root_causes=[],
        excluded_root_causes=[excluded],
        failed_execution_node=None,
        causal_guidance_available=False,
    )


def _btrace_no_eligible_guidance():
    """BTRACE output with UNKNOWN + only contradicted causes (no repair target)."""

    def _fn(**kwargs):
        out = Path(kwargs["out_dir"])
        out.mkdir(parents=True, exist_ok=True)
        step16 = {
            "primary_root_cause_v2": "UNKNOWN",
            "primary_root_cause": {},
            "inconclusive_causes": [],
            "replay_contradicted": [
                {
                    "cause_id": "hypothesis:H-excluded",
                    "hypothesis_id": "H-excluded",
                    "display": "BehaviorOutcome(screw)=FAILURE",
                    "causal_status": "CONTRADICTED",
                }
            ],
        }
        (out / "step16_final_causal_diagnosis.json").write_text(
            json.dumps(step16), encoding="utf-8"
        )
        (out / "step11_semantic_hypotheses.json").write_text(
            json.dumps({"hypotheses": []}), encoding="utf-8"
        )
        (out / "step13_semantic_actual_causes.json").write_text(
            json.dumps({"actual_causes": []}), encoding="utf-8"
        )
        return SimpleNamespace(
            mission_outcome="FAILURE",
            root_cause=None,
            merit_composite=0.0,
            paths={"step16_final_causal_diagnosis": out / "step16_final_causal_diagnosis.json"},
        )

    return _fn


def _btrace_copy_scenario(scenario_id: str):
    from btrace.integrations.kios_repair.diagnosis_adapter import resolve_scenario_dir

    src = resolve_scenario_dir(scenario_id, root=_PHASE33)

    def _fn(**kwargs):
        out = Path(kwargs["out_dir"])
        out.mkdir(parents=True, exist_ok=True)
        for name in _BTRACE_FILES:
            src_file = src / name
            if src_file.is_file():
                shutil.copy(src_file, out / name)
        return SimpleNamespace(
            mission_outcome="FAILURE",
            root_cause={"node_name": kwargs.get("metadata", {}).get("failed_node", {}).get("name")},
            merit_composite=0.2,
            paths={"step16_final_causal_diagnosis": out / "step16_final_causal_diagnosis.json"},
        )

    return _fn


def _repair_response(tree: dict):
    return {"behavior_tree": tree}


class TestRepairEligibility:
    def test_confirmed_eligible(self):
        assert is_repair_eligible(_confirmed_pkg()) is True

    def test_unknown_with_possible_eligible(self):
        pkg = _unknown_with_possible_pkg()
        assert pkg.final_status == FINAL_UNKNOWN
        assert is_repair_eligible(pkg) is True

    def test_possible_unconfirmed_preserved_in_provenance(self):
        pkg = _unknown_with_possible_pkg()
        meta = collect_repair_provenance_metadata(pkg)
        assert "H-p1" in meta["forwarded_hypothesis_ids"]
        assert meta["causal_statuses"]["H-p1"] == STATUS_POSSIBLE_UNCONFIRMED
        assert meta["final_status"] == FINAL_UNKNOWN

    def test_excluded_only_not_eligible(self):
        assert is_repair_eligible(_no_eligible_pkg()) is False

    def test_ambiguity_no_ranking(self):
        pkg = _unknown_with_possible_pkg()
        meta = collect_repair_provenance_metadata(pkg)
        assert len(meta["forwarded_hypothesis_ids"]) == 2
        assert meta["forwarded_hypothesis_ids"] == ["H-p1", "H-p2"]
        auth = resolve_assisted_authority(pkg)
        assert len(auth.primary_candidates) == 2


class TestRepairInvocation:
    def test_diagnosis_passed_unchanged_to_repair_fn(self):
        pkg = _confirmed_pkg()
        seen = []

        def _repair(**kwargs):
            seen.append(kwargs)
            return _repair_response(_minimal_tree("_fixed"))

        repair_kios_plan_from_btrace(
            target="is_screwed_to(lampbulb,lampbase)",
            initial_world_state={"objects": []},
            failed_tree=_minimal_tree(),
            execution=_failure_exec(None, None),
            diagnosis=pkg,
            repair_fn=_repair,
        )
        assert len(seen) == 1
        assert seen[0]["btrace_diagnosis"] is pkg
        from btrace.integrations.kios_repair.context import ARM_ASSISTED

        assert seen[0]["arm"] == ARM_ASSISTED

    def test_repair_exception_returns_failed(self):
        def _boom(**_kwargs):
            raise RuntimeError("llm down")

        result = repair_kios_plan_from_btrace(
            target="goal()",
            initial_world_state={},
            failed_tree=_minimal_tree(),
            execution=_failure_exec(None, None),
            diagnosis=_confirmed_pkg(),
            repair_fn=_boom,
        )
        assert result.status == "REPAIR_GENERATION_FAILED"

    def test_malformed_repair_output(self):
        result = repair_kios_plan_from_btrace(
            target="goal()",
            initial_world_state={},
            failed_tree=_minimal_tree(),
            execution=_failure_exec(None, None),
            diagnosis=_confirmed_pkg(),
            repair_fn=lambda **_k: {"not_a_tree": True},
        )
        assert result.status == "INVALID_REPAIR_OUTPUT"


class TestValidation:
    def test_valid_repair_accepted(self):
        result = validate_kios_repair_candidate(_minimal_tree(), check_vocabulary=False)
        assert result.valid is True
        assert result.checks.get("valid_repair_candidate") is True

    def test_malformed_repair_rejected(self):
        result = validate_kios_repair_candidate({"name": ""}, check_vocabulary=False)
        assert result.valid is False


class TestBoundedRepairFlow:
    def test_valid_repair_reexecuted_once(self):
        worlds = []
        repairs = []

        def _repair(**_k):
            repairs.append(1)
            return _repair_response(_minimal_tree("_fixed"))

        def _reexec(tree, world):
            worlds.append(deepcopy(world))
            return _success_exec(tree, world)

        outcome = handle_bounded_kios_repair(
            target="is_screwed_to(lampbulb,lampbase)",
            initial_world_state={"objects": ["initial"]},
            failed_tree=_minimal_tree(),
            original_execution=_failure_exec(None, None),
            diagnosis=_confirmed_pkg(),
            repair_fn=_repair,
            reexecute_fn=_reexec,
            check_vocabulary=False,
        )
        assert outcome.status == "REPAIR_EXECUTION_SUCCESS"
        assert len(repairs) == 1
        assert worlds == [{"objects": ["initial"]}]

    def test_invalid_repair_not_executed(self):
        exec_calls = []

        def _reexec(tree, world):
            exec_calls.append(1)
            return _success_exec(tree, world)

        outcome = handle_bounded_kios_repair(
            target="goal()",
            initial_world_state={},
            failed_tree=_minimal_tree(),
            original_execution=_failure_exec(None, None),
            diagnosis=_confirmed_pkg(),
            repair_fn=lambda **_k: {"behavior_tree": {"name": "bad"}},
            reexecute_fn=_reexec,
            check_vocabulary=False,
        )
        assert outcome.status == "REPAIR_INVALID"
        assert exec_calls == []

    def test_no_eligible_guidance_skips_repair(self):
        repairs = []

        outcome = handle_bounded_kios_repair(
            target="goal()",
            initial_world_state={},
            failed_tree=_minimal_tree(),
            original_execution=_failure_exec(None, None),
            diagnosis=_no_eligible_pkg(),
            repair_fn=lambda **_k: repairs.append(1),
            check_vocabulary=False,
        )
        assert outcome.status == "NO_ELIGIBLE_GUIDANCE"
        assert repairs == []

    @requires_phase33
    def test_failed_reexec_no_second_btrace(self, tmp_path):
        fx = _load_lamp()
        btrace_calls = []

        def _btrace(**kwargs):
            btrace_calls.append(1)
            return _btrace_copy_scenario("delete_change_tool_branch")(**kwargs)

        result = provision_execute_and_repair_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=str(tmp_path / "cards"),
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_failure_exec,
            btrace_fn=_btrace,
            repair_fn=lambda **_k: _repair_response(_minimal_tree("_r")),
            reexecute_fn=_failure_exec,
            check_vocabulary=False,
        )
        assert result.status == "TASK_REPAIR_FAILED"
        assert len(btrace_calls) == 1
        assert result.repair_attempts == 1


class TestMaxRepairAttempts:
    def test_constant_is_one(self):
        assert MAX_REPAIR_ATTEMPTS == 1


class TestIntegration:
    def test_success_path_unaffected(self, tmp_path):
        fx = _load_lamp()
        repairs = []
        result = provision_execute_and_repair_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=str(tmp_path / "cards"),
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_success_exec,
            repair_fn=lambda **_k: repairs.append(1),
            check_vocabulary=False,
        )
        p94 = provision_and_execute_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=str(tmp_path / "cards2"),
            trees_dir=str(tmp_path / "trees2"),
            btrace_out_dir=str(tmp_path / "btrace2"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_success_exec,
            check_vocabulary=False,
        )
        assert result.status == "TASK_SUCCESS"
        assert result.repair_attempts == 0
        assert repairs == []
        assert p94.status == result.base.status

    @requires_phase33
    def test_failure_confirmed_repair_success(self, tmp_path):
        fx = _load_lamp()
        repairs = []
        reexecs = []

        def _repair(**_k):
            repairs.append(1)
            return _repair_response(_minimal_tree("_fixed"))

        result = provision_execute_and_repair_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=str(tmp_path / "cards"),
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_failure_exec,
            btrace_fn=_btrace_copy_scenario("delete_change_tool_branch"),
            repair_fn=_repair,
            reexecute_fn=lambda t, w: (reexecs.append(1) or _success_exec(t, w)),
            check_vocabulary=False,
        )
        assert result.status == "TASK_REPAIRED_SUCCESS"
        assert len(repairs) == 1
        assert len(reexecs) == 1
        doc = load_document(str(tmp_path / "cards"), result.base.plan_id)
        assert not doc.repair_lineage

    @requires_phase33
    def test_failure_repair_still_fails(self, tmp_path):
        fx = _load_lamp()
        result = provision_execute_and_repair_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=str(tmp_path / "cards"),
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_failure_exec,
            btrace_fn=_btrace_copy_scenario("delete_change_tool_branch"),
            repair_fn=lambda **_k: _repair_response(_minimal_tree("_r")),
            reexecute_fn=_failure_exec,
            check_vocabulary=False,
        )
        assert result.status == "TASK_REPAIR_FAILED"
        assert result.repair is not None
        assert result.repair.repair_execution is not None

    def test_unknown_no_eligible_no_repair(self, tmp_path):
        fx = _load_lamp()
        repairs = []
        result = provision_execute_and_repair_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=str(tmp_path / "cards"),
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_failure_exec,
            btrace_fn=_btrace_no_eligible_guidance(),
            repair_fn=lambda **_k: repairs.append(1),
            check_vocabulary=False,
        )
        assert result.status == "TASK_FAILURE_DIAGNOSED_NO_REPAIR"
        assert repairs == []
        assert result.repair_attempts == 0
        assert result.base.diagnosis is not None

    @requires_phase33
    def test_unknown_with_possible_unconfirmed_forwarded(self, tmp_path):
        fx = _load_lamp()
        captured = []

        def _repair(**kwargs):
            captured.append(kwargs["btrace_diagnosis"])
            return _repair_response(_minimal_tree("_ambig"))

        result = provision_execute_and_repair_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=str(tmp_path / "cards"),
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_failure_exec,
            btrace_fn=_btrace_copy_scenario("wrong_gripper_param"),
            repair_fn=_repair,
            reexecute_fn=_success_exec,
            check_vocabulary=False,
        )
        if not is_repair_eligible(captured[0]) if captured else False:
            pytest.skip("frozen scenario has no eligible possibles")
        assert result.repair_attempts == 1
        pkg = captured[0]
        assert pkg.final_status == FINAL_UNKNOWN
        assert pkg.confirmed_root_cause is None

    @requires_phase33
    def test_ambiguous_parameter_diagnosis(self, tmp_path):
        from btrace.integrations.kios_repair.diagnosis_adapter import build_package_for_scenario

        pkg = build_package_for_scenario("wrong_gripper_param")
        if len(pkg.possible_root_causes) < 2:
            pytest.skip("scenario has <2 possibles")
        meta = collect_repair_provenance_metadata(pkg)
        assert len(meta["forwarded_hypothesis_ids"]) >= 2

    @requires_phase33
    def test_repair_generation_error(self, tmp_path):
        fx = _load_lamp()
        result = provision_execute_and_repair_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=str(tmp_path / "cards"),
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_failure_exec,
            btrace_fn=_btrace_copy_scenario("delete_change_tool_branch"),
            repair_fn=lambda **_k: (_ for _ in ()).throw(RuntimeError("repair boom")),
            check_vocabulary=False,
        )
        assert result.status == "REPAIR_GENERATION_FAILED"
        assert result.repair is not None
        assert result.repair.repair_execution is None

    @requires_phase33
    def test_invalid_repaired_tree(self, tmp_path):
        fx = _load_lamp()
        result = provision_execute_and_repair_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=str(tmp_path / "cards"),
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_failure_exec,
            btrace_fn=_btrace_copy_scenario("delete_change_tool_branch"),
            repair_fn=lambda **_k: {"behavior_tree": {"summary": "no name"}},
            reexecute_fn=_success_exec,
            check_vocabulary=False,
        )
        assert result.status == "REPAIR_INVALID"
        assert result.repair.repair_execution is None

    def test_execution_error_skips_repair(self, tmp_path):
        repairs = []
        fx = _load_lamp()
        result = provision_execute_and_repair_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=str(tmp_path / "cards"),
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_error_exec,
            repair_fn=lambda **_k: repairs.append(1),
            check_vocabulary=False,
        )
        assert result.status == "EXECUTION_ERROR"
        assert repairs == []


@requires_kios
class TestRealBtracePlumbing:
    def test_real_diagnosis_through_repair_interface(self, tmp_path):
        from btrace.integrations.kios.symbolic_runner import BlockActionFault, run_kios_skeleton

        fx = _load_lamp()
        captured = []

        def _real_exec(tree, world):
            return run_kios_skeleton(tree, world, block_actions=[BlockActionFault("screw")])

        def _fake_repair(**kwargs):
            captured.append(kwargs.get("btrace_diagnosis"))
            return _repair_response(_minimal_tree("_plumb"))

        result = provision_execute_and_repair_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=str(tmp_path / "cards"),
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace_real"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_real_exec,
            repair_fn=_fake_repair,
            reexecute_fn=_success_exec,
            check_vocabulary=False,
        )
        assert result.base.mission_outcome == "FAILURE"
        if result.status == "TASK_FAILURE_DIAGNOSED_NO_REPAIR":
            pytest.skip("real BTRACE produced no eligible repair guidance")
        assert captured, "repair_fn should receive diagnosis when eligible"
        assert result.repair_attempts <= MAX_REPAIR_ATTEMPTS
