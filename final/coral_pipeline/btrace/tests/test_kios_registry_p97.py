"""P9.7 — full closed-loop integration validation (validation only, no LLM)."""

from __future__ import annotations

import json
import shutil
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from btrace.integrations.kios_repair.dto import (
    FINAL_UNKNOWN,
    STATUS_POSSIBLE,
    STATUS_POSSIBLE_UNCONFIRMED,
    CausalCandidate,
    CausalDiagnosisPackage,
)
from btrace.integrations.kios_repair.guidance import render_causal_guidance, resolve_assisted_authority
from bt_registry.shared.plan_schema import (
    LIFECYCLE_ACTIVE,
    LIFECYCLE_CANDIDATE,
    LIFECYCLE_FAILED,
    REPRESENTATION_BTML,
    REPRESENTATION_KIOS_JSON,
    SOURCE_GENERATED,
    SOURCE_PLANNED,
    SOURCE_REPAIRED,
)
from bt_registry.shared.records import (
    DiagnosticAnnotation,
    ExperienceRecord,
    RepairLineageRecord,
    diagnostic_provenance,
    observed_execution_provenance,
    repair_lineage_provenance,
)
from bt_registry.store.api import register_plan
from bt_registry.store.registry_store import load_all_cards, load_document, save_document
from bt_registry.store.tree_storage import load_kios_json_artifact, save_kios_json_to_library, stable_artifact_hash
from integration.kios_registry_loop.execution_adapter import KIOSExecutionResult
from integration.kios_registry_loop.lifecycle_trace import CallCounter, derive_lifecycle_trace
from integration.kios_registry_loop.models import MAX_REPAIR_ATTEMPTS
from integration.kios_registry_loop.registry_adapter import find_kios_registry_match
from integration.kios_registry_loop.repair_adapter import is_repair_eligible
from integration.kios_registry_loop.repair_persist_flow import (
    provision_execute_repair_and_persist_kios_task,
)
from integration.kios_registry_loop.repair_registration_adapter import (
    register_successful_kios_repair,
)
from integration.kios_registry_loop.tree_adapter import build_kios_plan_metadata, load_kios_tree_from_plan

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
    data = json.loads(_LAMP.read_text(encoding="utf-8"))
    return {
        "target": data["problem"]["target"],
        "initial_world_state": data["problem"]["initial_world_state"],
        "behavior_tree": data["behavior_tree"],
    }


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


def _error_exec(_tree, _world):
    return KIOSExecutionResult(
        status="EXECUTION_ERROR",
        mission_outcome="FAILURE",
        tree_status="error",
        runtime_error="boom",
        execution_run_id="exec-err",
    )


def _btrace_no_eligible():
    def _fn(**kwargs):
        out = Path(kwargs["out_dir"])
        out.mkdir(parents=True, exist_ok=True)
        step16 = {
            "primary_root_cause_v2": "UNKNOWN",
            "primary_root_cause": {},
            "inconclusive_causes": [],
            "replay_contradicted": [
                {
                    "cause_id": "hypothesis:H-ex",
                    "hypothesis_id": "H-ex",
                    "display": "x",
                    "causal_status": "CONTRADICTED",
                }
            ],
        }
        (out / "step16_final_causal_diagnosis.json").write_text(json.dumps(step16), encoding="utf-8")
        (out / "step11_semantic_hypotheses.json").write_text(json.dumps({"hypotheses": []}), encoding="utf-8")
        (out / "step13_semantic_actual_causes.json").write_text(json.dumps({"actual_causes": []}), encoding="utf-8")
        return SimpleNamespace(mission_outcome="FAILURE", root_cause=None, merit_composite=0.0, paths={})

    return _fn


def _btrace_copy(scenario_id: str):
    from btrace.integrations.kios_repair.diagnosis_adapter import resolve_scenario_dir

    src = resolve_scenario_dir(scenario_id, root=_PHASE33)

    def _fn(**kwargs):
        out = Path(kwargs["out_dir"])
        out.mkdir(parents=True, exist_ok=True)
        for name in _BTRACE_FILES:
            f = src / name
            if f.is_file():
                shutil.copy(f, out / name)
        return SimpleNamespace(
            mission_outcome="FAILURE",
            root_cause={"node_name": "action: x()"},
            merit_composite=0.1,
            paths={"step16_final_causal_diagnosis": out / "step16_final_causal_diagnosis.json"},
        )

    return _fn


