"""Orphan STATE_REQUIREMENT_FAILURE (zero producers) → REMOVE_NODE, not init-repair."""

from __future__ import annotations

from pathlib import Path

from btrace.integrations.kios_repair.repairability import (
    default_intervention_for_hypothesis,
    has_no_known_producer,
    intervention_for_state_requirement_failure,
)
from btrace.shared.executable_replay import INT_REMOVE_NODE, INT_STATE_INIT_REPAIR
from btrace.shared.hypothesis_intervention import (
    ADM_ADMISSIBLE,
    HypothesisInterventionPlanner,
    InterventionAdmissibilityEvaluator,
)
from btrace.shared.semantic_causality import VAR_STATE_VALUE
from btrace.shared.semantic_fault import HYP_STATE, SemanticFaultHypothesis


def test_repair_table_routes_zero_producers_to_remove_node() -> None:
    assert (
        intervention_for_state_requirement_failure(
            producer_candidates=[],
        )
        == "REMOVE_NODE"
    )
    assert (
        intervention_for_state_requirement_failure(
            producer_candidates=["change_tool", "pick_up"],
        )
        == "STATE_INITIALIZATION_REPAIR"
    )
    # Missing producer evidence keeps init default (backward compatible).
    assert (
        default_intervention_for_hypothesis("STATE_REQUIREMENT_FAILURE")
        == "STATE_INITIALIZATION_REPAIR"
    )
    assert (
        default_intervention_for_hypothesis(
            "STATE_REQUIREMENT_FAILURE",
            evidence={"producer_candidates": [], "no_known_producer": True},
        )
        == "REMOVE_NODE"
    )


def test_has_no_known_producer_requires_explicit_empty_or_flag() -> None:
    assert has_no_known_producer(producer_candidates=[]) is True
    assert has_no_known_producer(producer_candidates=["change_tool"]) is False
    assert has_no_known_producer(evidence={}) is False
    assert has_no_known_producer(evidence={"no_known_producer": True}) is True


def test_planner_orphan_state_emits_remove_node() -> None:
    hyp = SemanticFaultHypothesis(
        hypothesis_id="H1:STATE_REQUIREMENT_FAILURE",
        hypothesis_type=HYP_STATE,
        subject="seating_confirmed(peg_green)",
        related_requirement="seating_confirmed(peg_green)",
        related_behavior="precondition: seating_confirmed(peg_green)",
        evidence={
            "consumer": "precondition: seating_confirmed(peg_green)",
            "producer_candidates": [],
            "no_known_producer": True,
            "orphan_requirement": True,
            "structural_unknown_candidate": "precondition: seating_confirmed(peg_green)",
        },
    )
    plan = HypothesisInterventionPlanner().plan_hypothesis(
        hyp,
        causal_variables=[
            {
                "variable_type": VAR_STATE_VALUE,
                "subject": "seating_confirmed(peg_green)",
                "counterfactual_value": True,
            }
        ],
    )
    prop = plan.primary_proposal
    assert prop is not None
    assert prop.kind == INT_REMOVE_NODE
    assert prop.subject == "precondition: seating_confirmed(peg_green)"
    adm = InterventionAdmissibilityEvaluator().evaluate(hyp, prop)
    assert adm.status == ADM_ADMISSIBLE


def test_planner_state_with_producers_keeps_init_repair() -> None:
    hyp = SemanticFaultHypothesis(
        hypothesis_id="H1:STATE_REQUIREMENT_FAILURE",
        hypothesis_type=HYP_STATE,
        subject="hold(left_hand, clampgripper)",
        related_requirement="hold(left_hand, clampgripper)",
        related_behavior="precondition: hold(left_hand, clampgripper)",
        evidence={
            "consumer": "precondition: hold(left_hand, clampgripper)",
            "producer_candidates": ["change_tool", "pick_up"],
            "no_known_producer": False,
        },
    )
    plan = HypothesisInterventionPlanner().plan_hypothesis(
        hyp,
        causal_variables=[
            {
                "variable_type": VAR_STATE_VALUE,
                "subject": "hold(left_hand, clampgripper)",
                "counterfactual_value": True,
            }
        ],
    )
    prop = plan.primary_proposal
    assert prop is not None
    assert prop.kind == INT_STATE_INIT_REPAIR


