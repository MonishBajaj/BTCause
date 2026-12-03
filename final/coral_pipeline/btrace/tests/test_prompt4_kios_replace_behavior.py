"""Prompt-4 KIOS structural REPLACE_BEHAVIOR tests (no planted reference restore)."""

from __future__ import annotations

import copy

import pytest

from btrace.integrations.kios.counterfactual_executor import (
    KIOSCounterfactualExecutor,
    build_inferred_behavior_subtree,
    replace_behavior_at_position,
)
from btrace.shared.executable_replay import (
    INT_REPLACE_BEHAVIOR,
    CounterfactualReplayRequest,
    ReplayIntervention,
)


def _sample_tree() -> dict:
    return {
        "name": "sequence: root",
        "type_name": "sequence",
        "children": [
            {"name": "action: X()", "type_name": "action"},
            {
                "name": "selector: A(x)",
                "type_name": "selector",
                "children": [
                    {
                        "name": "sequence: A(x)",
                        "type_name": "sequence",
                        "children": [{"name": "action: A(x)", "type_name": "action"}],
                    }
                ],
            },
            {"name": "action: Y()", "type_name": "action"},
        ],
    }


def test_kios_replace_at_exact_position_preserves_siblings() -> None:
    tree = _sample_tree()
    original = copy.deepcopy(tree)
    subtree = {
        "name": "selector: B(x)",
        "type_name": "selector",
        "children": [],
        "metadata": {
            "constructed_from": "INFERRED_HYPOTHESIS",
            "not_planted_reference_restore": True,
        },
    }
    meta = replace_behavior_at_position(tree, "action: A(x)", subtree)
    assert meta is not None
    assert meta["child_index"] == 1
    assert meta["not_planted_reference_restore"] is True
    names = [c["name"] for c in tree["children"]]
    assert names == ["action: X()", "selector: B(x)", "action: Y()"]
    assert original != tree
    assert [c["name"] for c in original["children"]][1] == "selector: A(x)"


def test_kios_ambiguous_target_returns_none() -> None:
    tree = {
        "name": "sequence: root",
        "type_name": "sequence",
        "children": [
            {"name": "action: A(x)", "type_name": "action"},
            {"name": "action: A(x)", "type_name": "action"},
        ],
    }
    assert replace_behavior_at_position(tree, "action: A(x)", {"name": "B"}) is None


def test_build_inferred_subtree_not_planted() -> None:
    subtree = build_inferred_behavior_subtree(
        "screw",
        {
            "hand": "left_hand",
            "tool": "clampgripper",
            "part1": "lampbulb",
            "part2": "lampbase",
        },
    )
    if subtree is None:
        pytest.skip("domain world definition unavailable in this environment")
    assert subtree.get("metadata", {}).get("not_planted_reference_restore") is True


def test_executor_supports_replace() -> None:
    ex = KIOSCounterfactualExecutor()
    interv = ReplayIntervention(
        kind=INT_REPLACE_BEHAVIOR,
        subject="action: A(x)",
        replacement_behavior="B",
        binding={"p": "x"},
    )
    assert ex.supports(interv)
    unsupported = ReplayIntervention(
        kind=INT_REPLACE_BEHAVIOR,
        subject="action: A(x)",
        replacement_behavior="B",
        binding={},
        limitations=["ungrounded_behavior_binding"],
    )
    assert not ex.supports(unsupported)


def test_executor_immutability_on_failed_locate() -> None:
    ex = KIOSCounterfactualExecutor()
    tree = _sample_tree()
    world = {"objects": [], "relations": []}
    tree_snap = copy.deepcopy(tree)
    world_snap = copy.deepcopy(world)
    interv = ReplayIntervention(
        kind=INT_REPLACE_BEHAVIOR,
        subject="action: MISSING(x)",
        replacement_behavior="B",
        binding={"p": "x"},
    )
    result = ex.execute(
        CounterfactualReplayRequest(
            cause_id="c",
            intervention=interv,
            original_bt=tree,
            initial_state=world,
            metadata={
                "original_bt_source": "experiment_skeleton",
                "initial_state_source": "experiment_fixture",
                "original_mission_outcome": "FAILURE",
                "fault_config": {},
            },
        )
    )
    assert tree == tree_snap
    assert world == world_snap
    assert result.intervention_applied is False or "ambiguous" in " ".join(result.limitations)
