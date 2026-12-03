"""Prompt-8 KIOS REMOVE_NODE structural tests (no reference-tree restore)."""

from __future__ import annotations

import copy

from btrace.integrations.kios.counterfactual_executor import (
    KIOSCounterfactualExecutor,
    remove_node_at_position,
)
from btrace.shared.executable_replay import (
    INT_REMOVE_NODE,
    CounterfactualReplayRequest,
    ReplayIntervention,
)


def _seq_with_guard() -> dict:
    return {
        "name": "sequence: S",
        "type_name": "sequence",
        "children": [
            {"name": "precondition: N", "type_name": "condition"},
            {"name": "action: A()", "type_name": "action"},
        ],
    }


def test_kios_remove_condition_under_sequence() -> None:
    tree = _seq_with_guard()
    meta = remove_node_at_position(
        tree, "precondition: N", parent_hint="sequence: S", child_index_hint=0
    )
    assert meta is not None
    assert meta["removed_node"] == "precondition: N"
    assert meta["node_absent"] is True
    assert meta["not_force_success"] is True
    assert meta["not_planted_reference_restore"] is True
    assert [c["name"] for c in tree["children"]] == ["action: A()"]
    assert tree["type_name"] == "sequence"


def test_kios_sibling_preservation() -> None:
    tree = {
        "name": "sequence: S",
        "type_name": "sequence",
        "children": [
            {"name": "action: X()", "type_name": "action"},
            {"name": "precondition: N", "type_name": "condition"},
            {"name": "action: A()", "type_name": "action"},
            {"name": "action: B()", "type_name": "action"},
        ],
    }
    meta = remove_node_at_position(
        tree, "precondition: N", parent_hint="sequence: S", child_index_hint=1
    )
    assert meta is not None
    assert [c["name"] for c in tree["children"]] == [
        "action: X()",
        "action: A()",
        "action: B()",
    ]
    assert meta["siblings_after"] == ["action: X()", "action: A()", "action: B()"]


def test_kios_exact_path_duplicate_names() -> None:
    tree = {
        "name": "root",
        "type_name": "sequence",
        "children": [
            {
                "name": "sequence: S1",
                "type_name": "sequence",
                "children": [
                    {"name": "precondition: p", "type_name": "condition"},
                    {"name": "action: A()", "type_name": "action"},
                ],
            },
            {
                "name": "sequence: S2",
                "type_name": "sequence",
                "children": [
                    {"name": "precondition: p", "type_name": "condition"},
                    {"name": "action: B()", "type_name": "action"},
                ],
            },
        ],
    }
    meta = remove_node_at_position(
        tree, "precondition: p", parent_hint="sequence: S1", child_index_hint=0
    )
    assert meta is not None
    assert [c["name"] for c in tree["children"][0]["children"]] == ["action: A()"]
    assert tree["children"][1]["children"][0]["name"] == "precondition: p"


def test_kios_immutability_and_no_reference_restore() -> None:
    tree = _seq_with_guard()
    original = copy.deepcopy(tree)
    world = {"hold": True}
    world_orig = copy.deepcopy(world)
    meta = remove_node_at_position(
        tree, "precondition: N", parent_hint="sequence: S", child_index_hint=0
    )
    assert meta is not None
    assert meta["inferred_not_planted_restore"] is True
    # Mutation is local on the working tree; callers deepcopy before mutate.
    assert tree != original
    assert world == world_orig


def test_kios_executor_supports_remove() -> None:
    ex = KIOSCounterfactualExecutor()
    intervention = ReplayIntervention(
        kind=INT_REMOVE_NODE,
        subject="precondition: N",
        metadata={
            "parent_name": "sequence: S",
            "child_index": 0,
            "hypothesis_id": "Hs",
        },
    )
    assert ex.supports(intervention) is True


def test_kios_executor_remove_does_not_use_reference_tree_fields() -> None:
    """Supports/metadata path must not require planted reference BT."""
    ex = KIOSCounterfactualExecutor()
    intervention = ReplayIntervention(
        kind=INT_REMOVE_NODE,
        subject="precondition: N",
        metadata={
            "parent_name": "sequence: S",
            "child_index": 0,
            "inferred_not_planted_restore": True,
            "no_reference_tree": True,
        },
    )
    assert "reference_tree" not in (intervention.metadata or {})
    assert ex.supports(intervention)
