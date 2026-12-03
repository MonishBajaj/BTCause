"""Comparator tests for the BTRACE-v1 freeze.

These fixtures encode frozen *observations* (including empty and incorrect
root causes). They do not assert that v1 answers are scientifically correct.
"""

from __future__ import annotations

import copy
import json

import pytest

from btrace.integrations.evaluation.regression import (
    MODE_COMPARE,
    MODE_STRICT_FREEZE,
    compare_baselines,
    format_comparison,
)
from btrace.integrations.evaluation.v1_baseline import BASELINE_JSON, ROW_FIELDS

_SCREW = "action: screw(left_hand, clampgripper, lampbulb, lampbase)"
_CHANGE = "action: change_tool(left_hand, defaultgripper, clampgripper)"
_HOLD_DEFAULT = "precondition: hold(left_hand, defaultgripper)"
_HOLD_CLAMP = "precondition: hold(left_hand, clampgripper)"
_TARGET = "target: is_screwed_to(lampbulb, lampbase)"


def _row(scenario: str, **kwargs):
    base = {
        "scenario": scenario,
        "fault_type": "block_action",
        "expected_root_cause": None,
        "btrace_root_cause": None,
        "btrace_available": False,
        "btrace_match": False,
        "tip_root_cause": None,
        "tip_match": False,
        "mission_outcome": "FAILURE",
        "hp_ac1": None,
        "hp_ac2": None,
        "responsibility": None,
        "causal_candidates": [],
        "tick_count": 4,
        "failure_node_count": 1,
        "causal_edge_count": 0,
    }
    base.update(kwargs)
    return base


def _payload(tier2_rows, fault_rows=None, phase6_rows=None):
    return {
        "baseline_id": "btrace-v1",
        "policy": "freeze_current_behavior_including_failures",
        "suites": {
            "tier2": {"targets_excluded": True, "rows": tier2_rows},
            "kios_fault_suite": {
                "targets_excluded": False,
                "rows": fault_rows or [],
            },
            "phase6": {
                "backend": "oracle_blame",
                "reproducible": True,
                "rows": phase6_rows or [],
            },
        },
    }


FROZEN_V1 = _payload(
    [
        _row(
            "block_screw",
            expected_root_cause=_SCREW,
            btrace_root_cause=_SCREW,
            btrace_available=True,
            btrace_match=True,
            tip_root_cause=_SCREW,
            tip_match=True,
            hp_ac1=True,
            hp_ac2=True,
            responsibility=1.0,
            causal_candidates=[_SCREW],
            tick_count=12,
        ),
        _row(
            "block_change_tool",
            expected_root_cause=_CHANGE,
            btrace_root_cause=None,
            btrace_available=False,
            btrace_match=False,
            tip_root_cause=_CHANGE,
            tip_match=True,
            hp_ac1=False,
            hp_ac2=False,
            responsibility=0.0,
            causal_candidates=[_CHANGE],
        ),
        _row(
            "remove_hold_bulb_t8",
            fault_type="remove_predicate",
            expected_root_cause="precondition: hold(clampgripper, lampbulb)",
            btrace_root_cause=_HOLD_DEFAULT,
            btrace_available=True,
            btrace_match=False,
            tip_root_cause=_HOLD_DEFAULT,
            tip_match=False,
            hp_ac1=True,
            hp_ac2=True,
            responsibility=1.0,
            causal_candidates=[_HOLD_DEFAULT, _CHANGE],
            tick_count=10,
            failure_node_count=3,
            causal_edge_count=4,
        ),
    ],
    fault_rows=[
        _row(
            "block_screw",
            expected_root_cause=_SCREW,
            btrace_root_cause=_TARGET,
            btrace_available=True,
            btrace_match=False,
            tip_root_cause=_SCREW,
            tip_match=True,
            hp_ac1=True,
            hp_ac2=True,
            responsibility=1.0,
            causal_candidates=[_TARGET, _SCREW],
            tick_count=12,
            failure_node_count=3,
        )
    ],
    phase6_rows=[
        _row(
            "delete_change_tool_branch",
            fault_type="tree_mutation",
            expected_root_cause="selector: change_tool(left_hand, defaultgripper, clampgripper)",
            btrace_root_cause=None,
            btrace_available=False,
            btrace_match=False,
            tip_root_cause=_HOLD_CLAMP,
            tip_match=False,
            hp_ac1=None,
            hp_ac2=None,
            responsibility=None,
            causal_candidates=[_HOLD_CLAMP, "action: pick_up(left_hand, clampgripper, lampbulb)"],
            tick_count=1,
            failure_node_count=2,
            causal_edge_count=1,
        )
    ],
)


def test_exact_match_strict_freeze():
    result = compare_baselines(FROZEN_V1, copy.deepcopy(FROZEN_V1), mode=MODE_STRICT_FREEZE)
    assert result["ok"] is True
    assert result["changed"] == []
    assert result["missing"] == []
    assert result["added"] == []


def test_frozen_null_root_cause_is_a_match():
    result = compare_baselines(FROZEN_V1, copy.deepcopy(FROZEN_V1), mode=MODE_STRICT_FREEZE)
    row = FROZEN_V1["suites"]["tier2"]["rows"][1]
    assert row["scenario"] == "block_change_tool"
    assert row["btrace_root_cause"] is None
    assert result["ok"] is True


def test_frozen_incorrect_root_cause_is_a_match():
    current = copy.deepcopy(FROZEN_V1)
    result = compare_baselines(FROZEN_V1, current, mode=MODE_STRICT_FREEZE)
    row = current["suites"]["tier2"]["rows"][2]
    assert row["btrace_root_cause"] == _HOLD_DEFAULT
    assert row["expected_root_cause"] != row["btrace_root_cause"]
    assert result["ok"] is True