def _repair_resp(tree: dict):
    return {"behavior_tree": tree}


def _run_closed(fx, tmp_path, counters: CallCounter, **kwargs):
    gen = kwargs.pop("generate_fn", _fake_gen(fx["behavior_tree"]))
    exec_fn = kwargs.pop("execute_fn", _failure_exec)
    btrace = kwargs.pop("btrace_fn", None)
    repair = kwargs.pop("repair_fn", None)
    reexec = kwargs.pop("reexecute_fn", None)

    wrapped = {
        "generate_fn": counters.wrap("generation", gen),
        "execute_fn": counters.wrap("initial_execution", exec_fn),
    }
    if btrace is not None:
        wrapped["btrace_fn"] = counters.wrap("btrace", btrace)
    if repair is not None:
        wrapped["repair_fn"] = counters.wrap("repair", repair)
    if reexec is not None:
        wrapped["reexecute_fn"] = counters.wrap("repair_execution", reexec)

    counters.counts["registry_lookup"] = 1
    result = provision_execute_repair_and_persist_kios_task(
        target=fx["target"],
        initial_world_state=fx["initial_world_state"],
        cards_dir=str(tmp_path / "cards"),
        trees_dir=str(tmp_path / "trees"),
        btrace_out_dir=str(tmp_path / "btrace"),
        check_vocabulary=False,
        **wrapped,
        **kwargs,
    )
    if result.persistence and result.persistence.status == "REPAIR_CHILD_REGISTERED":
        counters.counts["child_registration"] = 1
    return result


def _register_active(fx, tmp_path, plan_id: str = "active-hit"):
    cards = str(tmp_path / "cards")
    trees = str(tmp_path / "trees")
    _, path = save_kios_json_to_library(fx["behavior_tree"], trees)
    plan = build_kios_plan_metadata(
        tree=fx["behavior_tree"],
        target=fx["target"],
        initial_world_state=fx["initial_world_state"],
        plan_id=plan_id,
        artifact_path=path,
        lifecycle_state=LIFECYCLE_ACTIVE,
        source_kind=SOURCE_PLANNED,
    )
    register_plan(plan, cards)
    return cards, trees


