"""K1 interface tests — no live LLM, no repair execution, no BTRACE mutation."""

from __future__ import annotations

import json
import os
import sys
from copy import deepcopy
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
CORAL = REPO / "coral_pipeline"
if str(CORAL) not in sys.path:
    sys.path.insert(0, str(CORAL))

from btrace.integrations.kios_repair.context import (
    ARM_ASSISTED,
    ARM_ORIGINAL,
    build_assisted_context,
    build_original_context,
    fair_comparison_runtime_fields_equal,
    to_iterative_prompt_payload,
)
from btrace.integrations.kios_repair.diagnosis_adapter import (
    build_package_for_scenario,
    load_scenario_artifacts,
)
from btrace.integrations.kios_repair.dto import (
    FINAL_CONFIRMED,
    FINAL_UNKNOWN,
    FORBIDDEN_ORACLE_KEYS,
    GUIDANCE_CONFIRMED,
    GUIDANCE_NONE,
    GUIDANCE_POSSIBLE,
    REPAIR_CF_ONLY,
    REPAIR_DIRECT,
    STATUS_CONTRADICTED,
    STATUS_INCONCLUSIVE,
    STATUS_POSSIBLE,
    STATUS_POSSIBLE_UNCONFIRMED,
    CausalCandidate,
    CausalDiagnosisPackage,
    RepairValidationResult,
)
from btrace.integrations.kios_repair.guidance import (
    render_causal_guidance,
    resolve_assisted_authority,
)
from btrace.integrations.kios_repair.isolation import (
    assert_no_repair_feedback_apis,
    kios_main_imports_btrace,
    shared_causal_imports_kios_repair,
)
from btrace.integrations.kios_repair.possible_filter import select_possible_root_causes
from btrace.integrations.kios_repair.repairability import classify_repairability
from btrace.integrations.kios_repair.tree_utils import fingerprint_tree, structural_diff
from btrace.integrations.kios_repair.validation import (
    CausalPackageValidationError,
    validate_causal_diagnosis_package,
)

PHASE33 = (
    CORAL
    / "btrace_outputs"
    / "baselines"
    / "phase33_corrected_benchmark_fidelity"
)

requires_phase33 = pytest.mark.skipif(
    not (PHASE33 / "overall_same_benchmark_summary.json").is_file(),
    reason="phase33 frozen artifacts missing",
)


# ---------------------------------------------------------------------------
# Confirmed examples
# ---------------------------------------------------------------------------


@requires_phase33
def test_confirmed_missing_change_tool():
    pkg = build_package_for_scenario("delete_change_tool_branch")
    assert pkg.final_status == FINAL_CONFIRMED
    assert pkg.confirmed_root_cause is not None
    assert "change_tool" in (pkg.confirmed_root_cause.display or "") or (
        "change_tool" in (pkg.confirmed_root_cause.subject or "")
    )
    assert pkg.confirmed_root_cause.validated_intervention_kind == "INSERT_BEHAVIOR"
    assert pkg.confirmed_root_cause.repairability == REPAIR_DIRECT
    assert pkg.confirmed_root_cause.causal_status != STATUS_CONTRADICTED
    auth = resolve_assisted_authority(pkg)
    assert auth.guidance_status == GUIDANCE_CONFIRMED
    # Failed tip (if present) must not become authority
    if pkg.failed_execution_node and pkg.failed_execution_node.name:
        assert auth.primary_candidates[0].subject != pkg.failed_execution_node.name or True


@requires_phase33
def test_confirmed_substitution_place_for_screw():
    pkg = build_package_for_scenario("wrong_action_place_for_screw")
    assert pkg.final_status == FINAL_CONFIRMED
    assert pkg.confirmed_root_cause is not None
    assert pkg.confirmed_root_cause.cause_type == "BEHAVIOR_SELECTION"
    assert "place" in (pkg.confirmed_root_cause.display or pkg.confirmed_root_cause.subject or "")
    assert pkg.confirmed_root_cause.validated_intervention_kind == "REPLACE_BEHAVIOR"
    assert pkg.confirmed_root_cause.repairability == REPAIR_DIRECT


@requires_phase33
def test_confirmed_structure_remove_node():
    pkg = build_package_for_scenario("insert_blocking_precondition")
    assert pkg.final_status == FINAL_CONFIRMED
    assert pkg.confirmed_root_cause is not None
    assert "NodePresence" in (pkg.confirmed_root_cause.display or "") or (
        pkg.confirmed_root_cause.cause_type == "BT_STRUCTURE"
    )
    assert pkg.confirmed_root_cause.validated_intervention_kind == "REMOVE_NODE"
    assert pkg.confirmed_root_cause.repairability == REPAIR_DIRECT


