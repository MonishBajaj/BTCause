"""
Stage 2 — faulty sequence, ROS2 port. Same fault design as before
(the redundant heading_confirmed precondition before the final
move_straight), reusing Stage 1's ROS2-ported leaf actions.

Locked decision (Stage 0, this conversation): Option B — the robot
completes move_straight_1, turn_right_1, turn_right_2 cleanly, then
stops here. This is deliberately NOT the first action, so the faulty
run shows real, visible progress before stopping.

Contract for this node lives in contracts.stage2_instance_contracts().
No Stage 1 or Stage 2 contract provides/writes "heading_confirmed" —
that absence is the causal gap BTCause is meant to find.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import py_trees
import rclpy

# Script directory on path so `python path/to/stage2_....py` can import Stage 1.
_DEMO_DIR = Path(__file__).resolve().parent
if str(_DEMO_DIR) not in sys.path:
    sys.path.insert(0, str(_DEMO_DIR))

from stage1_hero_clean_sequence import (  # noqa: E402
    EFFECT_AFTER_FIRST_TURN,
    EFFECT_AFTER_SECOND_TURN,
    EFFECT_LEG1_DONE,
    EFFECT_LEG2_DONE,
    TOPIC_NAME,
    make_move_straight,
    make_turn_right,
)

HEADING_CONFIRMED_KEY = "heading_confirmed"
HEADING_CHECK_NAME = "heading_check"

ChildSpec = Tuple[str, Callable[[], Any]]


class HeadingConfirmedCondition(py_trees.behaviour.Behaviour):
    """
    The injected fault. Checks a shared dict for 'heading_confirmed'
    and fails if it's missing or false. Nothing in this demo ever sets
    this key — the check is real, but what it's checking for was never
    going to be produced by anything upstream. "Condition" is in the
    class name deliberately, so BTRACE's classify_node (substring match
    on class name) labels this a Condition node, not an Action.

    Pure py_trees — no ROS dependency; unchanged from the ROS1 version.
    """

    def __init__(self, name, shared_state: dict):
        super().__init__(name)
        self.shared_state = shared_state

    def update(self):
        if self.shared_state.get(HEADING_CONFIRMED_KEY, False):
            return py_trees.common.Status.SUCCESS
        self.feedback_message = (
            "heading_confirmed not set — nothing upstream establishes it"
        )
        return py_trees.common.Status.FAILURE


def faulty_child_specs(shared_state: dict) -> List[ChildSpec]:
    """
    Single source of truth for the Stage-2 faulty sequence children.

    Stage 5 (and any later repair/replay path) MUST import this rather than
    re-listing the five nodes by hand — a duplicated list already diverged
    once in a draft by omitting ``effect_key`` on the motion leaves.
    """
    return [
        (
            "move_straight_1",
            lambda: make_move_straight(
                "move_straight_1", shared_state, EFFECT_LEG1_DONE
            ),
        ),
        (
            "turn_right_1",
            lambda: make_turn_right(
                "turn_right_1", shared_state, EFFECT_AFTER_FIRST_TURN
            ),
        ),
        (
            "turn_right_2",
            lambda: make_turn_right(
                "turn_right_2", shared_state, EFFECT_AFTER_SECOND_TURN
            ),
        ),
        (
            HEADING_CHECK_NAME,
            lambda: HeadingConfirmedCondition(HEADING_CHECK_NAME, shared_state),
        ),
        (
            "move_straight_2",
            lambda: make_move_straight(
                "move_straight_2", shared_state, EFFECT_LEG2_DONE
            ),
        ),
    ]


def build_faulty_tree(shared_state: dict):
    """
    Same L-shape as Stage 1, with one node inserted immediately before
    the final move_straight: straight, right, right, [FAULT], straight.

    Upstream leaves write their declared effect keys into ``shared_state``
    on SUCCESS so BTCause sees real progress before the fault.
    """
    root = py_trees.composites.Sequence(
        name="hero_demo_sequence_faulty", memory=True
    )
    root.add_children([factory() for _name, factory in faulty_child_specs(shared_state)])
    return root


def build_tree(shared_state: Optional[Dict[str, Any]] = None):
    """Alias used by offline tests / future capture adapters."""
    if shared_state is None:
        shared_state = {}
    return build_faulty_tree(shared_state)


def main():
    rclpy.init()
    node = rclpy.create_node("btcause_hero_demo_faulty")

    shared_state: Dict[str, Any] = {}  # intentionally never sets heading_confirmed
    tree = build_faulty_tree(shared_state)
    tree.setup_with_descendants(node=node)

    print(f"Running FAULTY sequence, topic: {TOPIC_NAME}")
    print(
        "Expected: straight, right, right all succeed, then heading_check fails."
    )

    while rclpy.ok():
        tree.tick_once()
        status = tree.status
        print(f"  tick -> {status}")
        if status in (
            py_trees.common.Status.SUCCESS,
            py_trees.common.Status.FAILURE,
        ):
            break
        time.sleep(0.1)

    print(f"Sequence finished with status: {tree.status}")
    print(f"shared_state after run: {shared_state}")
    if tree.status == py_trees.common.Status.FAILURE:
        print(
            "Confirmed: stopped at heading_check, as designed. "
            "Tick records from this run are what feed BTCause next."
        )

    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
