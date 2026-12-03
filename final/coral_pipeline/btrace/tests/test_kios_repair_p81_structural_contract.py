"""P8.1 structural repair contract tests — no LLM, frozen artifacts only."""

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

from btrace.integrations.kios_repair.assisted_prompt import (
    compose_assisted_target,
    compose_assisted_target_p7_causal_only,
)
from btrace.integrations.kios_repair.diagnosis_adapter import (
    build_causal_diagnosis_package,
    build_package_for_scenario,
    load_scenario_artifacts,
)
from btrace.integrations.kios_repair.dto import STATUS_CONFIRMED, STATUS_INCONCLUSIVE
from btrace.integrations.kios_repair.structural_intervention import (
    STRUCTURAL_SCHEMA_VERSION,
    StructuralInterventionPayload,
    attach_structural_interventions,
    build_structural_payload_for_candidate,
    causal_core_dict,
)
from experiments.p7_multifamily_btrace_kios_repair_evaluation.scenario_loader import (
    package_root_for,
)

P7_OUT = (
    CORAL
    / "btrace_outputs"
    / "baselines"
    / "p7_multifamily_btrace_kios_repair_evaluation"
)
PHASE33 = CORAL / "btrace_outputs" / "baselines" / "phase33_corrected_benchmark_fidelity"
P6_DX = CORAL / "btrace_outputs" / "baselines" / "p6_independent_validation_results" / "diagnoses"
G3_DX = (
    CORAL
    / "btrace_outputs"
    / "baselines"
    / "post_g3_final_validation"
    / "g3_development"
    / "diagnoses"
)

DIRECT = [
    "p6_chair_03",
    "g2_gear_02",
    "p6_chair_01",
    "p6_gear_01",
    "p6_place_01",
    "g2_chair_02",
    "insert_blocking_precondition",
]


def _root_for(sid: str) -> Path:
    return package_root_for(sid)


def _pkg(sid: str):
    return build_package_for_scenario(sid, root=_root_for(sid))


def _primary_confirmed_payload(pkg):
    c = pkg.confirmed_root_cause
    if c is None:
        raise AssertionError("no confirmed_root_cause")
    hid = c.hypothesis_id
    for p in pkg.structural_interventions:
        d = p.to_dict() if hasattr(p, "to_dict") else p
        if d.get("hypothesis_id") == hid:
            return d
    raise AssertionError(f"no structural payload for confirmed {hid!r}")


def _payloads_by_hid(pkg):
    out = {}
    for p in pkg.structural_interventions:
        d = p.to_dict() if hasattr(p, "to_dict") else p
        out[d["hypothesis_id"]] = d
    return out


@pytest.mark.parametrize("sid", DIRECT, ids=DIRECT)
def test_golden_scenario_builds_structural_payloads(sid: str):
    pkg = _pkg(sid)
    assert isinstance(pkg.structural_interventions, list)
    assert len(pkg.structural_interventions) >= 1


def test_insert_p6_chair_03_exact_parent_index_anchor():
    pkg = _pkg("p6_chair_03")
    p = _primary_confirmed_payload(pkg)
    st = p["structural_target"]
    assert st["parent_name"] == "sequence: change_tool(left_hand, defaultgripper, inwardgripper)"
    assert st["child_index"] == 1
    assert st["insertion_before"] == "precondition: is_empty(defaultgripper)"
    assert p["provenance"]["replay_validated"] is True
    assert p["provenance"]["oracle_accessed"] is False


def test_insert_g2_gear_02_exact_parent_index_anchor():
    pkg = _pkg("g2_gear_02")
    p = _primary_confirmed_payload(pkg)
    st = p["structural_target"]
    assert st["parent_name"] == "sequence: change_tool(left_hand, outwardgripper, clampgripper)"
    assert st["child_index"] == 1
    assert st["insertion_before"] == "precondition: is_empty(outwardgripper)"
    assert p["provenance"]["replay_validated"] is True


def test_remove_g2_chair_02_path_identifies_exact_node():
    pkg = _pkg("g2_chair_02")
    p = _primary_confirmed_payload(pkg)
    st = p["structural_target"]
    assert st["node_name"] == "precondition: hold(left_hand, parallelgripper)"
    assert st["parent_name"] == "sequence: screw(chairnut1, chairseatbolt1, inwardgripper, left_hand)"
    assert st["child_index"] == 0
    assert st["structural_path"] == [1, 0]
    assert p["provenance"]["replay_validated"] is True


def test_remove_insert_blocking_precondition_path():
    pkg = _pkg("insert_blocking_precondition")
    p = _primary_confirmed_payload(pkg)
    st = p["structural_target"]
    assert st["node_name"] == "precondition: hold(left_hand, parallelgripper)"
    assert "sequence: screw" in st["parent_name"]
    assert st["child_index"] == 0
    assert isinstance(st["structural_path"], list)
    assert p["provenance"]["replay_validated"] is True


