"""
Stage 6 — execute the repaired tree, ROS2 port. Closes the loop.

Stage 5 (stage5_apply_repair.py) needs no ROS2 port — pure Python /
py_trees tree construction. This file imports it unchanged and only
re-implements the execution loop in rclpy.

Same design principle as the ROS1 version: re-derive the repaired tree
fresh from Stage 5's real functions rather than reconstructing one
from saved JSON, and assert the diagnosed node is genuinely absent
before ever touching the robot.

No HOSTNAME / HERO_HOSTNAME guard: this UGV uses flat /cmd_vel.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import py_trees
import rclpy

_DEMO = Path(__file__).resolve().parent
if str(_DEMO) not in sys.path:
    sys.path.insert(0, str(_DEMO))

from stage1_hero_clean_sequence import (  # noqa: E402
    EFFECT_AFTER_FIRST_TURN,
    EFFECT_AFTER_SECOND_TURN,
    EFFECT_LEG1_DONE,
    EFFECT_LEG2_DONE,
    TOPIC_NAME,
)
from stage5_apply_repair import (  # noqa: E402
    DIAGNOSIS_PATH,
    apply_remove_node_repair,
    load_remove_hint,
)

CAPTURES_DIR = _DEMO / "captures"
OUTCOME_PATH = CAPTURES_DIR / "hero_stage6_repaired_outcome.json"

EXPECTED_CHILDREN = [
    "move_straight_1",
    "turn_right_1",
    "turn_right_2",
    "move_straight_2",
]


def build_repaired_for_execution(
    *,
    diagnosis_path: Path = DIAGNOSIS_PATH,
    shared_state: Optional[Dict[str, Any]] = None,
) -> Tuple[Any, Dict[str, Any], Dict[str, Any]]:
    """
    Fresh rebuild via Stage 5 APIs (not from hero_stage5_repaired_tree.json).

    Returns (root, shared_state, hint).
    """
    hint = load_remove_hint(diagnosis_path)
    if shared_state is None:
        shared_state = {}
    root = apply_remove_node_repair(hint, shared_state)
    child_names = [c.name for c in root.children]
    if hint["subject"] in child_names:
        raise RuntimeError(
            "Repaired tree still contains the diagnosed node — Stage 5 "
            "removal did not apply. Do not run this on hardware."
        )
    return root, shared_state, hint


def run_repaired_offline(
    root: Any,
    *,
    max_ticks: int = 200,
) -> str:
    """Tick until terminal without rclpy (unit tests)."""
    for _ in range(max_ticks):
        root.tick_once()
        if root.status in (
            py_trees.common.Status.SUCCESS,
            py_trees.common.Status.FAILURE,
        ):
            break
    return root.status.name


def write_outcome(
    *,
    hint: Dict[str, Any],
    final_status: str,
    shared_state: Dict[str, Any],
    child_names: list,
    path: Path = OUTCOME_PATH,
) -> Dict[str, Any]:
    outcome = {
        "removed_node": hint["subject"],
        "intervention_kind": hint.get("intervention_kind"),
        "child_names": list(child_names),
        "final_status": final_status,
        "shared_state_after_run": dict(shared_state),
        "expected_success": final_status == "SUCCESS",
        "effects_present": {
            EFFECT_LEG1_DONE: bool(shared_state.get(EFFECT_LEG1_DONE)),
            EFFECT_AFTER_FIRST_TURN: bool(
                shared_state.get(EFFECT_AFTER_FIRST_TURN)
            ),
            EFFECT_AFTER_SECOND_TURN: bool(
                shared_state.get(EFFECT_AFTER_SECOND_TURN)
            ),
            EFFECT_LEG2_DONE: bool(shared_state.get(EFFECT_LEG2_DONE)),
        },
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(outcome, indent=2), encoding="utf-8")
    return outcome


def main() -> None:
    root, shared_state, hint = build_repaired_for_execution()
    child_names = [c.name for c in root.children]
    print(f"Stage 6: executing repair for {hint['subject']!r} on hardware.")
    print(f"Repaired tree children, in run order: {child_names}")

    rclpy.init()
    node = rclpy.create_node("btcause_hero_demo_stage6_repaired")
    root.setup_with_descendants(node=node)

    print(f"\nRunning REPAIRED sequence, topic: {TOPIC_NAME}")
    while rclpy.ok():
        root.tick_once()
        status = root.status
        print(f"  tick -> {status}")
        if status in (
            py_trees.common.Status.SUCCESS,
            py_trees.common.Status.FAILURE,
        ):
            break
        time.sleep(0.1)

    final = root.status.name
    print(f"\nRepaired run finished with status: {final}")
    outcome = write_outcome(
        hint=hint,
        final_status=final,
        shared_state=shared_state,
        child_names=child_names,
    )

    if final == "SUCCESS":
        print("\n=== FULL LOOP CLOSED ===")
        print(
            "Real robot → real failure → real diagnosis → real repair → real success."
        )
    else:
        print(
            "\nRepaired run did NOT succeed. Do not report a closed loop — "
            "investigate before claiming success."
        )
    print(f"Saved outcome to {OUTCOME_PATH}")
    print(f"effects_present: {outcome['effects_present']}")

    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