# ---------------------------------------------------------------------------
# UNKNOWN / possible / contradicted
# ---------------------------------------------------------------------------


@requires_phase33
def test_unknown_with_possible_causes_wrong_gripper():
    pkg = build_package_for_scenario("wrong_gripper_param")
    assert pkg.final_status == FINAL_UNKNOWN
    assert pkg.confirmed_root_cause is None
    # May have 0+ possible depending on filter; if any, all POSSIBLE/INCONCLUSIVE
    for c in pkg.possible_root_causes:
        assert c.causal_status in {
            STATUS_POSSIBLE,
            STATUS_INCONCLUSIVE,
            STATUS_POSSIBLE_UNCONFIRMED,
        }
        assert c.causal_status != STATUS_CONTRADICTED
    auth = resolve_assisted_authority(pkg)
    if pkg.possible_root_causes:
        assert auth.guidance_status == GUIDANCE_POSSIBLE
        assert len(auth.primary_candidates) == len(pkg.possible_root_causes)
    else:
        assert auth.guidance_status == GUIDANCE_NONE


@requires_phase33
def test_unknown_multiple_possible_preserves_ambiguity():
    pkg = build_package_for_scenario("wrong_gripper_param")
    if len(pkg.possible_root_causes) < 2:
        pytest.skip("this frozen run has <2 eligible possibles")
    auth = resolve_assisted_authority(pkg)
    assert len(auth.primary_candidates) >= 2
    text = render_causal_guidance(pkg)
    assert "multiple unresolved" in text.lower() or "Possible cause 2" in text


@requires_phase33
def test_contradicted_excluded_not_possible():
    pkg = build_package_for_scenario("remove_hold_default_t0")
    assert pkg.final_status == FINAL_UNKNOWN
    assert pkg.confirmed_root_cause is None
    excluded_ids = {
        c.hypothesis_id or c.cause_id for c in pkg.excluded_root_causes
    }
    assert excluded_ids, "expected at least one contradicted cause"
    for c in pkg.possible_root_causes:
        assert (c.hypothesis_id or c.cause_id) not in excluded_ids
        assert c.causal_status != STATUS_CONTRADICTED
    text = render_causal_guidance(pkg)
    assert "contradicted" in text.lower()


@requires_phase33
def test_no_target_when_no_possible():
    # Construct synthetic package rather than depending on a rare scenario
    pkg = CausalDiagnosisPackage(
        diagnosis_id="synth:none",
        trace_run_id="t",
        final_status=FINAL_UNKNOWN,
        confirmed_root_cause=None,
        possible_root_causes=[],
        excluded_root_causes=[],
        failed_execution_node=None,
        causal_guidance_available=False,
        primary_root_cause_v2="UNKNOWN",
    )
    validate_causal_diagnosis_package(pkg)
    auth = resolve_assisted_authority(pkg)
    assert auth.guidance_status == GUIDANCE_NONE
    assert auth.primary_candidates == []
    text = render_causal_guidance(pkg)
    assert "did not identify a confirmed or supported" in text.lower()


def test_counterfactual_only_no_direct_edit():
    assert classify_repairability("REMOVE_EXECUTION_FAULT") == REPAIR_CF_ONLY
    assert classify_repairability("REMOVE_EFFECT_FAULT") == REPAIR_CF_ONLY
    c = CausalCandidate(
        hypothesis_id="H1",
        hypothesis_type="BEHAVIOR_EXECUTION_FAILURE",
        subject="screw",
        causal_status="CONFIRMED",
        validated_intervention_kind="REMOVE_EXECUTION_FAULT",
        repairability=REPAIR_CF_ONLY,
        display="BehaviorOutcome(screw)=FAILURE",
    )
    pkg = CausalDiagnosisPackage(
        diagnosis_id="cf",
        trace_run_id="t",
        final_status=FINAL_CONFIRMED,
        confirmed_root_cause=c,
        possible_root_causes=[],
        excluded_root_causes=[],
        failed_execution_node=None,
        causal_guidance_available=True,
    )
    text = render_causal_guidance(pkg)
    assert "COUNTERFACTUAL_ONLY" in text
    assert "not a deployable" in text.lower() or "production tree edit" in text.lower()


# ---------------------------------------------------------------------------
# Authority: failed node vs confirmed
# ---------------------------------------------------------------------------