# --- End-to-end guards on the real frozen captures -------------------------
#
# The synthetic-evidence tests above pass even when the real pipeline is broken:
# Step-11 hypothesis evidence carries no producer keys at all, so the routing
# has to read Step-9 gap data. These tests pin the actual diagnosis→guidance
# result for the two peg_slot faults that sit on opposite sides of the rule.

import pytest

from btrace.integrations.kios_repair.diagnosis_adapter import (
    build_causal_diagnosis_package,
    load_scenario_artifacts,
)
from btrace.integrations.kios_repair.repairability import orphan_state_predicates

_CAPTURES = Path(__file__).resolve().parents[2] / "peg_slot_demo" / "captures"


def _confirmed_kind(scenario_id: str) -> str:
    if not (_CAPTURES / scenario_id).is_dir():
        pytest.skip(f"capture {scenario_id} not present")
    pkg = build_causal_diagnosis_package(
        load_scenario_artifacts(scenario_id, root=_CAPTURES)
    )
    assert pkg.confirmed_root_cause is not None
    return pkg.confirmed_root_cause.validated_intervention_kind


def test_fault1_orphan_precondition_routes_to_remove_node() -> None:
    """seating_confirmed(peg_green) has no producer and is not a domain fact."""
    assert _confirmed_kind("fault1_structural_seating_check") == "REMOVE_NODE"


def test_fault5_real_producer_keeps_state_initialization_repair() -> None:
    """hold(left_hand, clampgripper) is producible — init-repair stays correct."""
    assert (
        _confirmed_kind("fault5_wrong_initial_tool") == "STATE_INITIALIZATION_REPAIR"
    )


def test_orphan_detection_requires_all_three_conditions() -> None:
    def gap(key, *, producers, structural_unknown, role):
        ev = {}
        if structural_unknown:
            ev["structural_unknown_candidate"] = f"precondition: {key}"
        return {
            "state_predicate": {"key": key, "metadata": {"semantic_role": role}},
            "producer_candidates": list(producers),
            "semantic_role": role,
            "evidence": ev,
        }

    # Fault #1 shape: zero producers + structural-unknown + STATE_REQUIREMENT.
    assert orphan_state_predicates(
        [gap("seating_confirmed(p)", producers=[], structural_unknown=True,
             role="STATE_REQUIREMENT")]
    ) == frozenset({"seating_confirmed(p)"})

    # A declared domain axiom (can_place_to) has zero producers but is MECHANISM
    # and carries no structural_unknown flag — must never be deleted.
    assert orphan_state_predicates(
        [gap("can_place_to(a, b)", producers=[], structural_unknown=False,
             role="MECHANISM")]
    ) == frozenset()
    assert orphan_state_predicates(
        [gap("can_screw_to(a, b)", producers=[], structural_unknown=True,
             role="MECHANISM")]
    ) == frozenset()

    # Fault #5 shape: producers appear on only ONE of several gap rows for the
    # predicate, so the check must aggregate rather than test each row.
    assert orphan_state_predicates(
        [
            gap("hold(h, t)", producers=[], structural_unknown=True,
                role="STATE_REQUIREMENT"),
            gap("hold(h, t)", producers=["pick_up", "change_tool"],
                structural_unknown=True, role="STATE_REQUIREMENT"),
        ]
    ) == frozenset()

    # No gap data at all → no opinion (callers keep their legacy behavior).
    assert orphan_state_predicates([]) == frozenset()
    assert orphan_state_predicates(None) == frozenset()
