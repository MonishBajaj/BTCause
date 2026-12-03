"""P8.2 structural guidance renderer tests — presentation only, no LLM."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
CORAL = REPO / "coral_pipeline"
if str(CORAL) not in sys.path:
    sys.path.insert(0, str(CORAL))

from btrace.integrations.kios_repair.assisted_prompt import (
    ASSISTED_GUIDANCE_TEMPLATE_VERSION,
    compose_assisted_target,
    compose_assisted_target_p7_causal_only,
    build_invoke_request,
)
from btrace.integrations.kios_repair.context import ARM_ASSISTED, ARM_ORIGINAL
from btrace.integrations.kios_repair.diagnosis_adapter import build_package_for_scenario
from btrace.integrations.kios_repair.dto import FORBIDDEN_ORACLE_KEYS
from btrace.integrations.kios_repair.structural_guidance_renderer import (
    STRUCTURAL_RENDERER_VERSION,
    render_structural_guidance,
)
from btrace.integrations.kios_repair.guidance import resolve_assisted_authority
from experiments.p7_multifamily_btrace_kios_repair_evaluation.scenario_loader import (
    package_root_for,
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


def _pkg(sid: str):
    return build_package_for_scenario(sid, root=package_root_for(sid))


def _prompt(sid: str) -> str:
    return compose_assisted_target("target: task", _pkg(sid))


def _p7_prompt(sid: str) -> str:
    return compose_assisted_target_p7_causal_only("target: task", _pkg(sid))


# CONFIRMED_INSERT_RENDERING
def test_confirmed_insert_rendering_p6_chair_03():
    text = _prompt("p6_chair_03")
    assert "=== STRUCTURAL REPAIR GUIDANCE ===" in text
    assert "Intervention: INSERT_BEHAVIOR" in text
    assert "sequence: change_tool(left_hand, defaultgripper, inwardgripper)" in text
    assert "Child index: 1" in text
    assert "precondition: is_empty(defaultgripper)" in text
    assert "replay_validated: true" in text
    assert "Do not infer another insertion location" in text


def test_confirmed_insert_rendering_g2_gear_02():
    text = _prompt("g2_gear_02")
    assert "sequence: change_tool(left_hand, outwardgripper, clampgripper)" in text
    assert "precondition: is_empty(outwardgripper)" in text


# CONFIRMED_REMOVE_RENDERING
def test_confirmed_remove_rendering_g2_chair_02():
    text = _prompt("g2_chair_02")
    assert "Intervention: REMOVE_NODE" in text
    assert "precondition: hold(left_hand, parallelgripper)" in text
    assert "Structural path: [1, 0]" in text
    assert "exact target occurrence" in text


def test_confirmed_remove_rendering_insert_blocking():
    text = _prompt("insert_blocking_precondition")
    assert "Intervention: REMOVE_NODE" in text
    assert "sequence: screw" in text


# PARTIAL_REPLACE_RENDERING
def test_partial_replace_rendering_p6_place_01():
    text = _prompt("p6_place_01")
    assert "Intervention: REPLACE_BEHAVIOR" in text
    assert "action: change_tool(left_hand, outwardgripper, lampshade)" in text
    assert "Replacement behavior: pick_up" in text
    assert "Exact tree path: not validated" in text
    assert "replay_validated: false" in text
    assert "validation_source: escalation_validation" in text
    assert "Do NOT treat this as replay-validated structural placement" in text


# MULTI_POSSIBLE_UNRANKED
def test_multi_possible_unranked_p6_chair_01():
    text = _prompt("p6_chair_01")
    assert "=== UNCERTAINTY ===" in text
    assert "NOT confirmed one of these" in text
    assert "Do not interpret list order as ranking" in text
    assert "preferred" not in text.lower() or "do not provide a preferred" in text.lower()
    assert "Possible hypothesis H" in text
    assert text.count("Possible hypothesis") >= 5


# PARAMETER_AMBIGUITY_UNRANKED
def test_parameter_ambiguity_unranked_p6_gear_01():
    text = _prompt("p6_gear_01")
    assert "=== PARAMETER LOCUS AMBIGUITY ===" in text
    assert "unranked" in text.lower()
    assert "Possible parameter locus" in text
    assert "localization:" in text


def test_null_structural_fields_no_fake_path():
    text = _prompt("p6_place_01")
    assert "structural_path: [" not in text.split("STRUCTURAL REPAIR GUIDANCE")[-1]


def test_no_oracle_fields():
    for sid in DIRECT:
        lower = _prompt(sid).lower()
        for key in FORBIDDEN_ORACLE_KEYS:
            assert key.replace("_", " ") not in lower
        assert "reference tree" not in lower
        assert "ground truth repair" not in lower


def test_no_status_inflation_p6_place_01():
    pkg = _pkg("p6_place_01")
    auth = resolve_assisted_authority(pkg)
    block = render_structural_guidance(pkg, auth)
    assert "Status: INCONCLUSIVE" in block
    assert "Status: CONFIRMED" not in block.split("STRUCTURAL REPAIR GUIDANCE")[-1][:200]


def test_minimal_edit_constraint_present():
    text = _prompt("p6_chair_03")
    assert "=== REPAIR CONSTRAINTS (MINIMAL LOCAL EDIT) ===" in text
    assert "modify only the indicated local region" in text


def test_p7_fallback_when_no_structural_payload():
    pkg = _pkg("p6_chair_03")
    pkg.structural_interventions = []
    p7 = compose_assisted_target_p7_causal_only("target: task", pkg)
    p8 = compose_assisted_target("target: task", pkg)
    assert p7 == p8
    assert "STRUCTURAL REPAIR GUIDANCE" not in p8


def test_original_kios_main_prompt_unchanged():
    req = build_invoke_request(
        target="target: assemble",
        initial_world_state={},
        runtime_world_state={},
        last_behavior_tree={"name": "root"},
        last_failed_node=None,
        arm=ARM_ORIGINAL,
    )
    assert req["target"] == "target: assemble"


def test_p7_causal_section_unchanged_for_p6_chair_03():
    old = _p7_prompt("p6_chair_03")
    new = _prompt("p6_chair_03")
    assert new.startswith(old)
    assert "STRUCTURAL REPAIR GUIDANCE" in new[len(old) :]


def test_renderer_version_bumped():
    assert ASSISTED_GUIDANCE_TEMPLATE_VERSION == "k2.1.0"
    assert STRUCTURAL_RENDERER_VERSION == "p8.2.0"