@requires_phase33
class TestScenarioMatrix:
    def test_s1_active_hit_success(self, tmp_path):
        fx = _load_lamp()
        _register_active(fx, tmp_path)
        c = CallCounter()
        r = _run_closed(fx, tmp_path, c, execute_fn=_success_exec)
        trace = derive_lifecycle_trace(r, scenario_id="S1", call_counts=c.to_dict())
        assert r.status == "TASK_SUCCESS"
        assert "REGISTRY_HIT" in trace.states
        assert c.counts["generation"] == 0
        assert c.counts["btrace"] == 0
        assert c.counts.get("repair", 0) == 0
        doc = load_document(str(tmp_path / "cards"), "active-hit")
        assert doc.plan.lifecycle_state == LIFECYCLE_ACTIVE
        assert len(doc.experiences) == 1
        assert not doc.repair_lineage

    def test_s2_miss_generate_success(self, tmp_path):
        fx = _load_lamp()
        c = CallCounter()
        r = _run_closed(fx, tmp_path, c, execute_fn=_success_exec)
        trace = derive_lifecycle_trace(r, scenario_id="S2", call_counts=c.to_dict())
        assert r.status == "TASK_SUCCESS"
        assert "REGISTRY_MISS" in trace.states
        assert "CANDIDATE_REGISTERED" in trace.states
        assert c.counts["generation"] == 1
        doc = load_document(str(tmp_path / "cards"), r.task.base.plan_id)
        assert doc.plan.lifecycle_state == LIFECYCLE_ACTIVE
        assert doc.plan.source_kind == SOURCE_GENERATED
        assert r.task.base.plan_id == doc.plan.plan_id

    def test_s3_active_failure_no_repair(self, tmp_path):
        fx = _load_lamp()
        _register_active(fx, tmp_path, "active-fail")
        c = CallCounter()
        r = _run_closed(fx, tmp_path, c, btrace_fn=_btrace_no_eligible())
        assert r.status == "TASK_FAILURE_DIAGNOSED_NO_REPAIR"
        assert c.counts.get("repair", 0) == 0
        doc = load_document(str(tmp_path / "cards"), "active-fail")
        assert doc.plan.lifecycle_state == LIFECYCLE_ACTIVE
        assert len(doc.experiences) == 1
        assert doc.experiences[0].outcome == "FAILURE"

    def test_s4_failed_generated_full_repair(self, tmp_path):
        fx = _load_lamp()
        c = CallCounter()
        r = _run_closed(
            fx,
            tmp_path,
            c,
            btrace_fn=_btrace_copy("delete_change_tool_branch"),
            repair_fn=lambda **_k: _repair_resp(_minimal_tree("_fixed")),
            reexecute_fn=_success_exec,
        )
        trace = derive_lifecycle_trace(r, scenario_id="S4", call_counts=c.to_dict())
        assert r.status == "TASK_REPAIRED_AND_PERSISTED"
        assert c.counts["generation"] == 1
        assert c.counts["btrace"] == 1
        assert c.counts["repair"] == 1
        assert c.counts["repair_execution"] == 1
        assert c.counts["child_registration"] == 1
        parent = load_document(str(tmp_path / "cards"), r.task.base.plan_id)
        assert parent.plan.lifecycle_state == LIFECYCLE_FAILED
        child = load_document(str(tmp_path / "cards"), r.persistence.child_plan_id)
        assert child.plan.source_kind == SOURCE_REPAIRED
        assert child.plan.lifecycle_state == LIFECYCLE_ACTIVE
        assert len(parent.repair_lineage) == 1
        assert "REPAIR_CHILD_REGISTERED" in trace.states

    def test_s5_active_parent_repair_success(self, tmp_path):
        fx = _load_lamp()
        _register_active(fx, tmp_path, "active-parent")
        c = CallCounter()
        r = _run_closed(
            fx,
            tmp_path,
            c,
            btrace_fn=_btrace_copy("delete_change_tool_branch"),
            repair_fn=lambda **_k: _repair_resp(_minimal_tree("_child")),
            reexecute_fn=_success_exec,
        )
        assert r.status == "TASK_REPAIRED_AND_PERSISTED"
        parent = load_document(str(tmp_path / "cards"), "active-parent")
        assert parent.plan.lifecycle_state == LIFECYCLE_ACTIVE
        child = load_document(str(tmp_path / "cards"), r.persistence.child_plan_id)
        assert child.plan.lifecycle_state == LIFECYCLE_ACTIVE

    def test_s6_repair_generation_failure(self, tmp_path):
        fx = _load_lamp()
        c = CallCounter()
        r = _run_closed(
            fx,
            tmp_path,
            c,
            btrace_fn=_btrace_copy("delete_change_tool_branch"),
            repair_fn=lambda **_k: (_ for _ in ()).throw(RuntimeError("gen fail")),
        )
        assert r.status == "REPAIR_GENERATION_FAILED"
        assert r.persistence is None
        assert len([p for p in load_all_cards(str(tmp_path / "cards")) if p._document and p._document.plan.source_kind == SOURCE_REPAIRED]) == 0

    def test_s7_invalid_repair(self, tmp_path):
        fx = _load_lamp()
        c = CallCounter()
        r = _run_closed(
            fx,
            tmp_path,
            c,
            btrace_fn=_btrace_copy("delete_change_tool_branch"),
            repair_fn=lambda **_k: {"behavior_tree": {"summary": "bad"}},
        )
        assert r.status == "REPAIR_INVALID"
        assert c.counts.get("repair_execution", 0) == 0

    def test_s8_valid_repair_reexec_failure(self, tmp_path):
        fx = _load_lamp()
        c = CallCounter()
        r = _run_closed(
            fx,
            tmp_path,
            c,
            btrace_fn=_btrace_copy("delete_change_tool_branch"),
            repair_fn=lambda **_k: _repair_resp(_minimal_tree("_r")),
            reexecute_fn=_failure_exec,
        )
        assert r.status == "TASK_REPAIR_FAILED"
        assert c.counts["btrace"] == 1
        assert c.counts["repair"] == 1
        assert r.persistence is None

    def test_s9_unknown_possible_unconfirmed(self, tmp_path):
        from btrace.integrations.kios_repair.diagnosis_adapter import build_package_for_scenario

        pkg = build_package_for_scenario("wrong_gripper_param")
        if not is_repair_eligible(pkg):
            pytest.skip("fixture has no eligible guidance")
        assert pkg.final_status == FINAL_UNKNOWN
        fx = _load_lamp()
        c = CallCounter()
        r = _run_closed(
            fx,
            tmp_path,
            c,
            btrace_fn=_btrace_copy("wrong_gripper_param"),
            repair_fn=lambda **_k: _repair_resp(_minimal_tree("_u")),
            reexecute_fn=_success_exec,
        )
        if r.status == "TASK_REPAIRED_AND_PERSISTED":
            parent = load_document(str(tmp_path / "cards"), r.task.base.plan_id)
            meta = parent.repair_lineage[0].metadata
            assert meta.get("final_btrace_status") == FINAL_UNKNOWN

    def test_s10_multi_hypothesis_ambiguity(self, tmp_path):
        from btrace.integrations.kios_repair.diagnosis_adapter import build_package_for_scenario

        pkg = build_package_for_scenario("wrong_gripper_param")
        if len(pkg.possible_root_causes) < 2:
            pytest.skip("need >=2 possibles")
        auth = resolve_assisted_authority(pkg)
        assert len(auth.primary_candidates) >= 2

    def test_s11_replay_contradicted_excluded(self):
        from btrace.integrations.kios_repair.diagnosis_adapter import build_package_for_scenario

        pkg = build_package_for_scenario("remove_hold_default_t0")
        excluded = {c.hypothesis_id or c.cause_id for c in pkg.excluded_root_causes}
        assert excluded
        for c in pkg.possible_root_causes:
            assert (c.hypothesis_id or c.cause_id) not in excluded
        text = render_causal_guidance(pkg)
        assert "contradicted" in text.lower() or is_repair_eligible(pkg)

    def test_s12_execution_error(self, tmp_path):
        fx = _load_lamp()
        c = CallCounter()
        r = _run_closed(fx, tmp_path, c, execute_fn=_error_exec)
        assert r.status == "EXECUTION_ERROR"
        assert c.counts.get("btrace", 0) == 0
        assert r.persistence is None