def test_replace_p6_place_01_old_new_no_path():
    pkg = _pkg("p6_place_01")
    p = _primary_confirmed_payload(pkg)
    assert p["hypothesis_id"] == "H7:BEHAVIOR_SUBSTITUTION_CANDIDATE"
    rep = p["replacement"]
    assert rep["old_behavior"] == "action: change_tool(left_hand, outwardgripper, lampshade)"
    assert rep["new_behavior"] == "pick_up"
    assert "structural_target" not in p or not p.get("structural_target")
    assert p["provenance"]["replay_validated"] is False
    assert p["provenance"]["validation_source"] == "escalation_validation"
    # package final_status is CONFIRMED; candidate causal_status remains INCONCLUSIVE (frozen)
    assert p["causal_status"] == "INCONCLUSIVE"


def test_possible_p6_chair_01_multiple_payloads_no_ranking():
    pkg = _pkg("p6_chair_01")
    assert pkg.confirmed_root_cause is None
    payloads = _payloads_by_hid(pkg)
    assert len(payloads) >= 5
    statuses = {p["causal_status"] for p in payloads.values()}
    assert STATUS_INCONCLUSIVE in statuses or "POSSIBLE" in statuses
    # no artificial ordering field
    for p in payloads.values():
        assert "rank" not in p
        assert "preference" not in p


def test_possible_p6_gear_01_parameter_loci_separate():
    pkg = _pkg("p6_gear_01")
    payloads = _payloads_by_hid(pkg)
    param = [p for p in payloads.values() if p["intervention_kind"] == "REBIND_PARAMETER"]
    assert len(param) >= 1
    locs = {p.get("parameter_target", {}).get("localization") for p in param}
    assert any(locs)
    # producer and consumer hypotheses remain distinct rows when both present
    subs = [p for p in payloads.values() if "SUBSTITUTION" in p.get("hypothesis_id", "")]
    assert len(subs) >= 1


def test_oracle_unsafe_field_rejected():
    arts = load_scenario_artifacts("p6_chair_03", root=_root_for("p6_chair_03"))
    pkg = build_causal_diagnosis_package(arts, validate=False)
    c = pkg.confirmed_root_cause
    assert c is not None
    poisoned = deepcopy(dict(arts))
    # Simulate oracle access — must block replay-derived placement
    from btrace.integrations.kios_repair.structural_intervention import (
        build_structural_payload_for_candidate,
    )

    payload = build_structural_payload_for_candidate(
        c,
        artifacts=poisoned,
        oracle_flags={"oracle_accessed_during_diagnosis": True},
    )
    d = payload.to_dict()
    assert d["provenance"]["oracle_accessed"] is True
    st = d.get("structural_target") or {}
    assert "parent_name" not in st
    assert "insertion_before" not in st
    assert any("oracle" in x for x in d["provenance"].get("excluded_fields", []))


def test_nullability_serialization():
    payload = StructuralInterventionPayload(
        hypothesis_id="H1:TEST",
        intervention_kind="INSERT_BEHAVIOR",
        causal_status="INCONCLUSIVE",
        subject="put_down",
    )
    blob = json.dumps(payload.to_dict())
    data = json.loads(blob)
    assert data["hypothesis_id"] == "H1:TEST"
    assert "structural_target" not in data
    assert "replacement" not in data


def test_backward_compatibility_causal_core_unchanged():
    arts = load_scenario_artifacts("delete_change_tool_branch", root=PHASE33)
    pkg_before = build_causal_diagnosis_package(deepcopy(arts), validate=True)
    core = causal_core_dict(pkg_before)
    assert core["confirmed_root_cause"] is not None
    assert core["final_status"] == "CONFIRMED"
    assert "structural_interventions" not in core


def test_p7_assisted_prompt_causal_only_unchanged_by_p82():
    pkg = _pkg("p6_chair_03")
    text = compose_assisted_target_p7_causal_only("target: task", pkg)
    assert "structural_path" not in text
    assert "child_index" not in text
    assert "parent_name" not in text
    assert "STRUCTURAL REPAIR GUIDANCE" not in text


def test_diagnosis_primary_v2_unchanged():
    for sid in ("p6_chair_03", "g2_chair_02", "insert_blocking_precondition"):
        arts = load_scenario_artifacts(sid, root=_root_for(sid))
        stored = arts["step16_final_causal_diagnosis"]["primary_root_cause_v2"]
        pkg = build_package_for_scenario(sid, root=_root_for(sid))
        assert pkg.primary_root_cause_v2 == stored
        assert pkg.structural_interventions
