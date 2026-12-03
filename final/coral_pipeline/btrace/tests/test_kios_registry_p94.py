"""P9.4 — execution orchestration + ACTIVE promotion + failure-triggered BTRACE tests."""

from __future__ import annotations

import ast
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from bt_registry.shared.data_types import document_to_bt_card
from bt_registry.shared.plan_schema import (
    LIFECYCLE_ACTIVE,
    LIFECYCLE_CANDIDATE,
    LIFECYCLE_FAILED,
    SOURCE_GENERATED,
    SOURCE_PLANNED,
)
from bt_registry.shared.provenance import SOURCE_GENERATED_UNVERIFIED, make_provenance
from bt_registry.shared.records import (
    DiagnosticAnnotation,
    PlanRecord,
    RegistryDocument,
    diagnostic_provenance,
)
from bt_registry.store.api import register_plan
from bt_registry.store.registry_store import load_all_cards, load_document
from bt_registry.store.tree_storage import save_kios_json_to_library
from integration.kios_registry_loop.btrace_adapter import run_failure_btrace_diagnosis
from integration.kios_registry_loop.execution_adapter import (
    KIOSExecutionResult,
    execute_kios_plan,
)
from integration.kios_registry_loop.task_execution import provision_and_execute_kios_task
from integration.kios_registry_loop.tree_adapter import build_kios_plan_metadata
from integration.kios_registry_loop.writeback_adapter import (
    handle_kios_execution_failure,
    handle_kios_execution_success,
)

_REPO = Path(__file__).resolve().parents[3]
_LAMP = _REPO / "kios-main/experiments/lamp/iterative_record/0/result.json"
_KIOS_PKG = _REPO / "kios-main/kios_bt_planning"
_KIOS_DATA = _REPO / "kios-main/data"
_PKG = _REPO / "coral_pipeline/integration/kios_registry_loop"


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


def _load_lamp() -> dict:
    if not _LAMP.is_file():
        pytest.skip("lamp fixture missing")
    data = json.loads(_LAMP.read_text(encoding="utf-8"))
    return {
        "target": data["problem"]["target"],
        "initial_world_state": data["problem"]["initial_world_state"],
        "behavior_tree": data["behavior_tree"],
    }


def _minimal_tree() -> dict:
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
                        "name": "action: pick_up(left_hand,defaultgripper,lampbulb)",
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
        final_world_state={"objects": []},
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


def _fake_btrace(**kwargs):
    calls = _fake_btrace.calls  # type: ignore[attr-defined]
    calls.append(kwargs)
    out = Path(kwargs["out_dir"])
    out.mkdir(parents=True, exist_ok=True)
    step16 = {
        "primary_root_cause_v2": {"status": "UNKNOWN"},
        "primary_root_cause": {"node_name": "action: pick_up(left_hand,defaultgripper,lampbulb)"},
        "metadata": {},
    }
    (out / "step16_final_causal_diagnosis.json").write_text(json.dumps(step16), encoding="utf-8")
    return SimpleNamespace(
        mission_outcome="FAILURE",
        root_cause={"node_name": "action: pick_up(left_hand,defaultgripper,lampbulb)"},
        merit_composite=0.1,
        paths={"step16_final_causal_diagnosis": out / "step16_final_causal_diagnosis.json"},
    )


_fake_btrace.calls = []  # type: ignore[attr-defined]


def _register_active(tmp_path, fx, plan_id: str = "active-1"):
    trees = tmp_path / "trees"
    cards = tmp_path / "cards"
    _, path = save_kios_json_to_library(fx["behavior_tree"], str(trees))
    plan = build_kios_plan_metadata(
        tree=fx["behavior_tree"],
        target=fx["target"],
        initial_world_state=fx["initial_world_state"],
        plan_id=plan_id,
        artifact_path=path,
        lifecycle_state=LIFECYCLE_ACTIVE,
        source_kind=SOURCE_PLANNED,
    )
    register_plan(plan, str(cards))
    return plan


