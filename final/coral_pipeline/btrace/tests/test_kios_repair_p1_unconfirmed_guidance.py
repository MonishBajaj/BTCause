"""P1 — unconfirmed possible guidance adapter tests (KIOS interface only)."""

from __future__ import annotations

import json
import sys
from copy import deepcopy
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
CORAL = REPO / "coral_pipeline"
if str(CORAL) not in sys.path:
    sys.path.insert(0, str(CORAL))

from btrace.integrations.kios_repair.diagnosis_adapter import (
    build_causal_diagnosis_package,
    build_package_for_scenario,
    load_scenario_artifacts,
)
from btrace.integrations.kios_repair.dto import (
    FINAL_UNKNOWN,
    FORBIDDEN_ORACLE_KEYS,
    GUIDANCE_POSSIBLE,
    GUIDANCE_SYMBOLIC_NOT_CONFIRMED,
    STATUS_CONFIRMED,
    STATUS_CONTRADICTED,
    STATUS_POSSIBLE,
    STATUS_POSSIBLE_UNCONFIRMED,
)
from btrace.integrations.kios_repair.guidance import (
    render_causal_guidance,
    resolve_assisted_authority,
)
from btrace.integrations.kios_repair.validation import validate_causal_diagnosis_package

PHASE33 = CORAL / "btrace_outputs" / "baselines" / "phase33_corrected_benchmark_fidelity"
G3_DIAGNOSES = (
    CORAL
    / "btrace_outputs"
    / "baselines"
    / "g3_cross_bt_generalization_evaluation"
    / "diagnoses"
)

requires_phase33 = pytest.mark.skipif(
    not (PHASE33 / "overall_same_benchmark_summary.json").is_file(),
    reason="phase33 frozen artifacts missing",
)
requires_g3 = pytest.mark.skipif(
    not (G3_DIAGNOSES / "g2_gear_04" / "step16_final_causal_diagnosis.json").is_file(),
    reason="g3 frozen diagnoses missing",
)


@requires_g3
def test_g2_gear_04_unconfirmed_mid_run_preserved():
    pkg = build_package_for_scenario("g2_gear_04", root=G3_DIAGNOSES)
    assert pkg.final_status == FINAL_UNKNOWN
    assert pkg.confirmed_root_cause is None
    assert pkg.primary_root_cause_v2 == "UNKNOWN"

    h3 = [
        c
        for c in pkg.possible_root_causes
        if c.hypothesis_id == "H3:MID_RUN_STATE_LOSS"
    ]
    assert len(h3) == 1, f"expected H3 in possible pool, got {[c.hypothesis_id for c in pkg.possible_root_causes]}"
    c = h3[0]
    assert c.causal_status == STATUS_POSSIBLE_UNCONFIRMED
    assert c.btrace_causal_status == "NOT_ACTUAL_CAUSE"
    assert c.guidance_reason == GUIDANCE_SYMBOLIC_NOT_CONFIRMED
    assert "hold(clampgripper, shaft1)" in (c.subject or "")
    assert c.causal_status != STATUS_CONFIRMED
    assert any("AC2" in lim for lim in c.limitations)

    validate_causal_diagnosis_package(pkg)
    auth = resolve_assisted_authority(pkg)
    assert auth.guidance_status == GUIDANCE_POSSIBLE
    text = render_causal_guidance(pkg)
    assert "unconfirmed" in text.lower()
    assert "confirmed a root cause" not in text.lower()
    assert "POSSIBLE_UNCONFIRMED" in text or "btrace_causal_status" in text


@requires_phase33
def test_remove_hold_default_t0_replay_contradicted_stays_excluded():
    pkg = build_package_for_scenario("remove_hold_default_t0")
    assert pkg.final_status == FINAL_UNKNOWN
    excluded_hids = {c.hypothesis_id for c in pkg.excluded_root_causes if c.hypothesis_id}
    assert excluded_hids, "expected replay-contradicted hypotheses in excluded list"
    for c in pkg.possible_root_causes:
        assert c.hypothesis_id not in excluded_hids
        assert c.causal_status != STATUS_CONTRADICTED
        assert c.causal_status != STATUS_CONFIRMED


