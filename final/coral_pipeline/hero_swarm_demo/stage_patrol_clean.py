#!/usr/bin/env python3
"""
Clean 3-checkpoint patrol — open-loop timed Twists (no closed-loop nav).

Sequence: move→A, turn right 90°, move→B, turn right 90°, move→C.
Speeds/durations live in ``patrol_task.py`` (shared with the dry-run config).
"""

from __future__ import annotations

import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional

import py_trees
import rclpy

_DEMO = Path(__file__).resolve().parent
if str(_DEMO) not in sys.path:
    sys.path.insert(0, str(_DEMO))

from patrol_task import (  # noqa: E402
    ANGULAR_SPEED,
    EFFECT_AT_A,
    EFFECT_AT_B,
    EFFECT_AT_C,
    EFFECT_FACING_B,
    EFFECT_FACING_C,
    LEG_DURATION,
    LINEAR_SPEED,
    TURN_DURATION,
)
from stage1_hero_clean_sequence import TOPIC_NAME, HeroCmdVelAction  # noqa: E402


def make_leg(
    name: str,
    *,
    shared_state: Optional[Dict[str, Any]] = None,
    effect_key: Optional[str] = None,
) -> HeroCmdVelAction:
    return HeroCmdVelAction(
        name,
        linear_x=LINEAR_SPEED,
        angular_z=0.0,
        duration=LEG_DURATION,
        shared_state=shared_state,
        effect_key=effect_key,
    )


def make_turn_right_90(
    name: str,
    *,
    shared_state: Optional[Dict[str, Any]] = None,
    effect_key: Optional[str] = None,
) -> HeroCmdVelAction:
    return HeroCmdVelAction(
        name,
        linear_x=0.0,
        angular_z=-ANGULAR_SPEED,
        duration=TURN_DURATION,
        shared_state=shared_state,
        effect_key=effect_key,
    )


def build_tree(shared_state: Optional[Dict[str, Any]] = None):
    if shared_state is None:
        shared_state = {}
    root = py_trees.composites.Sequence(name="patrol_3checkpoint_clean", memory=True)
    root.add_children(
        [
            make_leg("move_to_A", shared_state=shared_state, effect_key=EFFECT_AT_A),
            make_turn_right_90(
                "turn_toward_B", shared_state=shared_state, effect_key=EFFECT_FACING_B
            ),
            make_leg("move_to_B", shared_state=shared_state, effect_key=EFFECT_AT_B),
            make_turn_right_90(
                "turn_toward_C", shared_state=shared_state, effect_key=EFFECT_FACING_C
            ),
            make_leg("move_to_C", shared_state=shared_state, effect_key=EFFECT_AT_C),
        ]
    )
    return root


def main() -> None:
    rclpy.init()
    node = rclpy.create_node("hero_patrol_3checkpoint_clean")
    shared_state: Dict[str, Any] = {}
    tree = build_tree(shared_state)
    try:
        tree.setup_with_descendants(node=node)
    except TypeError:
        tree.setup_with_descendants()
        for beh in tree.iterate():
            beh.setup(node=node)

    print(f"Running CLEAN 3-checkpoint patrol on {TOPIC_NAME}")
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
