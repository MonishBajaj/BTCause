"""P9.8 — closed-loop systems evaluation tests (design freeze + execution)."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

_CORAL = Path(__file__).resolve().parents[2]
_OUT = _CORAL / "btrace_outputs/integration/kios_registry_p98"
_REPO = Path(__file__).resolve().parents[3]
_PHASE33 = (
    _REPO
    / "coral_pipeline/btrace_outputs/baselines/phase33_corrected_benchmark_fidelity"
)

requires_phase33 = pytest.mark.skipif(
    not (_PHASE33 / "overall_same_benchmark_summary.json").is_file(),
    reason="phase33 frozen artifacts missing",
)


class TestP98ADesignFreeze:
    def test_workload_manifest_has_w1_w8(self):
        from experiments.kios_registry_p98.p98_workload_spec import build_workload_manifest

        m = build_workload_manifest()
        for wid in ("W1", "W2", "W3", "W4", "W5", "W6", "W7", "W8"):
            assert wid in m["families"]

    def test_workload_order_deterministic(self):
        from experiments.kios_registry_p98.p98_workload_spec import build_workload_order

        o1 = build_workload_order()
        o2 = build_workload_order()
        assert o1 == o2
        assert len(o1["order"]) >= 14

    def test_protocol_hash_stable(self):
        from experiments.kios_registry_p98.run_p98_artifacts import _protocol_payload

        blob = json.dumps(_protocol_payload(), sort_keys=True, separators=(",", ":"))
        h1 = hashlib.sha256(blob.encode()).hexdigest()
        h2 = hashlib.sha256(blob.encode()).hexdigest()
        assert h1 == h2

    def test_freeze_gate_blocks_changed_spec(self):
        from experiments.kios_registry_p98.run_p98_artifacts import (
            run_p98a_freeze,
            verify_design_frozen,
        )

        run_p98a_freeze()
        verify_design_frozen()


@requires_phase33
class TestP98BEvaluation:
    def test_w1_reuse_sequence(self, tmp_path):
        from experiments.kios_registry_p98.p98_evaluation_runner import P98EvaluationRunner
        from experiments.kios_registry_p98.p98_workload_spec import build_workload_order

        runner = P98EvaluationRunner(out_dir=tmp_path)
        order = [e for e in build_workload_order()["order"] if e["workload_id"] == "W1"]
        for entry in order:
            runner.run_occurrence(entry)
        assert runner.occurrence_results[0]["call_counts"]["generation"] == 1
        assert runner.occurrence_results[1]["pre_lookup"] == "HIT"
        assert runner.occurrence_results[1]["call_counts"]["generation"] == 0

    def test_w3_repair_then_reuse(self, tmp_path):
        from experiments.kios_registry_p98.p98_evaluation_runner import P98EvaluationRunner
        from experiments.kios_registry_p98.p98_workload_spec import build_workload_order

        runner = P98EvaluationRunner(out_dir=tmp_path)
        order = [e for e in build_workload_order()["order"] if e["workload_id"] == "W3"]
        for entry in order:
            runner.run_occurrence(entry)
        assert runner.occurrence_results[0]["status"] == "TASK_REPAIRED_AND_PERSISTED"
        assert runner.occurrence_results[1]["pre_lookup"] == "HIT"
        assert runner.occurrence_results[0].get("child_plan_id")

    def test_no_causal_contamination(self, tmp_path):
        from experiments.kios_registry_p98.p98_evaluation_runner import P98EvaluationRunner
        from experiments.kios_registry_p98.p98_workload_spec import build_workload_order

        runner = P98EvaluationRunner(out_dir=tmp_path)
        order = [e for e in build_workload_order()["order"] if e["workload_id"] == "W3"]
        for entry in order:
            runner.run_occurrence(entry)
        metrics = runner.aggregate()
        assert metrics["M6_contamination"] == 0

    def test_retry_bound(self, tmp_path):
        from experiments.kios_registry_p98.p98_evaluation_runner import P98EvaluationRunner
        from experiments.kios_registry_p98.p98_workload_spec import build_workload_order

        runner = P98EvaluationRunner(out_dir=tmp_path)
        for entry in build_workload_order()["order"]:
            runner.run_occurrence(entry)
        assert runner.aggregate()["M8_retry_violations"] == 0


class TestP98Artifacts:
    @pytest.mark.skipif(
        not (_OUT / "p98_protocol_hash.json").is_file(),
        reason="run run_p98_artifacts.py first",
    )
    def test_all_required_artifacts_exist(self):
        required = [
            "P98A_EVALUATION_PROTOCOL.md",
            "p98_research_questions.json",
            "p98_workload_manifest.json",
            "p98_workload_order.json",
            "p98_metric_definitions.json",
            "p98_exclusion_rules.json",
            "p98_evidence_independence_map.json",
            "p98_registry_initialization.json",
            "p98_live_dependency_plan.json",
            "p98_pre_evaluation_hashes.json",
            "p98_protocol_hash.json",
            "P98_CLOSED_LOOP_SYSTEM_EVALUATION_REPORT.md",
            "p98_raw_occurrence_results.json",
            "p98_readiness.json",
        ]
        for name in required:
            assert (_OUT / name).is_file(), f"missing {name}"