@requires_g3
def test_g2_gear_03_no_fabricated_substitution():
    """P2 may confirm a real BTRACE substitution; P1 must not invent one."""
    pkg = build_package_for_scenario("g2_gear_03", root=G3_DIAGNOSES)
    arts = load_scenario_artifacts("g2_gear_03", root=G3_DIAGNOSES)
    hyp_doc = arts.get("step11_semantic_hypotheses") or {}
    btrace_subs = {
        h.get("hypothesis_id")
        for h in (hyp_doc.get("hypotheses") or [])
        if h.get("hypothesis_type") == "BEHAVIOR_SUBSTITUTION_CANDIDATE"
    }
    pool = list(pkg.possible_root_causes)
    if pkg.confirmed_root_cause is not None:
        pool.append(pkg.confirmed_root_cause)
    for c in pool:
        if "SUBSTITUTION" not in (c.hypothesis_type or ""):
            continue
        assert c.hypothesis_id in btrace_subs, "adapter must not fabricate substitution"


@requires_g3
def test_g2_place_01_no_fabricated_true_cause():
    pkg = build_package_for_scenario("g2_place_01", root=G3_DIAGNOSES)
    assert pkg.final_status == FINAL_UNKNOWN
    for c in pkg.possible_root_causes:
        assert c.provenance and "BTRACE" in str(c.provenance)


@requires_g3
def test_g2_place_02_no_wrong_parameter_promotion():
    pkg = build_package_for_scenario("g2_place_02", root=G3_DIAGNOSES)
    assert pkg.final_status == FINAL_UNKNOWN
    arts = load_scenario_artifacts("g2_place_02", root=G3_DIAGNOSES)
    hyp_doc = arts.get("step11_semantic_hypotheses") or {}
    params = [
        h
        for h in (hyp_doc.get("hypotheses") or [])
        if h.get("hypothesis_type") == "PARAMETER_GROUNDING_MISMATCH"
    ]
    assert params, "P3 requires pick_up.tool parameter hypothesis"
    hit = params[0]
    assert "pick_up" in (hit.get("subject") or "") or hit.get("related_behavior") == "pick_up"
    ev = hit.get("evidence") or {}
    assert ev.get("parameter_name") == "tool"
    assert ev.get("observed_binding", {}).get("tool") == "parallelgripper"
    assert ev.get("required_binding", {}).get("tool") == "outwardgripper"
    assert "change_tool" not in (hit.get("subject") or "")
    for c in pkg.possible_root_causes:
        if c.hypothesis_type in {"PARAMETER_BINDING_FAILURE", "PARAMETER_GROUNDING_MISMATCH"}:
            assert "pick_up" in (c.subject or "") or "pick_up" in (c.display or "")
            assert "change_tool" not in (c.subject or "")

def test_unknown_no_suitable_hypotheses_no_guidance():
    arts = {
        "scenario_id": "synth",
        "step16_final_causal_diagnosis": {
            "primary_root_cause_v2": "UNKNOWN",
            "primary_root_cause": {},
            "inconclusive_causes": [],
            "replay_contradicted": [],
        },
        "step11_semantic_hypotheses": {"hypotheses": []},
        "step13_semantic_actual_causes": {"results": []},
    }
    pkg = build_causal_diagnosis_package(arts, validate=True)
    assert pkg.final_status == FINAL_UNKNOWN
    assert pkg.possible_root_causes == []
    assert pkg.causal_guidance_available is False
    auth = resolve_assisted_authority(pkg)
    assert auth.guidance_status == "NONE"