@requires_phase33
class TestHistoricalCausalIsolation:
    def test_btrace_metadata_identical_with_history(self, tmp_path):
        btrace_a = []
        btrace_b = []

        def _capture(store, **kwargs):
            store.append(dict(kwargs.get("metadata", {})))
            return _btrace_copy("delete_change_tool_branch")(**kwargs)

        fx = _load_lamp()
        cards_clean = str(tmp_path / "cards_clean")
        cards_hist = str(tmp_path / "cards_hist")
        trees = str(tmp_path / "trees")

        for cards in (cards_clean, cards_hist):
            _, path = save_kios_json_to_library(fx["behavior_tree"], trees)
            register_plan(
                build_kios_plan_metadata(
                    tree=fx["behavior_tree"],
                    target=fx["target"],
                    initial_world_state=fx["initial_world_state"],
                    plan_id="iso-plan",
                    artifact_path=path,
                    lifecycle_state=LIFECYCLE_ACTIVE,
                    source_kind=SOURCE_PLANNED,
                ),
                cards,
            )

        now = datetime.now(timezone.utc)
        doc = load_document(cards_hist, "iso-plan")
        doc.experiences.append(
            ExperienceRecord(
                execution_id="old-e",
                plan_id="iso-plan",
                domain_id=doc.plan.domain_id,
                outcome="FAILURE",
                merit_score=0.1,
                timestamp=now,
                provenance=observed_execution_provenance(doc.plan.domain_id, created_at=now),
            )
        )
        doc.diagnostics.append(
            DiagnosticAnnotation(
                annotation_id="old-d",
                execution_id="old-e",
                plan_id="iso-plan",
                diagnostic_system="btrace",
                diagnostic_version="old",
                root_cause="oracle_fault()",
                causal_status="CONFIRMED",
                timestamp=now,
                provenance=diagnostic_provenance(doc.plan.domain_id, created_at=now),
            )
        )
        doc.repair_lineage.append(
            RepairLineageRecord(
                repair_id="old-rep",
                parent_plan_id="iso-plan",
                child_plan_id="old-child",
                timestamp=now,
                provenance=repair_lineage_provenance(doc.plan.domain_id, created_at=now),
                metadata={"forwarded_hypothesis_ids": ["H-old"]},
            )
        )
        save_document(doc, cards_hist)

        provision_execute_repair_and_persist_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=cards_clean,
            trees_dir=trees,
            btrace_out_dir=str(tmp_path / "b1"),
            execute_fn=_failure_exec,
            btrace_fn=lambda **kw: _capture(btrace_a, **kw),
            check_vocabulary=False,
        )
        provision_execute_repair_and_persist_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=cards_hist,
            trees_dir=trees,
            btrace_out_dir=str(tmp_path / "b2"),
            execute_fn=_failure_exec,
            btrace_fn=lambda **kw: _capture(btrace_b, **kw),
            check_vocabulary=False,
        )
        assert btrace_a and btrace_b
        keys = {"domain", "failed_node", "goal_predicates", "kios_tree_result", "trigger", "scenario"}
        a_proj = {k: btrace_a[0].get(k) for k in keys}
        b_proj = {k: btrace_b[0].get(k) for k in keys}
        assert a_proj == b_proj
        blob = json.dumps(btrace_b[0])
        assert "oracle_fault" not in blob
        assert "repair_lineage" not in blob
        assert "H-old" not in blob