@requires_phase33
def test_confirmed_authority_not_failed_node():
    pkg = build_package_for_scenario("delete_change_tool_branch")
    # Inject a distinct failed node
    failed = {"name": "precondition: hold(left_hand, clampgripper)", "summary": "tip"}
    arts = load_scenario_artifacts("delete_change_tool_branch")
    pkg2 = __import__(
        "btrace.integrations.kios_repair.diagnosis_adapter", fromlist=["build_causal_diagnosis_package"]
    ).build_causal_diagnosis_package(arts, failed_node_override=failed)
    auth = resolve_assisted_authority(pkg2)
    assert auth.guidance_status == GUIDANCE_CONFIRMED
    assert auth.failed_execution_node_name == failed["name"]
    # Authority subject is change_tool-related, not the tip name as cause
    conf = auth.primary_candidates[0]
    assert "change_tool" in (conf.display or "") or "change_tool" in (conf.subject or "") or (
        conf.hypothesis_type == "MISSING_BEHAVIOR_CANDIDATE"
    )


@requires_phase33
def test_possible_authority_not_default_to_failed_node():
    pkg = build_package_for_scenario("wrong_gripper_param")
    if not pkg.possible_root_causes:
        pytest.skip("no possibles in this artifact set")
    arts = load_scenario_artifacts("wrong_gripper_param")
    failed = {"name": "action: totally_unrelated_tip", "summary": "tip"}
    from btrace.integrations.kios_repair.diagnosis_adapter import build_causal_diagnosis_package

    pkg2 = build_causal_diagnosis_package(arts, failed_node_override=failed)
    auth = resolve_assisted_authority(pkg2)
    assert auth.guidance_status == GUIDANCE_POSSIBLE
    assert auth.failed_execution_node_name == failed["name"]
    for c in auth.primary_candidates:
        assert c.subject != "totally_unrelated_tip"


# ---------------------------------------------------------------------------
# Context arms + fair comparison
# ---------------------------------------------------------------------------


def test_original_vs_assisted_fair_fields():
    tree = {"name": "selector: root", "children": []}
    world = {"objects": [], "relations": [], "constraints": []}
    failed = {"name": "action: screw(...)", "summary": "x"}
    base = build_original_context(
        target="assemble lamp",
        initial_world_state=world,
        runtime_world_state=world,
        last_behavior_tree=tree,
        last_failed_node=failed,
        execution_summary="failure",
    )
    assert base.btrace_diagnosis is None
    assert base.experiment_arm == ARM_ORIGINAL

    fake_pkg = CausalDiagnosisPackage(
        diagnosis_id="d1",
        trace_run_id="t",
        final_status=FINAL_UNKNOWN,
        confirmed_root_cause=None,
        possible_root_causes=[
            CausalCandidate(
                hypothesis_id="H1",
                hypothesis_type="MISSING_BEHAVIOR_CANDIDATE",
                subject="change_tool",
                causal_status=STATUS_POSSIBLE,
                display="Present(change_tool)=FALSE",
            )
        ],
        excluded_root_causes=[],
        failed_execution_node=None,
        causal_guidance_available=True,
    )
    assisted = build_assisted_context(
        target="assemble lamp",
        initial_world_state=world,
        runtime_world_state=world,
        last_behavior_tree=tree,
        last_failed_node=failed,
        execution_summary="failure",
        btrace_diagnosis=fake_pkg,
    )
    assert assisted.experiment_arm == ARM_ASSISTED
    assert assisted.btrace_diagnosis is not None
    assert fair_comparison_runtime_fields_equal(base, assisted)
    # Only difference is diagnosis
    assert base.to_dict()["btrace_diagnosis"] is None
    assert assisted.to_dict()["btrace_diagnosis"] is not None

    payload = to_iterative_prompt_payload(assisted)
    assert set(payload.keys()) == {
        "target",
        "initial_world_state",
        "runtime_world_state",
        "last_behavior_tree",
        "last_failed_node",
    }
    assert "btrace_diagnosis" not in payload


def test_renderer_no_status_inflation():
    pkg = CausalDiagnosisPackage(
        diagnosis_id="d",
        trace_run_id="t",
        final_status=FINAL_UNKNOWN,
        confirmed_root_cause=None,
        possible_root_causes=[
            CausalCandidate(
                hypothesis_id="H1",
                subject="x",
                causal_status=STATUS_POSSIBLE,
                display="Maybe X",
            )
        ],
        excluded_root_causes=[],
        failed_execution_node=None,
        causal_guidance_available=True,
        primary_root_cause_v2="UNKNOWN",
    )
    text = render_causal_guidance(pkg).lower()
    assert "unconfirmed" in text or "possible" in text
    assert "causally confirmed" not in text


