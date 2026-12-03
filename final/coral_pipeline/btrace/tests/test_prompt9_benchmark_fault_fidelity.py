"""Prompt-9 benchmark fault-injector fidelity tests (evaluation-only).

Tests injector semantics directly. Does not invoke BTRACE causal diagnosis.
Does not modify production causal algorithms.
"""

from __future__ import annotations

import copy

import pytest

from btrace.integrations.kios.symbolic_runner import (
    PREDICATE_REMOVAL_FIDELITY_CORRECTED,
    PREDICATE_REMOVAL_FIDELITY_LEGACY,
    apply_remove_predicate_fault,
)
from btrace.integrations.kios.world_blackboard import remove_predicate_from_world
from experiments.kios_repair.mutations import (
    delete_subtree,
    insert_precondition,
    replace_action,
    substitute_param,
    wrong_initial_hold,
)
from experiments.kios_repair.tree_utils import deep_copy_tree, deep_copy_world, walk


class FakeWorld:
    def __init__(self, state):
        self.state = copy.deepcopy(state)

    def clear_world(self):
        self.state = {"objects": [], "constraints": [], "relations": []}

    def get_world_to_json(self):
        return copy.deepcopy(self.state)

    def load_world_from_json(self, s):
        self.state = copy.deepcopy(s)


def _sample_world():
    return {
        "objects": [
            {"name": "left_hand", "properties": ["free"]},
            {"name": "clampgripper", "properties": []},
        ],
        "constraints": [
            {"source": "a", "name": "can_screw_to", "target": "b"},
        ],
        "relations": [
            {"source": "left_hand", "name": "hold", "target": "defaultgripper"},
            {"source": "left_hand", "name": "hold", "target": "clampgripper"},
            {"source": "clampgripper", "name": "hold", "target": "lampbulb"},
        ],
    }


def _hold_pairs(world):
    return {
        (r["source"], r["target"])
        for r in world.get("relations") or []
        if r.get("name") == "hold"
    }


def test_legacy_remove_predicate_wipes_world() -> None:
    before = _sample_world()
    world = FakeWorld(before)
    apply_remove_predicate_fault(
        world,
        "hold(left_hand, defaultgripper)",
        fidelity=PREDICATE_REMOVAL_FIDELITY_LEGACY,
    )
    assert world.state["relations"] == []
    assert world.state["objects"] == []
    assert world.state["constraints"] == []


def test_corrected_removes_only_target_relation() -> None:
    before = _sample_world()
    world = FakeWorld(before)
    apply_remove_predicate_fault(
        world,
        "hold(left_hand, defaultgripper)",
        fidelity=PREDICATE_REMOVAL_FIDELITY_CORRECTED,
    )
    holds = _hold_pairs(world.state)
    assert ("left_hand", "defaultgripper") not in holds
    assert ("left_hand", "clampgripper") in holds
    assert ("clampgripper", "lampbulb") in holds


def test_corrected_preserves_unrelated_objects_and_constraints() -> None:
    before = _sample_world()
    world = FakeWorld(before)
    apply_remove_predicate_fault(
        world,
        "hold(left_hand, defaultgripper)",
        fidelity=PREDICATE_REMOVAL_FIDELITY_CORRECTED,
    )
    assert len(world.state["objects"]) == 2
    assert any(o["name"] == "left_hand" for o in world.state["objects"])
    assert world.state["constraints"] == before["constraints"]
    # object properties preserved
    hand = next(o for o in world.state["objects"] if o["name"] == "left_hand")
    assert "free" in hand["properties"]


def test_corrected_multiple_relations_remain_intact() -> None:
    before = _sample_world()
    world = FakeWorld(before)
    apply_remove_predicate_fault(
        world,
        "hold(clampgripper, lampbulb)",
        fidelity=PREDICATE_REMOVAL_FIDELITY_CORRECTED,
    )
    holds = _hold_pairs(world.state)
    assert ("clampgripper", "lampbulb") not in holds
    assert len(holds) == 2


def test_corrected_nonexistent_target_does_not_wipe() -> None:
    before = _sample_world()
    world = FakeWorld(before)
    apply_remove_predicate_fault(
        world,
        "hold(no_such, thing)",
        fidelity=PREDICATE_REMOVAL_FIDELITY_CORRECTED,
    )
    assert _hold_pairs(world.state) == _hold_pairs(before)
    assert len(world.state["objects"]) == len(before["objects"])


def test_corrected_only_matching_grounding_removed() -> None:
    before = _sample_world()
    world = FakeWorld(before)
    apply_remove_predicate_fault(
        world,
        "hold(left_hand, clampgripper)",
        fidelity=PREDICATE_REMOVAL_FIDELITY_CORRECTED,
    )
    holds = _hold_pairs(world.state)
    assert ("left_hand", "clampgripper") not in holds
    assert ("left_hand", "defaultgripper") in holds


def test_corrected_is_deterministic() -> None:
    before = _sample_world()
    results = []
    for _ in range(3):
        world = FakeWorld(before)
        apply_remove_predicate_fault(
            world,
            "hold(left_hand, defaultgripper)",
            fidelity=PREDICATE_REMOVAL_FIDELITY_CORRECTED,
        )
        results.append(world.state)
    assert results[0] == results[1] == results[2]