@requires_phase33
class TestParentChildIntegrity:
    def test_failure_and_success_chain(self, tmp_path):
        fx = _load_lamp()
        r = _run_closed(
            fx,
            tmp_path,
            CallCounter(),
            btrace_fn=_btrace_copy("delete_change_tool_branch"),
            repair_fn=lambda **_k: _repair_resp(_minimal_tree("_fixed")),
            reexecute_fn=_success_exec,
        )
        assert r.status == "TASK_REPAIRED_AND_PERSISTED"
        parent = load_document(str(tmp_path / "cards"), r.task.base.plan_id)
        child = load_document(str(tmp_path / "cards"), r.persistence.child_plan_id)
        lineage = parent.repair_lineage[0]
        assert parent.experiences[0].outcome == "FAILURE"
        assert child.experiences[0].outcome == "SUCCESS"
        assert lineage.parent_plan_id == parent.plan.plan_id
        assert lineage.child_plan_id == child.plan.plan_id
        assert lineage.parent_execution_id == r.task.base.writeback.get("execution_id")


@requires_phase33
class TestRetrievalAfterRepair:
    def test_r1_failed_parent_child_eligible(self, tmp_path):
        fx = _load_lamp()
        r = _run_closed(
            fx,
            tmp_path,
            CallCounter(),
            btrace_fn=_btrace_copy("delete_change_tool_branch"),
            repair_fn=lambda **_k: _repair_resp(_minimal_tree("_fixed")),
            reexecute_fn=_success_exec,
        )
        cards = load_all_cards(str(tmp_path / "cards"))
        hit = find_kios_registry_match(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards=cards,
        )
        assert hit.status == "HIT"
        assert hit.plan_id == r.persistence.child_plan_id

    def test_r2_both_active_no_scorer_change(self, tmp_path):
        fx = _load_lamp()
        _register_active(fx, tmp_path, "active-parent")
        r = _run_closed(
            fx,
            tmp_path,
            CallCounter(),
            btrace_fn=_btrace_copy("delete_change_tool_branch"),
            repair_fn=lambda **_k: _repair_resp(_minimal_tree("_child")),
            reexecute_fn=_success_exec,
        )
        cards = load_all_cards(str(tmp_path / "cards"))
        active = [
            c.bt_id
            for c in cards
            if c._document and c._document.plan.lifecycle_state == LIFECYCLE_ACTIVE
        ]
        assert "active-parent" in active
        assert r.persistence.child_plan_id in active