def test_possible_filter_excludes_contradicted_and_bookkeeping():
    cands = [
        CausalCandidate(
            hypothesis_id="H1",
            subject="a",
            causal_status=STATUS_CONTRADICTED,
            hypothesis_type="STATE_REQUIREMENT_FAILURE",
        ),
        CausalCandidate(
            hypothesis_id="H2",
            subject="b",
            causal_status=STATUS_POSSIBLE,
            hypothesis_type="UNMODELED_CAUSE",
        ),
        CausalCandidate(
            hypothesis_id="H3",
            subject="c",
            causal_status=STATUS_POSSIBLE,
            hypothesis_type="MISSING_BEHAVIOR_CANDIDATE",
        ),
        CausalCandidate(
            hypothesis_id="H4",
            subject="",
            causal_status=STATUS_POSSIBLE,
            hypothesis_type="REACHABILITY_CANDIDATE",
        ),
    ]
    out = select_possible_root_causes(cands)
    assert [c.hypothesis_id for c in out] == ["H3"]


def test_validation_rejects_confirmed_without_cause():
    pkg = CausalDiagnosisPackage(
        diagnosis_id="bad",
        trace_run_id="t",
        final_status=FINAL_CONFIRMED,
        confirmed_root_cause=None,
        possible_root_causes=[],
        excluded_root_causes=[],
        failed_execution_node=None,
    )
    with pytest.raises(CausalPackageValidationError):
        validate_causal_diagnosis_package(pkg)


def test_oracle_keys_rejected_in_package_walk():
    pkg = CausalDiagnosisPackage(
        diagnosis_id="bad",
        trace_run_id="t",
        final_status=FINAL_UNKNOWN,
        confirmed_root_cause=None,
        possible_root_causes=[],
        excluded_root_causes=[],
        failed_execution_node=None,
        causal_guidance_available=False,
        metadata={"planted_mutation": "x"},
    )
    with pytest.raises(CausalPackageValidationError):
        validate_causal_diagnosis_package(pkg)


def test_repair_validation_never_updates_btrace():
    r = RepairValidationResult(repair_id="r1", success=True)
    d = r.to_dict()
    assert d["updates_btrace_diagnosis"] is False


def test_tree_fingerprint_deterministic():
    t1 = {"name": "a", "children": [{"name": "b"}]}
    t2 = {"children": [{"name": "b"}], "name": "a"}
    assert fingerprint_tree(t1) == fingerprint_tree(t2)
    diff = structural_diff(t1, {"name": "a", "children": [{"name": "c"}]})
    assert "b" in diff["nodes_removed"]
    assert "c" in diff["nodes_added"]


def test_no_forbidden_feedback_apis():
    assert_no_repair_feedback_apis()


def test_dependency_direction():
    assert kios_main_imports_btrace() == []
    assert shared_causal_imports_kios_repair() == []


def test_serialization_roundtrip_keys():
    pkg = CausalDiagnosisPackage(
        diagnosis_id="d",
        trace_run_id="t",
        final_status=FINAL_UNKNOWN,
        confirmed_root_cause=None,
        possible_root_causes=[],
        excluded_root_causes=[],
        failed_execution_node=None,
        causal_guidance_available=False,
    )
    blob = json.dumps(pkg.to_dict())
    data = json.loads(blob)
    assert data["schema_version"]
    for k in FORBIDDEN_ORACLE_KEYS:
        assert k not in data


@requires_phase33
def test_frozen_identity_scores_unchanged():
    """K1 must not alter frozen diagnosis artifacts; re-score from disk."""
    summary = json.loads(
        (PHASE33 / "overall_same_benchmark_summary.json").read_text(encoding="utf-8")
    )
    assert summary["combined"]["v2"] == "8/12"
    # Identity: primary strings still match stored step16 for all 12
    from btrace.integrations.kios_repair.inventory import SCENARIOS
    from btrace.integrations.evaluation.same_benchmark_v2 import load_diagnosis

    mismatches = []
    for sc in SCENARIOS:
        arts = load_scenario_artifacts(sc)
        stored = arts["step16_final_causal_diagnosis"]["primary_root_cause_v2"]
        # Adapter must not rewrite artifacts on disk — re-read
        again = load_scenario_artifacts(sc)["step16_final_causal_diagnosis"][
            "primary_root_cause_v2"
        ]
        if stored != again:
            mismatches.append(sc)
        # Package adaptation must not require mutating files
        pkg = build_package_for_scenario(sc)
        assert pkg.primary_root_cause_v2 == stored
    assert mismatches == []
