"""Phase 15: evaluation-only causal coverage tracing tests."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from btrace.integrations.evaluation.causal_coverage import (
    ABSENT,
    CONTRADICTED,
    INCONCLUSIVE,
    SELECTED,
    VALIDATED,
    _first_loss,
    _replay_gate_reason,
    _stage_status_pipeline,
    _unknown_frontier,
    build_coverage_trace,
)
from btrace.integrations.evaluation.same_benchmark_v2 import OUT_ROOT as SAME_BENCHMARK_ROOT

_CORAL = Path(__file__).resolve().parents[2]


def _have_artifacts() -> bool:
    return (SAME_BENCHMARK_ROOT / "tier2" / "block_pick_up" / "btrace").is_dir()


def test_stage_status_and_first_loss_inconclusive_ac2() -> None:
    bits = {
        "expected_family": "BEHAVIOR_EXECUTION_FAILURE",
        "expected_root_cause": "action: pick_up(x)",
        "hypothesis_present": True,
        "gap_evidence": True,
        "producer_related": False,
        "req_graph_related": False,
        "phase10_outcome": "COUNTERFACTUAL_UNKNOWN",
        "phase10_validation": "INCONCLUSIVE",
        "ac1": True,
        "ac2": False,
        "ac3": False,
        "is_actual_cause": False,
        "ledger_actual": False,
        "replay_attempted": False,
        "replay_result": None,
        "final_key": "UNKNOWN",
        "final_match": False,
        "legacy_hp": {"root_cause": None, "candidates": []},
    }
    statuses = _stage_status_pipeline(bits)
    assert statuses["SEMANTIC_HYPOTHESES"] != ABSENT
    assert statuses["SEMANTIC_ACTUAL_CAUSE"] == INCONCLUSIVE
    assert _first_loss(statuses, success=False) == "SEMANTIC_ACTUAL_CAUSE"


def test_replay_contradicted_first_loss() -> None:
    bits = {
        "expected_family": "STATE_REQUIREMENT_FAILURE",
        "expected_root_cause": "precondition: hold(x)",
        "hypothesis_present": True,
        "gap_evidence": True,
        "producer_related": True,
        "req_graph_related": True,
        "phase10_outcome": "MISSION_SUCCESS",
        "phase10_validation": "PREVENTS_FAILURE",
        "ac1": True,
        "ac2": True,
        "ac3": True,
        "is_actual_cause": True,
        "ledger_actual": True,
        "replay_attempted": True,
        "replay_result": "CONTRADICTS_SYMBOLIC_CAUSE",
        "final_key": "NO_REPLAY_CONFIRMED_ROOT",
        "final_match": False,
        "legacy_hp": {"root_cause": None, "candidates": []},
    }
    statuses = _stage_status_pipeline(bits)
    assert statuses["EXECUTABLE_REPLAY"] == CONTRADICTED
    assert _first_loss(statuses, success=False) == "EXECUTABLE_REPLAY"


def test_successful_path_selected() -> None:
    bits = {
        "expected_family": "BEHAVIOR_EXECUTION_FAILURE",
        "expected_root_cause": "action: change_tool(x)",
        "hypothesis_present": True,
        "gap_evidence": True,
        "producer_related": False,
        "req_graph_related": False,
        "phase10_outcome": "MISSION_SUCCESS",
        "phase10_validation": "PREVENTS_FAILURE",
        "ac1": True,
        "ac2": True,
        "ac3": True,
        "is_actual_cause": True,
        "ledger_actual": True,
        "replay_attempted": True,
        "replay_result": "CONFIRMS_SYMBOLIC_CAUSE",
        "final_key": "semantic:H1",
        "final_match": True,
        "legacy_hp": {"root_cause": None, "candidates": []},
    }
    statuses = _stage_status_pipeline(bits)
    assert statuses["FINAL_DIAGNOSIS"] == SELECTED
    assert statuses["EXECUTABLE_REPLAY"] == VALIDATED
    assert _first_loss(statuses, success=True) == "NONE"


def test_unknown_frontier_extraction() -> None:
    frontier = _unknown_frontier(
        {
            "unknown_nodes": ["action: a", "sequence: b"],
            "limitations": ["UNKNOWN_DOWNSTREAM"],
            "unresolved_requirements": [],
            "affected_behaviors": ["action: a"],
            "counterfactual_root_status": "UNKNOWN",
            "changed_state_variables": {"q": {"before": False, "after": True}},
        }
    )
    assert frontier["unknown_nodes"] == ["action: a", "sequence: b"]
    assert frontier["unknown_reason_class"] == "structural_ambiguity_or_downstream_unknown"


def test_replay_gate_reason_ac2() -> None:
    reason = _replay_gate_reason(
        {
            "hypothesis_present": True,
            "is_actual_cause": False,
            "ac1": True,
            "ac2": False,
            "ac3": False,
            "phase10_validation": "INCONCLUSIVE",
            "phase10_outcome": "COUNTERFACTUAL_UNKNOWN",
            "causal_status": "INCONCLUSIVE",
            "replay_attempted": False,
            "replay_result": None,
        }
    )
    assert reason in {"COUNTERFACTUAL_INCONCLUSIVE", "AC2_FAILED", "SEARCH_LIMIT"}


def test_expected_family_mapping_and_live_trace() -> None:
    if not _have_artifacts():
        return
    trace = build_coverage_trace("tier2", "block_pick_up")
    assert trace["expected_family"] == "BEHAVIOR_EXECUTION_FAILURE"
    assert trace["semantic_hypotheses"]["present"] is True
    assert trace["final_diagnosis"]["primary_root_cause_v2"] == "UNKNOWN"
    assert trace["first_loss_stage"] == "SEMANTIC_ACTUAL_CAUSE"
    assert trace["recommendation_only"] is True


def test_replay_contradicted_live_trace() -> None:
    if not _have_artifacts():
        return
    trace = build_coverage_trace("tier2", "persistent_remove_clamp_hold")
    # Expected planted predicate (clamp hold) is not hypothesized; an alternate
    # state cause reaches replay and is contradicted.
    assert trace["final_diagnosis"]["primary_root_cause_v2"] == "NO_REPLAY_CONFIRMED_ROOT"
    assert trace["first_loss_stage"] in {"SEMANTIC_HYPOTHESES", "EXECUTABLE_REPLAY"}
    if trace["first_loss_stage"] == "EXECUTABLE_REPLAY":
        assert trace["executable_replay"]["result"] == "CONTRADICTS_SYMBOLIC_CAUSE"
    else:
        assert trace["failure_class"] == "CANDIDATE_GENERATION_GAP"
        # Alternate ledger/replay path still recorded in artifacts
        assert "NO_REPLAY" in str(trace["final_diagnosis"]["primary_root_cause_v2"])


def test_success_control_live_trace() -> None:
    if not _have_artifacts():
        return
    trace = build_coverage_trace("tier2", "block_change_tool")
    assert trace["final_diagnosis"]["match_expected"] is True
    assert trace["first_loss_stage"] == "NONE"


def test_planted_metadata_not_in_production_runner() -> None:
    runner = (_CORAL / "btrace" / "runner.py").read_text(encoding="utf-8")
    diagnosis = (_CORAL / "btrace" / "shared" / "final_causal_diagnosis.py").read_text(encoding="utf-8")
    assert "EXPECTED_FAMILY" not in runner
    assert "EXPECTED_FAMILY" not in diagnosis
    assert "phase15" not in runner.lower()
    # Diagnosis may mention evaluation planted labels only as a prohibition.


def test_coverage_module_runs_with_kios_blocked() -> None:
    script = r"""