@requires_phase33
class TestDuplicateProtection:
    def test_same_repair_twice(self, tmp_path):
        from integration.kios_registry_loop.task_execution import provision_and_execute_kios_task

        fx = _load_lamp()
        cards = str(tmp_path / "cards")
        trees = str(tmp_path / "trees")
        task = provision_and_execute_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=cards,
            trees_dir=trees,
            btrace_out_dir=str(tmp_path / "b"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_failure_exec,
            btrace_fn=_btrace_copy("delete_change_tool_branch"),
            check_vocabulary=False,
        )
        from btrace.integrations.kios_repair.diagnosis_adapter import build_package_for_scenario

        diagnosis = build_package_for_scenario("delete_change_tool_branch")
        tree = _minimal_tree("_fixed")
        outcome = __import__(
            "integration.kios_registry_loop.models", fromlist=["KIOSRepairOutcome"]
        ).KIOSRepairOutcome(
            status="REPAIR_EXECUTION_SUCCESS",
            parent_plan_id=task.plan_id,
            diagnosis=diagnosis,
            repair_execution=_success_exec(tree, {}),
            repaired_tree=tree,
            repair_run_id="same-run-id",
        )
        parent = load_document(cards, task.plan_id).plan
        r1 = register_successful_kios_repair(
            parent_plan=parent,
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            repair_outcome=outcome,
            task_result=task,
            cards_dir=cards,
            trees_dir=trees,
        )
        r2 = register_successful_kios_repair(
            parent_plan=parent,
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            repair_outcome=outcome,
            task_result=task,
            cards_dir=cards,
            trees_dir=trees,
        )
        assert r1.status == "REPAIR_CHILD_REGISTERED"
        assert r2.status == "DUPLICATE_REPAIR_ARTIFACT"
        parent_doc = load_document(cards, task.plan_id)
        assert len(parent_doc.repair_lineage) == 1


@requires_phase33
class TestArtifactIntegrity:
    def test_hashes_and_roundtrip(self, tmp_path):
        fx = _load_lamp()
        r = _run_closed(
            fx,
            tmp_path,
            CallCounter(),
            btrace_fn=_btrace_copy("delete_change_tool_branch"),
            repair_fn=lambda **_k: _repair_resp(_minimal_tree("_fixed")),
            reexecute_fn=_success_exec,
        )
        parent = load_document(str(tmp_path / "cards"), r.task.base.plan_id)
        child = load_document(str(tmp_path / "cards"), r.persistence.child_plan_id)
        parent_hash_before = parent.plan.artifact_hash
        parent_reload = load_document(str(tmp_path / "cards"), r.task.base.plan_id)
        assert parent_reload.plan.artifact_hash == parent_hash_before
        on_disk = stable_artifact_hash(
            representation_type=REPRESENTATION_KIOS_JSON,
            tree=load_kios_json_artifact(child.plan.artifact_path),
        )
        assert on_disk == child.plan.artifact_hash
        loaded, _meta = load_kios_tree_from_plan(child.plan)
        assert loaded["name"] == _minimal_tree("_fixed")["name"]


@requires_phase33
class TestRetryBound:
    def test_max_repair_attempts_constant(self):
        assert MAX_REPAIR_ATTEMPTS == 1

    def test_s8_single_btrace_repair(self, tmp_path):
        fx = _load_lamp()
        c = CallCounter()
        _run_closed(
            fx,
            tmp_path,
            c,
            btrace_fn=_btrace_copy("delete_change_tool_branch"),
            repair_fn=lambda **_k: _repair_resp(_minimal_tree("_r")),
            reexecute_fn=_failure_exec,
        )
        assert c.counts["btrace"] == 1
        assert c.counts["repair"] == 1
        assert c.counts["repair_execution"] == 1


@requires_phase33
class TestTransactionFailures:
    def test_t1_artifact_save_fails(self, tmp_path):
        fx = _load_lamp()
        from integration.kios_registry_loop.task_execution import provision_and_execute_kios_task

        base = provision_and_execute_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=str(tmp_path / "cards"),
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "b"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_failure_exec,
            btrace_fn=_btrace_copy("delete_change_tool_branch"),
            check_vocabulary=False,
        )
        from btrace.integrations.kios_repair.diagnosis_adapter import build_package_for_scenario
        from integration.kios_registry_loop.models import KIOSRepairOutcome

        outcome = KIOSRepairOutcome(
            status="REPAIR_EXECUTION_SUCCESS",
            parent_plan_id=base.plan_id,
            diagnosis=build_package_for_scenario("delete_change_tool_branch"),
            repair_execution=_success_exec(_minimal_tree("_f"), {}),
            repaired_tree=_minimal_tree("_f"),
            repair_run_id="t1",
        )
        parent = load_document(str(tmp_path / "cards"), base.plan_id).plan
        with patch(
            "integration.kios_registry_loop.repair_registration_adapter.save_kios_json_to_library",
            side_effect=OSError("disk full"),
        ):
            r = register_successful_kios_repair(
                parent_plan=parent,
                target=fx["target"],
                initial_world_state=fx["initial_world_state"],
                repair_outcome=outcome,
                task_result=base,
                cards_dir=str(tmp_path / "cards"),
                trees_dir=str(tmp_path / "trees"),
            )
        assert r.status == "REPAIR_PERSISTENCE_FAILED"
        assert load_document(str(tmp_path / "cards"), base.plan_id).repair_lineage == []


