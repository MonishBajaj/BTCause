"""P8.5B BTRACE structural availability audit tests — no LLM."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
CORAL = REPO / "coral_pipeline"
if str(CORAL) not in sys.path:
    sys.path.insert(0, str(CORAL))

from experiments.p7_multifamily_btrace_kios_repair_evaluation.run_p85b_btrace_structural_availability_audit import (
    DIAGNOSIS_CATEGORIES,
    EXPECTED_SCENARIO_IDS,
    GUIDANCE_STRATA,
    ORIGIN_LABELS,
    run_p85b_audit,
    verify_implementation_hashes,
)

_OUT = CORAL / "btrace_outputs" / "baselines" / "p85_independent_structural_validation"


@pytest.fixture(scope="module")
def audit_result():
    return run_p85b_audit(dry_run=True)


def test_exactly_ten_frozen_scenarios(audit_result):
    diag = audit_result["artifacts"]["p85_btrace_diagnosis_results.json"]
    assert diag["n_scenarios"] == 10
    assert diag["scenario_ids"] == EXPECTED_SCENARIO_IDS


def test_scenario_ids_match_p85a():
    p85a = json.loads((_OUT / "p85_independent_scenarios.json").read_text(encoding="utf-8"))
    assert p85a["scenario_ids"] == EXPECTED_SCENARIO_IDS


def test_no_scenario_replacement(audit_result):
    assert audit_result["readiness"]["no_scenario_replacement"] is True


def test_implementation_hashes_unchanged():
    audit, hard_fails = verify_implementation_hashes()
    assert audit["all_unchanged"] is True
    assert not hard_fails


def test_no_llm_calls(audit_result):
    diag = audit_result["artifacts"]["p85_btrace_diagnosis_results.json"]
    assert diag["llm_calls"] == 0
    assert audit_result["readiness"]["llm_calls_zero"] is True


def test_oracle_leakage_zero(audit_result):
    oracle = audit_result["artifacts"]["p85_btrace_oracle_audit.json"]
    assert oracle["leakage_count"] == 0
    assert audit_result["readiness"]["oracle_leakage_zero"] is True


def test_every_scenario_has_one_guidance_stratum(audit_result):
    strata = audit_result["artifacts"]["p85_guidance_strata.json"]
    assigned = []
    for ids in strata["strata"].values():
        assigned.extend(ids)
    assert len(assigned) == 10
    assert len(set(assigned)) == 10
    for sid in EXPECTED_SCENARIO_IDS:
        assert sid in assigned


def test_every_scenario_has_one_diagnosis_category(audit_result):
    rows = audit_result["artifacts"]["p85_btrace_diagnosis_results.json"]["scenarios"]
    assert len(rows) == 10
    for row in rows:
        assert row["diagnosis_evaluation_category"] in DIAGNOSIS_CATEGORIES


def test_guidance_strata_are_mutually_exclusive(audit_result):
    counts = audit_result["artifacts"]["p85_guidance_strata.json"]["n_per_stratum"]
    assert sum(counts.values()) == 10
    assert set(counts) <= set(GUIDANCE_STRATA)


def test_origin_labels_present(audit_result):
    rows = audit_result["artifacts"]["p85_btrace_diagnosis_results.json"]["scenarios"]
    for row in rows:
        assert row["evidence_origin"] == ORIGIN_LABELS[row["scenario_id"]]


def test_new_p85_scenarios_executed(audit_result):
    runs = audit_result["artifacts"]["p85_btrace_diagnosis_results.json"]["btrace_execution"]
    by_id = {r["scenario_id"]: r for r in runs}
    assert by_id["p85_gear_01_blocking"]["btrace_newly_executed"] is True
    assert by_id["p85_place_01_blocking"]["btrace_newly_executed"] is True
    assert by_id["g2_chair_01"]["btrace_newly_executed"] is False


def test_ambiguous_cases_no_ranking_in_prompt(audit_result):
    oracle = audit_result["artifacts"]["p85_btrace_oracle_audit.json"]["rows"]
    strata = audit_result["artifacts"]["p85_guidance_strata.json"]["strata"]
    ambig_ids = set(strata.get("AMBIGUOUS_STRUCTURAL_GUIDANCE") or [])
    for row in oracle:
        if row["scenario_id"] in ambig_ids:
            assert row["ranking_in_prompt"] is False


def test_verdict_not_integrity_failure(audit_result):
    assert audit_result["verdict"] != "P8_INDEPENDENT_BTRACE_INTEGRITY_FAILURE"


def test_all_ten_scheduled_for_p85c(audit_result):
    rep = audit_result["artifacts"]["p85_repairability_classification.json"]
    assert rep["all_10_scheduled_for_p85c"] is True
    assert len(rep["rows"]) == 10