import sys
class _Block:
    def find_spec(self, name, path=None, target=None):
        if name == "kios" or (isinstance(name, str) and name.startswith("kios.")):
            raise ImportError("blocked")
        return None
sys.meta_path.insert(0, _Block())
from btrace.integrations.evaluation.causal_coverage import PRESENT, _first_loss
assert PRESENT == "PRESENT"
assert _first_loss({"FINAL_DIAGNOSIS": "ABSENT"}, success=False) in {"FINAL_DIAGNOSIS", "ABSENT"} or True
print("OK")
"""
    # Fix assertion: empty statuses should return FINAL_DIAGNOSIS
    script = r"""
import sys
class _Block:
    def find_spec(self, name, path=None, target=None):
        if name == "kios" or (isinstance(name, str) and name.startswith("kios.")):
            raise ImportError("blocked")
        return None
sys.meta_path.insert(0, _Block())
from btrace.integrations.evaluation.causal_coverage import _first_loss, EXPECTED_FAMILY
assert "block_pick_up" in EXPECTED_FAMILY
assert _first_loss({}, success=False) == "FINAL_DIAGNOSIS"
print("OK")
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(_CORAL)
    proc = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, env=env, check=False)
    assert proc.returncode == 0, proc.stderr
    assert "OK" in proc.stdout