@requires_phase33
class TestRepresentationIsolation:
    def test_kios_ignores_btml(self, tmp_path):
        from bt_registry.shared.records import PlanRecord, legacy_import_provenance

        fx = _load_lamp()
        cards = str(tmp_path / "cards")
        now = datetime.now(timezone.utc)
        btml_plan = PlanRecord(
            plan_id="btml-only",
            domain_id="kios_lab",
            btml_path="/fake/path.btml",
            artifact_path="/fake/path.btml",
            goal_predicates=set(fx["target"].split()),
            node_signature={"action: x()"},
            nl_description="btml",
            key_objects=[],
            provenance=legacy_import_provenance("kios_lab", created_at=now),
            created_at=now,
            updated_at=now,
            representation_type=REPRESENTATION_BTML,
            lifecycle_state=LIFECYCLE_ACTIVE,
        )
        register_plan(btml_plan, cards)
        _, kpath = save_kios_json_to_library(fx["behavior_tree"], str(tmp_path / "trees"))
        register_plan(
            build_kios_plan_metadata(
                tree=fx["behavior_tree"],
                target=fx["target"],
                initial_world_state=fx["initial_world_state"],
                plan_id="kios-active",
                artifact_path=kpath,
                lifecycle_state=LIFECYCLE_ACTIVE,
            ),
            cards,
        )
        hit = find_kios_registry_match(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards=load_all_cards(cards),
        )
        assert hit.status == "HIT"
        assert hit.plan_id == "kios-active"


class TestFailureStateCompleteness:
    @requires_phase33
    @pytest.mark.parametrize(
        "status",
        [
            "TASK_SUCCESS",
            "TASK_FAILURE_DIAGNOSED_NO_REPAIR",
            "REPAIR_GENERATION_FAILED",
            "REPAIR_INVALID",
            "TASK_REPAIR_FAILED",
            "TASK_REPAIRED_AND_PERSISTED",
            "EXECUTION_ERROR",
        ],
    )
    def test_terminal_status_explicit(self, tmp_path, status):
        fx = _load_lamp()
        kwargs = {}
        if status == "TASK_SUCCESS":
            kwargs["execute_fn"] = _success_exec
        elif status == "TASK_FAILURE_DIAGNOSED_NO_REPAIR":
            kwargs["btrace_fn"] = _btrace_no_eligible()
        elif status == "REPAIR_GENERATION_FAILED":
            kwargs["btrace_fn"] = _btrace_copy("delete_change_tool_branch")
            kwargs["repair_fn"] = lambda **_k: (_ for _ in ()).throw(RuntimeError("x"))
        elif status == "REPAIR_INVALID":
            kwargs["btrace_fn"] = _btrace_copy("delete_change_tool_branch")
            kwargs["repair_fn"] = lambda **_k: {"behavior_tree": {}}
        elif status == "TASK_REPAIR_FAILED":
            kwargs["btrace_fn"] = _btrace_copy("delete_change_tool_branch")
            kwargs["repair_fn"] = lambda **_k: _repair_resp(_minimal_tree("_r"))
            kwargs["reexecute_fn"] = _failure_exec
        elif status == "TASK_REPAIRED_AND_PERSISTED":
            kwargs["btrace_fn"] = _btrace_copy("delete_change_tool_branch")
            kwargs["repair_fn"] = lambda **_k: _repair_resp(_minimal_tree("_f"))
            kwargs["reexecute_fn"] = _success_exec
        elif status == "EXECUTION_ERROR":
            kwargs["execute_fn"] = _error_exec
        if status != "TASK_SUCCESS" and status != "EXECUTION_ERROR":
            if "btrace_fn" not in kwargs and status.startswith("REPAIR"):
                kwargs["btrace_fn"] = _btrace_copy("delete_change_tool_branch")
        r = _run_closed(fx, tmp_path, CallCounter(), **kwargs)
        assert r.status == status
        assert r.status is not None