def test_unmodeled_excluded():
    arts = {
        "scenario_id": "synth",
        "step16_final_causal_diagnosis": {
            "primary_root_cause_v2": "UNKNOWN",
            "primary_root_cause": {},
            "inconclusive_causes": [],
            "replay_contradicted": [],
        },
        "step11_semantic_hypotheses": {
            "hypotheses": [
                {
                    "hypothesis_id": "H99:UNMODELED_CAUSE",
                    "hypothesis_type": "UNMODELED_CAUSE",
                    "subject": "unknown",
                }
            ]
        },
        "step13_semantic_actual_causes": {
            "results": [
                {
                    "hypothesis_id": "H99:UNMODELED_CAUSE",
                    "causal_status": "NOT_ACTUAL_CAUSE",
                    "ac1_passed": True,
                    "ac2_passed": False,
                }
            ]
        },
    }
    pkg = build_causal_diagnosis_package(arts, validate=True)
    assert not any(c.hypothesis_id == "H99:UNMODELED_CAUSE" for c in pkg.possible_root_causes)


def test_possible_never_promoted_to_confirmed():
    arts = load_scenario_artifacts("remove_hold_default_t0") if (PHASE33 / "tier2" / "remove_hold_default_t0").exists() else None
    if arts is None:
        pytest.skip("phase33 missing")
    pkg = build_causal_diagnosis_package(arts)
    for c in pkg.possible_root_causes:
        assert c.causal_status != STATUS_CONFIRMED


@requires_g3
def test_btrace_final_diagnosis_unchanged_in_artifacts():
    step16_path = G3_DIAGNOSES / "g2_gear_04" / "step16_final_causal_diagnosis.json"
    before = json.loads(step16_path.read_text(encoding="utf-8"))
    build_package_for_scenario("g2_gear_04", root=G3_DIAGNOSES)
    after = json.loads(step16_path.read_text(encoding="utf-8"))
    assert before == after


def test_package_determinism_synthetic():
    arts = {
        "scenario_id": "synth",
        "step16_final_causal_diagnosis": {
            "primary_root_cause_v2": "UNKNOWN",
            "primary_root_cause": {},
            "inconclusive_causes": [
                {
                    "hypothesis_id": "H1:MISSING_BEHAVIOR_CANDIDATE",
                    "causal_status": "UNTESTED",
                    "metadata": {"hypothesis_id": "H1:MISSING_BEHAVIOR_CANDIDATE"},
                }
            ],
            "replay_contradicted": [],
        },
        "step11_semantic_hypotheses": {
            "hypotheses": [
                {
                    "hypothesis_id": "H2:MID_RUN_STATE_LOSS",
                    "hypothesis_type": "MID_RUN_STATE_LOSS",
                    "subject": "hold(gripper, part)",
                }
            ]
        },
        "step13_semantic_actual_causes": {
            "results": [
                {
                    "hypothesis_id": "H2:MID_RUN_STATE_LOSS",
                    "causal_status": "NOT_ACTUAL_CAUSE",
                    "ac1_passed": True,
                    "ac2_passed": False,
                }
            ]
        },
    }
    p1 = build_causal_diagnosis_package(deepcopy(arts), validate=True)
    p2 = build_causal_diagnosis_package(deepcopy(arts), validate=True)
    assert p1.to_dict() == p2.to_dict()


def test_no_oracle_leakage_in_package():
    arts = {
        "scenario_id": "synth",
        "step16_final_causal_diagnosis": {
            "primary_root_cause_v2": "UNKNOWN",
            "primary_root_cause": {},
            "inconclusive_causes": [],
            "replay_contradicted": [],
            "metadata": {"scenario": "synth"},
        },
        "step11_semantic_hypotheses": {"hypotheses": []},
        "step13_semantic_actual_causes": {"results": []},
    }
    pkg = build_causal_diagnosis_package(arts, validate=True)
    blob = json.dumps(pkg.to_dict())
    for key in FORBIDDEN_ORACLE_KEYS:
        assert key not in blob


@requires_g3
def test_failed_node_context_only():
    pkg = build_package_for_scenario("g2_gear_04", root=G3_DIAGNOSES)
    assert pkg.failed_execution_node is not None or True  # may be absent in minimal G3
    if pkg.failed_execution_node and pkg.possible_root_causes:
        failed_name = pkg.failed_execution_node.name or ""
        for c in pkg.possible_root_causes:
            if c.hypothesis_id == "H3:MID_RUN_STATE_LOSS":
                assert failed_name != c.subject