def test_target_blame_root_cause_is_a_match():
    result = compare_baselines(FROZEN_V1, copy.deepcopy(FROZEN_V1), mode=MODE_STRICT_FREEZE)
    row = FROZEN_V1["suites"]["kios_fault_suite"]["rows"][0]
    assert row["btrace_root_cause"] == _TARGET
    assert result["ok"] is True


def test_changed_root_cause_is_a_strict_freeze_failure():
    current = copy.deepcopy(FROZEN_V1)
    current["suites"]["tier2"]["rows"][1]["btrace_root_cause"] = _CHANGE
    current["suites"]["tier2"]["rows"][1]["btrace_available"] = True
    current["suites"]["tier2"]["rows"][1]["btrace_match"] = True
    result = compare_baselines(FROZEN_V1, current, mode=MODE_STRICT_FREEZE)
    assert result["ok"] is False
    fields = {(c["scenario"], c["field"]) for c in result["changed"]}
    assert ("block_change_tool", "btrace_root_cause") in fields
    assert any("freeze mismatch" in f for f in result["failures"])


def test_compare_mode_reports_improvement_as_difference_not_correctness():
    current = copy.deepcopy(FROZEN_V1)
    current["suites"]["tier2"]["rows"][1]["btrace_root_cause"] = _CHANGE
    current["suites"]["tier2"]["rows"][1]["btrace_available"] = True
    current["suites"]["tier2"]["rows"][1]["btrace_match"] = True
    result = compare_baselines(FROZEN_V1, current, mode=MODE_COMPARE)
    assert result["ok"] is True
    assert result["failures"] == []
    changed = [c for c in result["changed"] if c["field"] == "btrace_root_cause"]
    assert changed[0]["baseline"] is None
    assert changed[0]["current"] == _CHANGE
    assert changed[0]["kind"] == "difference"
    assert "not a correctness oracle" in changed[0]["note"]
    text = format_comparison(result)
    assert "DIFF" in text
    assert "regression" not in text.lower() or "not labelled a regression" in changed[0]["note"]


def test_added_scenario_is_warning_only():
    current = copy.deepcopy(FROZEN_V1)
    current["suites"]["tier2"]["rows"].append(_row("brand_new_fault", btrace_root_cause=_SCREW))
    result = compare_baselines(FROZEN_V1, current, mode=MODE_STRICT_FREEZE)
    assert result["ok"] is True
    assert result["added"] == [{"suite": "tier2", "scenario": "brand_new_fault"}]
    assert any("new scenario" in w for w in result["warnings"])
    assert result["failures"] == []


def test_missing_scenario_is_failure():
    current = copy.deepcopy(FROZEN_V1)
    current["suites"]["tier2"]["rows"] = [
        r for r in current["suites"]["tier2"]["rows"] if r["scenario"] != "block_change_tool"
    ]
    result = compare_baselines(FROZEN_V1, current, mode=MODE_COMPARE)
    assert result["ok"] is False
    assert result["missing"] == [{"suite": "tier2", "scenario": "block_change_tool"}]
    assert any("missing scenario" in f for f in result["failures"])


def test_hp_field_change_is_reported():
    current = copy.deepcopy(FROZEN_V1)
    current["suites"]["tier2"]["rows"][0]["hp_ac2"] = False
    current["suites"]["tier2"]["rows"][0]["responsibility"] = 0.5
    result = compare_baselines(FROZEN_V1, current, mode=MODE_STRICT_FREEZE)
    assert result["ok"] is False
    fields = {c["field"] for c in result["changed"] if c["scenario"] == "block_screw"}
    assert "hp_ac2" in fields
    assert "responsibility" in fields
    assert "hp_ac1" not in fields


@pytest.mark.skipif(not BASELINE_JSON.is_file(), reason="v1 baseline not captured yet")
def test_on_disk_baseline_preserves_headline_metrics():
    payload = json.loads(BASELINE_JSON.read_text(encoding="utf-8"))
    assert payload["baseline_id"] == "btrace-v1"
    assert payload["policy"] == "freeze_current_behavior_including_failures"
    t2 = payload["suites"]["tier2"]["summary"]
    assert t2["n_fault_scenarios"] == 7
    assert t2["btrace_matches_expected"] == 3
    assert t2["tip_matches_expected"] == 5
    assert t2["btrace_beats_tip"] == 0
    assert t2["btrace_available"] == 5
    by_id = {r["scenario"]: r for r in payload["suites"]["tier2"]["rows"]}
    assert by_id["block_change_tool"]["btrace_root_cause"] is None
    assert by_id["block_pick_up"]["btrace_root_cause"] is None
    assert by_id["remove_hold_bulb_t8"]["btrace_root_cause"] == _HOLD_DEFAULT
    assert by_id["persistent_remove_clamp_hold"]["btrace_root_cause"] == _HOLD_DEFAULT

    fault_rows = payload["suites"]["kios_fault_suite"]["rows"]
    blamed = [
        r["scenario"]
        for r in fault_rows
        if isinstance(r.get("btrace_root_cause"), str)
        and r["btrace_root_cause"].startswith("target:")
    ]
    assert "block_screw" in blamed
    assert payload["suites"]["kios_fault_suite"]["root_cause_matches"] == "0/3"

    scores = payload["suites"]["phase6"]["scores"]
    assert scores["tip_success_rate"] == 0.4
    assert scores["btrace_success_rate"] == 0.4
    p6 = {r["scenario"]: r for r in payload["suites"]["phase6"]["rows"]}
    assert p6["delete_change_tool_branch"]["btrace_root_cause"] is None
    assert p6["wrong_gripper_param"]["btrace_root_cause"] is None

    for field in ROW_FIELDS:
        assert field in by_id["block_screw"]
