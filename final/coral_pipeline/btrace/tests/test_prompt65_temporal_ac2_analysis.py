"""Prompt-6.5 characterization: ENSURE AC2 failures on remove_hold_bulb_t8.

Evaluation-only. Does not compose H3+H4. Does not add operators.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from btrace.integrations.evaluation.analyze_temporal_ac2_failures import (
    C1,
    C2,
    PHASE27_ROOT,
    PHASE28_OUT,
    Q1,
    Q2,
    _classify,
    _inspect_remove_predicate_ordering,
    _run_instrumented,
    build_report,
)

pytestmark = pytest.mark.filterwarnings("ignore::UserWarning")


def test_remove_predicate_clear_before_read_detected() -> None:
    info = _inspect_remove_predicate_ordering()
    assert info["clear_before_get_world"] is True
    assert info["not_production_causal_hypothesis"] is True


def test_h3_hook_fires_before_loss_one_shot() -> None:
    h3 = _run_instrumented(label="H3", ensure_consumer=C1, ensure_key=Q1)
    hook = h3["hook"]
    assert hook["hook_fired"] is True
    assert hook["fire_events"][0]["tick"] == 4
    assert hook["fire_events"][0]["q_before"] is True
    # After tick-8 wipe, mission still fails
    assert h3["mission_result"] == "FAILURE"


def test_h4_hook_fires_at_screw_then_state_wiped() -> None:
    h4 = _run_instrumented(label="H4", ensure_consumer=C2, ensure_key=Q2)
    hook = h4["hook"]
    assert hook["hook_fired"] is True
    assert hook["fire_events"][0]["tick"] == 8
    assert hook["fire_events"][0]["q_after"] is True
    # End-of-tick production remove wipes all holds
    rm_rows = [r for r in h4["timeline"] if r.get("remove")]
    assert rm_rows
    assert rm_rows[0]["remove"]["production_wipes_all_relations"] is True
    assert h4["mission_result"] == "FAILURE"


def test_no_complementarity_for_conjunctive_readiness() -> None:
    h3 = _run_instrumented(label="H3", ensure_consumer=C1, ensure_key=Q1)
    h4 = _run_instrumented(label="H4", ensure_consumer=C2, ensure_key=Q2)
    ordering = _inspect_remove_predicate_ordering()
    c = _classify(h3, h4, ordering)
    assert c["complementarity_observed"] is False
    assert c["conjunctive_readiness"] == "NOT_JUSTIFIED"
    assert c["H3"]["primary"] == "ANCHOR_SEMANTICS_GAP"
    assert c["H4"]["primary"] == "STATE_RECORRUPTION"


def test_phase27_frozen_still_present() -> None:
    assert (PHASE27_ROOT / "overall_same_benchmark_summary.json").exists()
    bulb = PHASE27_ROOT / "tier2" / "remove_hold_bulb_t8" / "btrace"
    esc = json.loads((bulb / "step15b_counterfactual_escalation.json").read_text())
    temporal = [
        r
        for r in esc["results"]
        if r.get("intervention_kind") == "ENSURE_STATE_BEFORE_BEHAVIOR"
    ]
    assert len(temporal) == 2
    assert all(r.get("ac2_evidence") == "VIOLATED_REPLAY" for r in temporal)
    final = json.loads((bulb / "step16_final_causal_diagnosis.json").read_text())
    assert final["primary_root_cause"]["cause_id"] == "UNKNOWN"


def test_build_report_writes_phase28(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Smoke: build_report runs without combined intervention.
    report = build_report()
    assert report["combined_h3_h4_replay"] is False
    assert report["production_causal_changes"] is False
    assert report["runs"]["H3"]["hook"]["hook_fired"] is True
    assert report["runs"]["H4"]["hook"]["hook_fired"] is True