def test_helper_remove_predicate_from_world_matches_corrected() -> None:
    before = _sample_world()
    expected = remove_predicate_from_world(before, "hold(left_hand, defaultgripper)")
    world = FakeWorld(before)
    apply_remove_predicate_fault(
        world,
        "hold(left_hand, defaultgripper)",
        fidelity=PREDICATE_REMOVAL_FIDELITY_CORRECTED,
    )
    assert world.state == expected


def test_persistent_removal_helper_still_single_key() -> None:
    """Control: PersistentRemoval uses remove_predicate_from_world (faithful)."""
    before = _sample_world()
    after = remove_predicate_from_world(before, "hold(left_hand, clampgripper)")
    assert ("left_hand", "defaultgripper") in _hold_pairs(after)
    assert ("left_hand", "clampgripper") not in _hold_pairs(after)


def test_default_fidelity_is_legacy() -> None:
    from btrace.integrations.kios.symbolic_runner import DEFAULT_PREDICATE_REMOVAL_FIDELITY

    assert DEFAULT_PREDICATE_REMOVAL_FIDELITY == PREDICATE_REMOVAL_FIDELITY_LEGACY
    world = FakeWorld(_sample_world())
    apply_remove_predicate_fault(world, "hold(left_hand, defaultgripper)")
    assert world.state["relations"] == []


# ---------------------------------------------------------------------------
# Structural / param / world mutation injectors (catalogue operators)
# ---------------------------------------------------------------------------


def _mini_tree():
    return {
        "name": "sequence: screw(lampbulb, lampbase, clampgripper, left_hand)",
        "children": [
            {
                "name": "selector: change_tool(left_hand, defaultgripper, clampgripper)",
                "children": [
                    {"name": "action: change_tool(left_hand, defaultgripper, clampgripper)"},
                    {"name": "target: hold(left_hand, clampgripper)"},
                ],
            },
            {
                "name": "selector: pick_up(left_hand, clampgripper, lampbulb)",
                "children": [
                    {"name": "action: pick_up(left_hand, clampgripper, lampbulb)"},
                    {"name": "precondition: hold(left_hand, clampgripper)"},
                ],
            },
            {"name": "action: screw(left_hand, clampgripper, lampbulb, lampbase)"},
        ],
    }


def test_substitute_param_scopes_to_pick_up_subtree() -> None:
    tree, world, meta = substitute_param(
        _mini_tree(),
        _sample_world(),
        find="clampgripper",
        replace="parallelgripper",
        subtree_name_contains="selector: pick_up(left_hand, clampgripper, lampbulb)",
    )
    names = [n.get("name") for _, n in walk(tree)]
    assert any("pick_up(left_hand, parallelgripper" in str(n) for n in names)
    # change_tool branch unchanged
    assert any(
        n == "action: change_tool(left_hand, defaultgripper, clampgripper)" for n in names
    )
    assert meta["operator"] == "substitute_param"
    assert world == _sample_world() or deep_copy_world(_sample_world())


def test_delete_subtree_removes_only_named_branch() -> None:
    tree, _world, meta = delete_subtree(
        _mini_tree(),
        _sample_world(),
        match_name_contains="selector: change_tool",
    )
    names = [str(n.get("name")) for _, n in walk(tree)]
    assert not any("change_tool" in n for n in names)
    assert any("pick_up" in n for n in names)
    assert meta["operator"] == "delete_subtree"


def test_insert_precondition_adds_named_node() -> None:
    from experiments.kios_repair.mutations import insert_precondition

    tree, _world, meta = insert_precondition(
        _mini_tree(),
        _sample_world(),
        parent_name_contains="sequence: screw",
        name="precondition: hold(left_hand, parallelgripper)",
        summary="injected",
        index=0,
    )
    names = [str(n.get("name")) for _, n in walk(tree)]
    assert "precondition: hold(left_hand, parallelgripper)" in names
    assert meta["operator"] == "insert_precondition"


def test_replace_action_changes_predicate_keeps_params() -> None:
    tree, _world, meta = replace_action(
        _mini_tree(),
        _sample_world(),
        from_action="screw",
        to_action="place",
    )
    names = [str(n.get("name")) for _, n in walk(tree)]
    assert any(n.startswith("action: place(") for n in names)
    assert not any(n.startswith("action: screw(") for n in names)
    assert meta["to_action"] == "place"


def test_wrong_initial_hold_rewrites_only_hand_hold() -> None:
    _tree, world, meta = wrong_initial_hold(
        _mini_tree(),
        _sample_world(),
        hand="left_hand",
        from_tool="defaultgripper",
        to_tool="parallelgripper",
    )
    holds = _hold_pairs(world)
    assert ("left_hand", "parallelgripper") in holds
    assert ("left_hand", "defaultgripper") not in holds
    # unrelated hold preserved
    assert ("clampgripper", "lampbulb") in holds
    assert meta["operator"] == "wrong_initial_hold"


def test_phase31_and_phase32_are_protected_outputs() -> None:
    from btrace.integrations.evaluation.benchmark_output_safety import (
        is_protected_output_root,
    )
    from pathlib import Path

    base = Path(__file__).resolve().parents[2] / "btrace_outputs" / "baselines"
    assert is_protected_output_root(base / "phase31_remove_node_same_benchmark")
    assert is_protected_output_root(base / "phase32_post_structural_coverage_analysis")
    assert is_protected_output_root(base / "phase33_corrected_benchmark_fidelity")
    assert not is_protected_output_root(base / "phase34_comprehensive_final_evaluation")