class TestExecutionAdapter:
    def test_injected_success(self):
        result = execute_kios_plan(
            tree=_minimal_tree(),
            initial_world_state={"objects": []},
            execute_fn=_success_exec,
        )
        assert result.status == "SUCCESS"
        assert result.mission_outcome == "SUCCESS"
        assert result.loop_count == 3

    def test_injected_failure_preserves_failed_node(self):
        result = execute_kios_plan(
            tree=_minimal_tree(),
            initial_world_state={"objects": []},
            execute_fn=_failure_exec,
        )
        assert result.status == "FAILURE"
        assert result.failed_node is not None

    def test_execution_error(self):
        result = execute_kios_plan(
            tree=_minimal_tree(),
            initial_world_state={"objects": []},
            execute_fn=_error_exec,
        )
        assert result.status == "EXECUTION_ERROR"


class TestSuccessPromotion:
    def test_candidate_promoted_on_success(self, tmp_path):
        fx = _load_lamp()
        cards = str(tmp_path / "cards")
        trees = str(tmp_path / "trees")
        prov = provision_and_execute_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=cards,
            trees_dir=trees,
            btrace_out_dir=str(tmp_path / "btrace"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_success_exec,
            check_vocabulary=False,
        )
        assert prov.status == "TASK_SUCCESS"
        assert prov.lifecycle_after == LIFECYCLE_ACTIVE
        doc = load_document(cards, prov.plan_id)
        assert doc.plan.lifecycle_state == LIFECYCLE_ACTIVE
        assert doc.plan.source_kind == SOURCE_GENERATED
        assert len(doc.experiences) == 1
        assert doc.experiences[0].outcome == "SUCCESS"
        assert len(load_all_cards(cards)) == 1

    def test_active_stays_active(self, tmp_path):
        fx = _load_lamp()
        _register_active(tmp_path, fx)
        cards = str(tmp_path / "cards")
        result = provision_and_execute_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=cards,
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace"),
            execute_fn=_success_exec,
            check_vocabulary=False,
        )
        assert result.status == "TASK_SUCCESS"
        assert result.lifecycle_after == LIFECYCLE_ACTIVE
        doc = load_document(cards, "active-1")
        assert doc.plan.lifecycle_state == LIFECYCLE_ACTIVE
        assert len(doc.experiences) == 1


class TestFailureBtrace:
    def test_success_skips_btrace(self, tmp_path):
        _fake_btrace.calls = []
        fx = _load_lamp()
        result = provision_and_execute_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=str(tmp_path / "cards"),
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_success_exec,
            btrace_fn=_fake_btrace,
            check_vocabulary=False,
        )
        assert result.status == "TASK_SUCCESS"
        assert _fake_btrace.calls == []

    def test_failure_invokes_btrace_once(self, tmp_path):
        _fake_btrace.calls = []
        fx = _load_lamp()
        _register_active(tmp_path, fx, "hit-1")
        result = provision_and_execute_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=str(tmp_path / "cards"),
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace"),
            execute_fn=_failure_exec,
            btrace_fn=_fake_btrace,
            check_vocabulary=False,
        )
        assert result.status in {"TASK_FAILURE_DIAGNOSED", "TASK_FAILURE_UNDIAGNOSED"}
        assert len(_fake_btrace.calls) == 1
        assert result.diagnosis is None or result.human_explanation is not None
        doc = load_document(str(tmp_path / "cards"), "hit-1")
        assert doc.plan.lifecycle_state == LIFECYCLE_ACTIVE
        assert len(doc.experiences) == 1
        assert doc.experiences[0].outcome == "FAILURE"

    def test_execution_error_skips_btrace(self, tmp_path):
        _fake_btrace.calls = []
        fx = _load_lamp()
        result = provision_and_execute_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=str(tmp_path / "cards"),
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_error_exec,
            btrace_fn=_fake_btrace,
            check_vocabulary=False,
        )
        assert result.status == "EXECUTION_ERROR"
        assert _fake_btrace.calls == []

    def test_candidate_failure_becomes_failed(self, tmp_path):
        _fake_btrace.calls = []
        fx = _load_lamp()
        cards = str(tmp_path / "cards")
        result = provision_and_execute_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=cards,
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_failure_exec,
            btrace_fn=_fake_btrace,
            check_vocabulary=False,
        )
        doc = load_document(cards, result.plan_id)
        assert doc.plan.lifecycle_state == LIFECYCLE_FAILED
        assert not doc.repair_lineage


