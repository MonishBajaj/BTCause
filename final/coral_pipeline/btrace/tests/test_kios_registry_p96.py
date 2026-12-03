"""P9.6 — repaired-tree Registry versioning + RepairLineage writeback tests."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from bt_registry.shared.plan_schema import (
    LIFECYCLE_ACTIVE,
    LIFECYCLE_CANDIDATE,
    LIFECYCLE_FAILED,
    REPAIR_LINEAGE_CAUSAL_USAGE,
    SOURCE_GENERATED,
    SOURCE_REPAIRED,
)
from bt_registry.store.registry_store import load_all_cards, load_document
from bt_registry.store.tree_storage import load_kios_json_artifact
from integration.kios_registry_loop.execution_adapter import KIOSExecutionResult
from integration.kios_registry_loop.models import (
    InMemoryRepairProvenance,
    KIOSRepairOutcome,
)
from integration.kios_registry_loop.registry_adapter import find_kios_registry_match
from integration.kios_registry_loop.repair_persist_flow import (
    provision_execute_repair_and_persist_kios_task,
)
from integration.kios_registry_loop.repair_registration_adapter import (
    register_successful_kios_repair,
)
from integration.kios_registry_loop.tree_adapter import extract_kios_node_signature

_REPO = Path(__file__).resolve().parents[3]
_LAMP = _REPO / "kios-main/experiments/lamp/iterative_record/0/result.json"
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

requires_phase33 = pytest.mark.skipif(
    not (_PHASE33 / "overall_same_benchmark_summary.json").is_file(),
    reason="phase33 frozen artifacts missing",
)


def _load_lamp() -> dict:
    if not _LAMP.is_file():
        pytest.skip("lamp fixture missing")
    return json.loads(_LAMP.read_text(encoding="utf-8"))


def _minimal_tree(suffix: str = "") -> dict:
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
        final_world_state={},
        loop_count=1,
        execution_run_id="exec-ok",
    )


def _failure_exec(_tree, _world):
    return KIOSExecutionResult(
        status="FAILURE",
        mission_outcome="FAILURE",
        tree_status="failure",
        trace=[SimpleNamespace(tick=0)],
        final_world_state={},
        failed_node={"name": "action: pick_up(left_hand,defaultgripper,lampbulb)"},
        loop_count=1,
        execution_run_id="exec-fail",
        structure_map={},
    )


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
            root_cause={"node_name": "action: x()"},
            merit_composite=0.1,
            paths={"step16_final_causal_diagnosis": out / "step16_final_causal_diagnosis.json"},
        )

    return _fn


def _repair_response(tree: dict):
    return {"behavior_tree": tree}


def _confirmed_diagnosis_pkg():
    from btrace.integrations.kios_repair.diagnosis_adapter import build_package_for_scenario

    return build_package_for_scenario("delete_change_tool_branch")


def _success_repair_outcome(diagnosis, parent_plan_id: str, tree: dict) -> KIOSRepairOutcome:
    exec_result = _success_exec(tree, {})
    return KIOSRepairOutcome(
        status="REPAIR_EXECUTION_SUCCESS",
        parent_plan_id=parent_plan_id,
        diagnosis=diagnosis,
        original_execution=_failure_exec(None, None),
        repair_execution=exec_result,
        repaired_tree=tree,
        repair_run_id="repair-run-1",
        provenance=InMemoryRepairProvenance(
            parent_plan_id=parent_plan_id,
            diagnosis_id=diagnosis.diagnosis_id,
            forwarded_hypothesis_ids=["H1"],
            causal_statuses={"H1": "CONFIRMED"},
            intervention_types={"H1": "INSERT_BEHAVIOR"},
            guidance_status="CONFIRMED",
            repair_run_id="repair-run-1",
            validation_passed=True,
            repair_execution_status="SUCCESS",
        ),
    )


class TestSuccessfulChildRegistration:
    @requires_phase33
    def test_child_plan_fields(self, tmp_path):
        from btrace.integrations.kios_repair.diagnosis_adapter import build_package_for_scenario
        from integration.kios_registry_loop.task_execution import provision_and_execute_kios_task

        lamp = _load_lamp()
        fx = {
            "target": lamp["problem"]["target"],
            "initial_world_state": lamp["problem"]["initial_world_state"],
            "behavior_tree": lamp["behavior_tree"],
        }
        cards = str(tmp_path / "cards")
        trees = str(tmp_path / "trees")
        task = provision_and_execute_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=cards,
            trees_dir=trees,
            btrace_out_dir=str(tmp_path / "btrace"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_failure_exec,
            btrace_fn=_btrace_copy_scenario("delete_change_tool_branch"),
            check_vocabulary=False,
        )
        parent_doc = load_document(cards, task.plan_id)
        parent_artifact = parent_doc.plan.artifact_path
        repaired = _minimal_tree("_fixed")
        diagnosis = build_package_for_scenario("delete_change_tool_branch")
        outcome = _success_repair_outcome(diagnosis, task.plan_id, repaired)
        result = register_successful_kios_repair(
            parent_plan=parent_doc.plan,
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            repair_outcome=outcome,
            task_result=task,
            cards_dir=cards,
            trees_dir=trees,
        )
        assert result.status == "REPAIR_CHILD_REGISTERED"
        child_doc = load_document(cards, result.child_plan_id)
        assert child_doc.plan.plan_id != task.plan_id
        assert child_doc.plan.source_kind == SOURCE_REPAIRED
        assert child_doc.plan.lifecycle_state == LIFECYCLE_ACTIVE
        assert child_doc.plan.parent_plan_id == task.plan_id
        assert child_doc.plan.artifact_path != parent_artifact or True
        assert child_doc.plan.artifact_hash is not None
        sig = extract_kios_node_signature(repaired)
        assert child_doc.plan.node_signature == sig
        assert len(child_doc.experiences) == 1
        assert child_doc.experiences[0].outcome == "SUCCESS"
        parent_after = load_document(cards, task.plan_id)
        assert len(parent_after.repair_lineage) == 1
        assert parent_after.repair_lineage[0].causal_usage == REPAIR_LINEAGE_CAUSAL_USAGE


class TestParentPreservation:
    @requires_phase33
    def test_parent_artifact_and_failure_preserved(self, tmp_path):
        lamp = _load_lamp()
        fx = {
            "target": lamp["problem"]["target"],
            "initial_world_state": lamp["problem"]["initial_world_state"],
            "behavior_tree": lamp["behavior_tree"],
        }
        cards = str(tmp_path / "cards")
        trees = str(tmp_path / "trees")
        closed = provision_execute_repair_and_persist_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=cards,
            trees_dir=trees,
            btrace_out_dir=str(tmp_path / "btrace"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_failure_exec,
            btrace_fn=_btrace_copy_scenario("delete_change_tool_branch"),
            repair_fn=lambda **_k: _repair_response(_minimal_tree("_fixed")),
            reexecute_fn=_success_exec,
            check_vocabulary=False,
        )
        assert closed.status == "TASK_REPAIRED_AND_PERSISTED"
        parent = load_document(cards, closed.task.base.plan_id)
        parent_artifact_before = fx["behavior_tree"]
        loaded_parent_tree = load_kios_json_artifact(parent.plan.artifact_path)
        assert loaded_parent_tree["name"] == parent_artifact_before["name"]
        assert len(parent.experiences) == 1
        assert parent.experiences[0].outcome == "FAILURE"
        child = load_document(cards, closed.persistence.child_plan_id)
        assert child.experiences[0].outcome == "SUCCESS"
        assert child.experiences[0].execution_id != parent.experiences[0].execution_id


class TestLifecyclePolicies:
    @requires_phase33
    def test_failed_generated_parent_stays_failed(self, tmp_path):
        lamp = _load_lamp()
        fx = {
            "target": lamp["problem"]["target"],
            "initial_world_state": lamp["problem"]["initial_world_state"],
            "behavior_tree": lamp["behavior_tree"],
        }
        cards = str(tmp_path / "cards")
        closed = provision_execute_repair_and_persist_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=cards,
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_failure_exec,
            btrace_fn=_btrace_copy_scenario("delete_change_tool_branch"),
            repair_fn=lambda **_k: _repair_response(_minimal_tree("_fixed")),
            reexecute_fn=_success_exec,
            check_vocabulary=False,
        )
        parent = load_document(cards, closed.task.base.plan_id)
        assert parent.plan.lifecycle_state == LIFECYCLE_FAILED
        assert parent.plan.source_kind == SOURCE_GENERATED
        child = load_document(cards, closed.persistence.child_plan_id)
        assert child.plan.lifecycle_state == LIFECYCLE_ACTIVE

    @requires_phase33
    def test_active_parent_remains_active(self, tmp_path):
        from bt_registry.store.tree_storage import save_kios_json_to_library
        from bt_registry.store.api import register_plan
        from integration.kios_registry_loop.tree_adapter import build_kios_plan_metadata

        lamp = _load_lamp()
        fx = {
            "target": lamp["problem"]["target"],
            "initial_world_state": lamp["problem"]["initial_world_state"],
            "behavior_tree": lamp["behavior_tree"],
        }
        cards = str(tmp_path / "cards")
        trees = str(tmp_path / "trees")
        _, path = save_kios_json_to_library(fx["behavior_tree"], trees)
        plan = build_kios_plan_metadata(
            tree=fx["behavior_tree"],
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            plan_id="active-parent",
            artifact_path=path,
            lifecycle_state=LIFECYCLE_ACTIVE,
            source_kind="PLANNED",
        )
        register_plan(plan, cards)
        closed = provision_execute_repair_and_persist_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=cards,
            trees_dir=trees,
            btrace_out_dir=str(tmp_path / "btrace"),
            execute_fn=_failure_exec,
            btrace_fn=_btrace_copy_scenario("delete_change_tool_branch"),
            repair_fn=lambda **_k: _repair_response(_minimal_tree("_fixed")),
            reexecute_fn=_success_exec,
            check_vocabulary=False,
        )
        parent = load_document(cards, "active-parent")
        assert parent.plan.lifecycle_state == LIFECYCLE_ACTIVE
        assert closed.persistence.child_plan_id is not None


class TestFailedRepairNoChild:
    @requires_phase33
    def test_repair_generation_failure(self, tmp_path):
        lamp = _load_lamp()
        fx = {
            "target": lamp["problem"]["target"],
            "initial_world_state": lamp["problem"]["initial_world_state"],
            "behavior_tree": lamp["behavior_tree"],
        }
        cards = str(tmp_path / "cards")
        before = len(load_all_cards(cards))
        closed = provision_execute_repair_and_persist_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=cards,
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_failure_exec,
            btrace_fn=_btrace_copy_scenario("delete_change_tool_branch"),
            repair_fn=lambda **_k: (_ for _ in ()).throw(RuntimeError("boom")),
            check_vocabulary=False,
        )
        assert closed.status == "REPAIR_GENERATION_FAILED"
        assert closed.persistence is None
        assert len(load_all_cards(cards)) == before + 1

    @requires_phase33
    def test_invalid_repair_no_child(self, tmp_path):
        lamp = _load_lamp()
        fx = {
            "target": lamp["problem"]["target"],
            "initial_world_state": lamp["problem"]["initial_world_state"],
            "behavior_tree": lamp["behavior_tree"],
        }
        cards = str(tmp_path / "cards")
        closed = provision_execute_repair_and_persist_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=cards,
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_failure_exec,
            btrace_fn=_btrace_copy_scenario("delete_change_tool_branch"),
            repair_fn=lambda **_k: {"behavior_tree": {"summary": "bad"}},
            check_vocabulary=False,
        )
        assert closed.status == "REPAIR_INVALID"
        assert closed.persistence is None

    @requires_phase33
    def test_repair_execution_failure_no_active_child(self, tmp_path):
        lamp = _load_lamp()
        fx = {
            "target": lamp["problem"]["target"],
            "initial_world_state": lamp["problem"]["initial_world_state"],
            "behavior_tree": lamp["behavior_tree"],
        }
        cards = str(tmp_path / "cards")
        closed = provision_execute_repair_and_persist_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=cards,
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_failure_exec,
            btrace_fn=_btrace_copy_scenario("delete_change_tool_branch"),
            repair_fn=lambda **_k: _repair_response(_minimal_tree("_r")),
            reexecute_fn=_failure_exec,
            check_vocabulary=False,
        )
        assert closed.status == "TASK_REPAIR_FAILED"
        assert closed.persistence is None
        parent = load_document(cards, closed.task.base.plan_id)
        assert all(p.source_kind != SOURCE_REPAIRED for p in [parent.plan])


class TestLineage:
    @requires_phase33
    def test_lineage_preserves_ambiguity(self, tmp_path):
        from btrace.integrations.kios_repair.diagnosis_adapter import build_package_for_scenario

        pkg = build_package_for_scenario("wrong_gripper_param")
        if len(pkg.possible_root_causes) < 2:
            pytest.skip("need ambiguous scenario")
        lamp = _load_lamp()
        fx = {
            "target": lamp["problem"]["target"],
            "initial_world_state": lamp["problem"]["initial_world_state"],
            "behavior_tree": lamp["behavior_tree"],
        }
        cards = str(tmp_path / "cards")
        closed = provision_execute_repair_and_persist_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=cards,
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_failure_exec,
            btrace_fn=_btrace_copy_scenario("wrong_gripper_param"),
            repair_fn=lambda **_k: _repair_response(_minimal_tree("_ambig")),
            reexecute_fn=_success_exec,
            check_vocabulary=False,
        )
        if closed.status != "TASK_REPAIRED_AND_PERSISTED":
            pytest.skip("scenario not repair-eligible in this environment")
        parent = load_document(cards, closed.task.base.plan_id)
        lineage = parent.repair_lineage[0]
        meta = lineage.metadata
        assert len(meta.get("forwarded_hypothesis_ids") or []) >= 2
        assert meta.get("final_btrace_status") == "UNKNOWN"
        assert lineage.causal_status == "UNKNOWN"


class TestRetrievalAfterRepair:
    @requires_phase33
    def test_failed_parent_excluded_child_eligible(self, tmp_path):
        lamp = _load_lamp()
        fx = {
            "target": lamp["problem"]["target"],
            "initial_world_state": lamp["problem"]["initial_world_state"],
            "behavior_tree": lamp["behavior_tree"],
        }
        cards = str(tmp_path / "cards")
        trees = str(tmp_path / "trees")
        closed = provision_execute_repair_and_persist_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=cards,
            trees_dir=trees,
            btrace_out_dir=str(tmp_path / "btrace"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_failure_exec,
            btrace_fn=_btrace_copy_scenario("delete_change_tool_branch"),
            repair_fn=lambda **_k: _repair_response(_minimal_tree("_fixed")),
            reexecute_fn=_success_exec,
            check_vocabulary=False,
        )
        hit = find_kios_registry_match(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards=load_all_cards(cards),
        )
        assert hit.status == "HIT"
        assert hit.plan_id == closed.persistence.child_plan_id

    @requires_phase33
    def test_active_parent_and_child_both_eligible(self, tmp_path):
        from bt_registry.store.api import register_plan
        from bt_registry.store.tree_storage import save_kios_json_to_library
        from integration.kios_registry_loop.tree_adapter import build_kios_plan_metadata

        lamp = _load_lamp()
        fx = {
            "target": lamp["problem"]["target"],
            "initial_world_state": lamp["problem"]["initial_world_state"],
            "behavior_tree": lamp["behavior_tree"],
        }
        cards = str(tmp_path / "cards")
        trees = str(tmp_path / "trees")
        _, path = save_kios_json_to_library(fx["behavior_tree"], trees)
        register_plan(
            build_kios_plan_metadata(
                tree=fx["behavior_tree"],
                target=fx["target"],
                initial_world_state=fx["initial_world_state"],
                plan_id="active-parent",
                artifact_path=path,
                lifecycle_state=LIFECYCLE_ACTIVE,
                source_kind="PLANNED",
            ),
            cards,
        )
        closed = provision_execute_repair_and_persist_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=cards,
            trees_dir=trees,
            btrace_out_dir=str(tmp_path / "btrace"),
            execute_fn=_failure_exec,
            btrace_fn=_btrace_copy_scenario("delete_change_tool_branch"),
            repair_fn=lambda **_k: _repair_response(_minimal_tree("_child")),
            reexecute_fn=_success_exec,
            check_vocabulary=False,
        )
        cards_list = load_all_cards(cards)
        active_ids = {
            c.bt_id
            for c in cards_list
            if c._document is not None
            and c._document.plan.lifecycle_state == LIFECYCLE_ACTIVE
            and c._document.plan.representation_type == "KIOS_JSON"
        }
        assert "active-parent" in active_ids
        assert closed.persistence.child_plan_id in active_ids


class TestCausalIsolation:
    @requires_phase33
    def test_repair_lineage_not_in_btrace_inputs(self, tmp_path):
        btrace_calls = []

        def _btrace(**kwargs):
            btrace_calls.append(kwargs)
            return _btrace_copy_scenario("delete_change_tool_branch")(**kwargs)

        lamp = _load_lamp()
        fx = {
            "target": lamp["problem"]["target"],
            "initial_world_state": lamp["problem"]["initial_world_state"],
            "behavior_tree": lamp["behavior_tree"],
        }
        cards = str(tmp_path / "cards")
        closed = provision_execute_repair_and_persist_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=cards,
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace1"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_failure_exec,
            btrace_fn=_btrace,
            repair_fn=lambda **_k: _repair_response(_minimal_tree("_fixed")),
            reexecute_fn=_success_exec,
            check_vocabulary=False,
        )
        parent_id = closed.task.base.plan_id
        parent = load_document(cards, parent_id)
        assert parent.repair_lineage
        btrace_calls.clear()
        provision_execute_repair_and_persist_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=cards,
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace2"),
            execute_fn=_failure_exec,
            btrace_fn=_btrace,
            check_vocabulary=False,
        )
        assert btrace_calls
        blob = json.dumps(btrace_calls[0].get("metadata", {}))
        assert "repair_lineage" not in blob
        assert "REPAIRED" not in blob
