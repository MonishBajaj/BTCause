"""Prompt-10 evaluation harness characterization (no production causal changes)."""

from __future__ import annotations

from btrace.integrations.evaluation.comprehensive_final_evaluation import (
    PHASE33,
    build_report,
    metrics_from_harvest,
    posthoc_ablation,
)


def test_phase33_exists() -> None:
    assert (PHASE33 / "overall_same_benchmark_summary.json").is_file()


def test_final_metrics_precision_and_coverage() -> None:
    report = build_report()
    m = report["metrics"]
    assert m["total"] == 12
    assert m["correct"] == 8
    assert m["wrong_available"] == 0
    assert m["unresolved"] == 4
    assert m["resolved_precision"] == 1.0
    assert abs(m["correct_diagnosis_coverage"] - 8 / 12) < 1e-9
    assert report["unknown_quality"]["healthy_UNKNOWN"] == 4
    assert report["unknown_quality"]["architectural_UNKNOWN"] == 0


def test_ablation_replace_and_remove_reduce_correct() -> None:
    report = build_report()
    rows = report["scenarios"]
    a0 = posthoc_ablation(rows, mode="A0_full")["metrics"]
    a3 = posthoc_ablation(rows, mode="A3_no_replace_execution")["metrics"]
    a6 = posthoc_ablation(rows, mode="A6_no_remove_node_execution")["metrics"]
    assert a0["correct"] == 8
    assert a3["correct"] == 7  # loses wrong_action_place_for_screw
    assert a6["correct"] == 7  # loses insert_blocking_precondition
    assert a3["wrong_available"] == 0
    assert a6["wrong_available"] == 0


def test_ablation_temporal_no_score_change() -> None:
    report = build_report()
    a4 = posthoc_ablation(report["scenarios"], mode="A4_no_temporal")["metrics"]
    assert a4["correct"] == 8


def test_no_scenario_names_in_shared_causal_core() -> None:
    report = build_report()
    assert report["benchmark_independence"]["scenario_name_hits_in_shared"] == []
    assert report["benchmark_independence"]["verdict"] == "PASS_NO_SCENARIO_BRANCHING"


def test_freeze_decision() -> None:
    report = build_report()
    assert report["freeze_decision"] == "FREEZE_ARCHITECTURE_FOR_THESIS"
    assert report["production_causal_changes"] is False
