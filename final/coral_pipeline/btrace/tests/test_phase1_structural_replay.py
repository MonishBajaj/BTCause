"""Phase-1 structural counterfactual replay unit tests."""

from __future__ import annotations

import copy

import pytest

from btrace.shared.counterfactual_tree_mutation import (
    MUTATION_AMBIGUOUS,
    MUTATION_NOT_EXECUTABLE,
    MUTATION_OK,
    apply_counterfactual_intervention,
    compute_mutation_integrity_diff,
    rebind_parameters_in_behavior_unit,
    tree_content_hash,
)
from btrace.shared.executable_replay import (
    INT_ORDER,
    INT_REBIND_PARAMETER,
    INT_REPLACE_BEHAVIOR,
    ReplayIntervention,
)
from btrace.shared.structural_tree_ops import clone_tree, walk


def _pick_up_tree() -> dict:
    return {
        "name": "sequence: root",
        "type_name": "sequence",
        "children": [
            {
                "name": "selector: pick_up(left_hand, parallelgripper, lampbulb)",
                "type_name": "selector",
                "children": [
                    {"name": "target: hold(parallelgripper, lampbulb)", "type_name": "target"},
                    {
                        "name": "sequence: pick_up(left_hand, parallelgripper, lampbulb)",
                        "type_name": "sequence",
                        "children": [
                            {
                                "name": "precondition: is_empty(parallelgripper)",
                                "type_name": "precondition",
                            },
                            {
                                "name": "precondition: hold(left_hand, parallelgripper)",
                                "type_name": "precondition",
                            },
                            {
                                "name": "action: pick_up(left_hand, parallelgripper, lampbulb)",
                                "type_name": "action",
                            },
                        ],
                    },
                ],
            },
            {
                "name": "action: change_tool(left_hand, defaultgripper, clampgripper)",
                "type_name": "action",
            },
        ],
    }


def test_parameter_rebind_resolves_behavior_unit_and_subtree() -> None:
    tree = _pick_up_tree()
    original = copy.deepcopy(tree)
    result = apply_counterfactual_intervention(
        tree,
        ReplayIntervention(
            kind=INT_REBIND_PARAMETER,
            subject="action: pick_up(left_hand, parallelgripper, lampbulb)",
            parameters={"tool": "clampgripper"},
            observed_binding={"tool": "parallelgripper"},
        ),
    )
    assert result.status == MUTATION_OK
    assert result.success
    assert result.integrity_diff["unintended_change_count"] == 0
    names = [n.get("name") for _, n in walk(result.mutated_tree)]
    assert not any("parallelgripper" in str(n) for n in names if "pick_up" in str(n))
    assert any(n == "action: change_tool(left_hand, defaultgripper, clampgripper)" for n in names)
    assert tree == original


def test_parameter_rebind_ambiguous_target() -> None:
    tree = {
        "name": "sequence: root",
        "type_name": "sequence",
        "children": [
            {"name": "action: A(x)", "type_name": "action"},
            {"name": "action: A(x)", "type_name": "action"},
        ],
    }
    result = apply_counterfactual_intervention(
        tree,
        ReplayIntervention(
            kind=INT_REBIND_PARAMETER,
            subject="action: A(x)",
            parameters={"x": "y"},
            observed_binding={"x": "x"},
        ),
    )
    assert result.status == MUTATION_AMBIGUOUS


def test_parameter_rebind_invalid_target() -> None:
    tree = _pick_up_tree()
    result = apply_counterfactual_intervention(
        tree,
        ReplayIntervention(
            kind=INT_REBIND_PARAMETER,
            subject="action: MISSING(a, b, c)",
            parameters={"b": "z"},
            observed_binding={"b": "b"},
        ),
    )
    assert result.status == MUTATION_NOT_EXECUTABLE


def test_order_repair_swaps_siblings() -> None:
    tree = {
        "name": "sequence: root",
        "type_name": "sequence",
        "children": [
            {"name": "action: B()", "type_name": "action"},
            {"name": "action: A()", "type_name": "action"},
            {"name": "action: C()", "type_name": "action"},
        ],
    }
    original = copy.deepcopy(tree)
    result = apply_counterfactual_intervention(
        tree,
        ReplayIntervention(kind=INT_ORDER, producer="A()", consumer="B()"),
        order_plan={
            "sequence_parent_name": "sequence: root",
            "move_behavior": "action: A()",
            "before_behavior": "action: B()",
            "executable_sequence_reorder": True,
        },
    )
    assert result.status == MUTATION_OK
    names = [c["name"] for c in result.mutated_tree["children"]]
    assert names == ["action: A()", "action: B()", "action: C()"]
    assert tree == original


def test_substitution_preserves_locus() -> None:
    tree = {
        "name": "sequence: root",
        "type_name": "sequence",
        "children": [
            {"name": "action: A(x)", "type_name": "action"},
            {"name": "action: Y()", "type_name": "action"},
        ],
    }
    original = copy.deepcopy(tree)

    def build_replacement(_interv: ReplayIntervention) -> dict:
        return {"name": "action: B(x)", "type_name": "action"}

    result = apply_counterfactual_intervention(
        tree,
        ReplayIntervention(
            kind=INT_REPLACE_BEHAVIOR,
            subject="action: A(x)",
            replacement_behavior="B",
            binding={"x": "x"},
        ),
        build_replacement=build_replacement,
    )
    assert result.status == MUTATION_OK
    names = [c["name"] for c in result.mutated_tree["children"]]
    assert names == ["action: B(x)", "action: Y()"]
    assert tree == original


def test_negative_rebind_does_not_confirm_mutation_integrity() -> None:
    """Plausible but wrong parameter change should still mutate only intended unit."""
    tree = _pick_up_tree()
    result = apply_counterfactual_intervention(
        tree,
        ReplayIntervention(
            kind=INT_REBIND_PARAMETER,
            subject="action: change_tool(left_hand, defaultgripper, clampgripper)",
            parameters={"tool2": "parallelgripper"},
            observed_binding={"tool2": "clampgripper"},
        ),
    )
    assert result.status == MUTATION_OK
    pick_names = [
        n.get("name")
        for _, n in walk(result.mutated_tree)
        if "pick_up" in str(n.get("name", ""))
    ]
    assert any("parallelgripper" in str(n) for n in pick_names)


def test_mutation_integrity_diff_classifies_intended_only() -> None:
    before = _pick_up_tree()
    after = clone_tree(before)
    _, applied, _ = rebind_parameters_in_behavior_unit(
        after,
        subject="action: pick_up(left_hand, parallelgripper, lampbulb)",
        parameters={"tool": "clampgripper"},
        observed_binding={"tool": "parallelgripper"},
    )
    unit_path = tuple(applied["behavior_unit_path"])
    diff = compute_mutation_integrity_diff(before, after, intended_paths=[unit_path])
    assert diff["unintended_change_count"] == 0
    assert diff["intended_change_count"] >= 1


def test_tree_hash_stable() -> None:
    tree = _pick_up_tree()
    assert tree_content_hash(tree) == tree_content_hash(copy.deepcopy(tree))
