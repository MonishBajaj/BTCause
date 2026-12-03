"""P8.3 pre-live structural guidance audit tests — no LLM."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
CORAL = REPO / "coral_pipeline"
if str(CORAL) not in sys.path:
    sys.path.insert(0, str(CORAL))

from experiments.p7_multifamily_btrace_kios_repair_evaluation.run_p83_pre_live_audit import (
    ARM_A,
    ARM_B,
    DIRECT_SCENARIOS,
    STRATA,
    build_execution_schedule,
    run_p83_audit,
)

_OUT = CORAL / "btrace_outputs" / "baselines" / "p7_multifamily_btrace_kios_repair_evaluation"


@pytest.fixture(scope="module")
def audit_result():
    return run_p83_audit(out_dir=_OUT, dry_run=True)


def test_exactly_seven_direct_scenarios(audit_result):
    assert len(DIRECT_SCENARIOS) == 7
    assert audit_result["artifacts"]["p83_selected_scenarios.json"]["n_scenarios"] == 7


def test_three_structural_strata():
    assert len(STRATA) == 3
    assert set().union(*STRATA.values()) == set(DIRECT_SCENARIOS)


def test_schedule_42_repetitions_balanced():
    sched = build_execution_schedule(DIRECT_SCENARIOS, repetitions=3)
    assert sched["n_final_repetitions"] == 42
    assert sched["n_per_arm"] == 21
    arms = [r["arm"] for r in sched["runs"]]
    assert arms.count(ARM_A) == 21
    assert arms.count(ARM_B) == 21
    for sid in DIRECT_SCENARIOS:
        sid_runs = [r for r in sched["runs"] if r["scenario_id"] == sid]
        assert len(sid_runs) == 6
        assert sum(1 for r in sid_runs if r["arm"] == ARM_A) == 3
        assert sum(1 for r in sid_runs if r["arm"] == ARM_B) == 3


def test_causal_package_equality_seven_of_seven(audit_result):
    eq = audit_result["artifacts"]["p83_causal_package_equality.json"]
    assert eq["n_scenarios"] == 7
    assert eq["all_equal"] is True


def test_oracle_leakage_zero(audit_result):
    oracle = audit_result["artifacts"]["p83_oracle_leakage_audit.json"]
    assert oracle["oracle_leak_count"] == 0


def test_prompt_prefix_equality(audit_result):
    pe = audit_result["artifacts"]["p83_prompt_equality_audit.json"]
    assert pe["all_prefix_identical"] is True
    for row in pe["rows"]:
        assert row["arm_a_full_hash"] == row["common_prefix_hash"]


def test_exact_targets_match_p81(audit_result):
    exact = [s for s in audit_result["artifacts"]["p83_expected_structural_targets.json"]["scenarios"]
             if s["stratum"] == "EXACT_STRUCTURAL_GUIDANCE"]
    assert len(exact) == 4
    for row in exact:
        cp = row["confirmed_primary"]
        assert cp is not None
        assert (cp.get("provenance") or {}).get("replay_validated") is True


def test_p6_place_01_partial_only(audit_result):
    rows = audit_result["artifacts"]["p83_expected_structural_targets.json"]["scenarios"]
    place = next(r for r in rows if r["scenario_id"] == "p6_place_01")
    cp = place["confirmed_primary"]
    assert cp["intervention_kind"] == "REPLACE_BEHAVIOR"
    assert (cp.get("provenance") or {}).get("replay_validated") is False
    assert (cp.get("provenance") or {}).get("validation_source") == "escalation_validation"


def test_ambiguous_uncertainty_preserved(audit_result):
    assert audit_result["readiness"]["ambiguous_cases_unranked"] is True


def test_live_config_frozen(audit_result):
    cfg = audit_result["artifacts"]["p83_live_configuration.json"]
    assert cfg["model"] == "gpt-4o-mini"
    assert cfg["temperature"] == 0
    assert cfg["repetitions"] == 3
    assert cfg["max_attempts"] == 3
    assert cfg["llm_calls_executed_in_p83"] is False


def test_verdict_ready(audit_result):
    assert audit_result["verdict"] == "P8_STRUCTURAL_PRELIVE_READY"
    assert not audit_result["hard_fails"]


def test_p7_artifacts_unchanged(audit_result):
    assert audit_result["readiness"]["p7_frozen_artifacts_untouched"] is True


def test_artifacts_written_on_disk():
    manifest = json.loads((_OUT / "p83_pre_live_freeze_manifest.json").read_text(encoding="utf-8"))
    for name in manifest["artifacts"]:
        assert (_OUT / name).is_file(), f"missing {name}"