class TestCausalIsolation:
    def test_historical_diagnostic_not_in_btrace_metadata(self, tmp_path):
        _fake_btrace.calls = []
        fx = _load_lamp()
        plan = _register_active(tmp_path, fx, "iso-1")
        now = datetime.now(timezone.utc)
        doc = load_document(str(tmp_path / "cards"), plan.plan_id)
        from bt_registry.shared.records import ExperienceRecord, observed_execution_provenance

        doc.experiences.append(
            ExperienceRecord(
                execution_id="old-e",
                plan_id=plan.plan_id,
                domain_id=plan.domain_id,
                outcome="FAILURE",
                merit_score=None,
                timestamp=now,
                provenance=observed_execution_provenance(plan.domain_id, created_at=now),
            )
        )
        doc.diagnostics.append(
            DiagnosticAnnotation(
                annotation_id="old-d",
                execution_id="old-e",
                plan_id=plan.plan_id,
                diagnostic_system="btrace",
                diagnostic_version="old",
                root_cause="action: oracle_fault()",
                causal_status="CONFIRMED",
                timestamp=now,
                provenance=diagnostic_provenance(plan.domain_id, created_at=now),
            )
        )
        from bt_registry.store.registry_store import save_document

        save_document(doc, str(tmp_path / "cards"))

        provision_and_execute_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=str(tmp_path / "cards"),
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace"),
            execute_fn=_failure_exec,
            btrace_fn=_fake_btrace,
            check_vocabulary=False,
        )
        assert len(_fake_btrace.calls) == 1
        meta = _fake_btrace.calls[0]["metadata"]
        blob = json.dumps(meta)
        assert "oracle_fault" not in blob
        assert meta.get("trigger") == "FAILURE_GATED"


class TestStatusPreservation:
    def test_unknown_preserved_in_diagnosis(self, tmp_path):
        execution = _failure_exec(None, None)
        diag = run_failure_btrace_diagnosis(
            execution=execution,
            out_dir=tmp_path / "btrace_unknown",
            scenario_name="unknown_case",
            btrace_fn=_fake_btrace,
        )
        assert diag.causal_status == "UNKNOWN" or diag.human_explanation is not None


class TestSafety:
    def test_no_repair_imports(self):
        forbidden = ("kios_repair.live_chain", "invoke_live_repair")
        for name in ("task_execution.py", "btrace_adapter.py", "writeback_adapter.py"):
            text = (_PKG / name).read_text(encoding="utf-8")
            for token in forbidden:
                assert token not in text


@requires_kios
class TestRealBtracePlumbing:
    def test_real_execution_failure_btrace(self, tmp_path):
        from btrace.integrations.kios.symbolic_runner import BlockActionFault

        fx = _load_lamp()

        def _real_exec(tree, world):
            from btrace.integrations.kios.symbolic_runner import run_kios_skeleton

            return run_kios_skeleton(
                tree,
                world,
                block_actions=[BlockActionFault("screw")],
            )

        _fake_btrace.calls = []
        result = provision_and_execute_kios_task(
            target=fx["target"],
            initial_world_state=fx["initial_world_state"],
            cards_dir=str(tmp_path / "cards"),
            trees_dir=str(tmp_path / "trees"),
            btrace_out_dir=str(tmp_path / "btrace_real"),
            generate_fn=_fake_gen(fx["behavior_tree"]),
            execute_fn=_real_exec,
            check_vocabulary=False,
        )
        assert result.mission_outcome == "FAILURE"
        assert result.status in {"TASK_FAILURE_DIAGNOSED", "TASK_FAILURE_UNDIAGNOSED"}
        assert (tmp_path / "btrace_real" / "step16_final_causal_diagnosis.json").is_file()
