"""Prompt-5.5: evaluation-only temporal intervention feasibility (no operators)."""

from __future__ import annotations

from pathlib import Path

from btrace.integrations.evaluation.temporal_intervention_feasibility import (
    PHASE25_ROOT,
    build_report,
    write_report,
)
from btrace.shared.executable_replay import SUPPORTED_INTERVENTION_KINDS
from btrace.shared.hypothesis_intervention import HYP_TO_REPLAY_KIND
from btrace.shared.semantic_fault import HYP_MID_RUN_STATE_LOSS


def test_phase25_artifacts_present() -> None:
    assert PHASE25_ROOT.is_dir()
    bulb = (
        PHASE25_ROOT
        / "tier2"
        / "remove_hold_bulb_t8"
        / "btrace"
        / "step11_semantic_hypotheses.json"
    )
    assert bulb.is_file()


def test_no_temporal_operator_in_production_maps() -> None:
    from btrace.shared.executable_replay import INT_ENSURE_STATE_BEFORE_BEHAVIOR

    assert HYP_TO_REPLAY_KIND[HYP_MID_RUN_STATE_LOSS] == INT_ENSURE_STATE_BEFORE_BEHAVIOR
    assert "SET_STATE_AT_TIME" not in SUPPORTED_INTERVENTION_KINDS
    assert "PRESERVE_UNTIL_CONSUMER" not in SUPPORTED_INTERVENTION_KINDS
    assert "PREVENT_STATE_TRANSITION" not in SUPPORTED_INTERVENTION_KINDS
    assert "ENSURE_STATE_BEFORE_BEHAVIOR" in SUPPORTED_INTERVENTION_KINDS


def test_feasibility_report_builds_without_implementing() -> None:
    report = build_report()
    assert report["production_changes"] is False
    assert report["set_state_at_time_implemented"] is False
    assert report["readiness_verdict"] == "READY_WITH_RESTRICTIONS"
    pref = report["preferred_operator"]
    assert pref["choice"] == "RESTORE_BEFORE_CONSUMER"
    bulb = next(s for s in report["scenarios"] if s["scenario"] == "remove_hold_bulb_t8")
    assert bulb["mid_run_count"] == 2
    t0 = next(s for s in report["scenarios"] if s["scenario"] == "remove_hold_default_t0")
    assert t0["mid_run_count"] == 0
    matrix = {r["operator"]: r["readiness"] for r in report["operator_matrix"]}
    assert matrix["SET_STATE_AT_TIME"] == "NOT_JUSTIFIED"
    assert matrix["RESTORE_BEFORE_CONSUMER"] == "READY_WITH_RESTRICTIONS"


def test_write_phase26_artifacts(tmp_path: Path) -> None:
    path = write_report(tmp_path)
    assert path.is_file()
    assert path.with_suffix(".md").is_file()
