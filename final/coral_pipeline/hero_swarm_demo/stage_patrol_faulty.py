#!/usr/bin/env python3
"""
Faulty 3-checkpoint patrol — orphan precondition gates B→C.

Same motion as the clean patrol through checkpoint B, then an injected
``route_clear_check`` (nothing ever sets ``route_clear_B_to_C``) so the
tree never turns toward C or drives the final leg. Pattern matches
Stage-2 ``heading_check``.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import py_trees
import rclpy

_DEMO = Path(__file__).resolve().parent
if str(_DEMO) not in sys.path:
    sys.path.insert(0, str(_DEMO))

from patrol_task import (  # noqa: E402
    EFFECT_AT_A,
    EFFECT_AT_B,
    EFFECT_AT_C,
    EFFECT_FACING_B,
    EFFECT_FACING_C,
    ROUTE_CLEAR_BC_KEY,
    ROUTE_CLEAR_CHECK_NAME,
)
from stage1_hero_clean_sequence import TOPIC_NAME  # noqa: E402
from stage_patrol_clean import make_leg, make_turn_right_90  # noqa: E402

ChildSpec = Tuple[str, Callable[[], Any]]


class RouteClearCondition(py_trees.behaviour.Behaviour):
    """Orphan precondition: requires a key nothing upstream ever writes."""

    def __init__(self, name: str, shared_state: dict):
        super().__init__(name)
        self.shared_state = shared_state

    def update(self):
        if self.shared_state.get(ROUTE_CLEAR_BC_KEY, False):
            return py_trees.common.Status.SUCCESS
        self.feedback_message = (
            f"{ROUTE_CLEAR_BC_KEY} not set — nothing upstream establishes "
            "that the B→C corridor is clear"
        )
        return py_trees.common.Status.FAILURE


def faulty_child_specs(shared_state: dict) -> List[ChildSpec]:
    """
    Single source of truth for the faulty 3-checkpoint patrol children.

    Stage 5 (and any later repair/replay path) MUST import this rather than
    re-listing the six nodes by hand — same discipline as
    ``stage2_faulty_sequence.faulty_child_specs``.
    """
    return [
        (
            "move_to_A",
            lambda: make_leg(
                "move_to_A", shared_state=shared_state, effect_key=EFFECT_AT_A
            ),
        ),
        (
            "turn_toward_B",
            lambda: make_turn_right_90(
                "turn_toward_B",
                shared_state=shared_state,
                effect_key=EFFECT_FACING_B,
            ),
        ),
        (
            "move_to_B",
            lambda: make_leg(
                "move_to_B", shared_state=shared_state, effect_key=EFFECT_AT_B
            ),
        ),
        (
            ROUTE_CLEAR_CHECK_NAME,
            lambda: RouteClearCondition(ROUTE_CLEAR_CHECK_NAME, shared_state),
        ),
        (
            "turn_toward_C",
            lambda: make_turn_right_90(
                "turn_toward_C",
                shared_state=shared_state,
                effect_key=EFFECT_FACING_C,
            ),
        ),
        (
            "move_to_C",
            lambda: make_leg(
                "move_to_C", shared_state=shared_state, effect_key=EFFECT_AT_C
            ),
        ),
    ]


def build_faulty_tree(shared_state: dict):
    root = py_trees.composites.Sequence(
        name="patrol_3checkpoint_faulty", memory=True
    )
    root.add_children(
        [factory() for _name, factory in faulty_child_specs(shared_state)]
    )
    return root


def build_tree(shared_state: Optional[Dict[str, Any]] = None):
    if shared_state is None:
        shared_state = {}
    return build_faulty_tree(shared_state)


def main() -> None:
    rclpy.init()
    node = rclpy.create_node("hero_patrol_3checkpoint_faulty")
    shared_state: Dict[str, Any] = {}  # never sets route_clear_B_to_C
    tree = build_faulty_tree(shared_state)
    try:
        tree.setup_with_descendants(node=node)
    except TypeError:
        tree.setup_with_descendants()
        for beh in tree.iterate():
            beh.setup(node=node)

    print(f"Running FAULTY 3-checkpoint patrol on {TOPIC_NAME}")
    print("Expected: reach A and B, then route_clear_check fails (never C).")
    while rclpy.ok():
        tree.tick_once()
        status = tree.status
        print(f"  tick -> {status}")
        if status in (
            py_trees.common.Status.SUCCESS,
            py_trees.common.Status.FAILURE,
        ):
            break
        time.sleep(0.02)

    print(f"Sequence finished with status: {tree.status}")
    print(f"shared_state after run: {shared_state}")
    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
