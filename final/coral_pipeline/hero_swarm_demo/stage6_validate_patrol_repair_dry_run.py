#!/usr/bin/env python3
"""
Stage 6 (patrol) — validate the repaired tree on the kinematic dry-run plant.

Same rebuild discipline as ``stage6_execute_repaired.py`` (fresh Stage-5
``apply_remove_node_repair`` from the diagnosis hint), but executes against
the 2D unicycle dry-run — **not** real hardware — and scores checkpoints
A/B/C (must reach C after REMOVE_NODE of route_clear_check).

Do not proceed to hardware until this dry-run confirms SUCCESS + C reached.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import py_trees

_DEMO = Path(__file__).resolve().parent
if str(_DEMO) not in sys.path:
    sys.path.insert(0, str(_DEMO))

from kinematic_dry_run_node import DEFAULT_PATROL_CLEAN_OUT  # noqa: E402
from patrol_task import (  # noqa: E402
    EFFECT_AT_A,
    EFFECT_AT_B,
    EFFECT_AT_C,
    EFFECT_FACING_B,
    EFFECT_FACING_C,
    ROUTE_CLEAR_CHECK_NAME,
)
from run_stage1_against_dry_run import (  # noqa: E402
    _wait_for_artifact,
    setup_stage1_tree,
)
from stage1_hero_clean_sequence import TOPIC_NAME  # noqa: E402
from stage5_apply_patrol_repair import (  # noqa: E402
    DIAGNOSIS_PATH,
    apply_remove_node_repair,
    load_remove_hint,
)

CAPTURES_DIR = _DEMO / "captures"
DRY_RUN = _DEMO / "kinematic_dry_run_node.py"
OUTCOME_PATH = CAPTURES_DIR / "hero_patrol_stage6_dry_run_outcome.json"
REPAIRED_DRY_RUN_OUT = CAPTURES_DIR / "hero_patrol_repaired_dry_run_result.json"

EXPECTED_CHILDREN = [
    "move_to_A",
    "turn_toward_B",
    "move_to_B",
    "turn_toward_C",
    "move_to_C",
]


def build_repaired_for_execution(
    *,
    diagnosis_path: Path = DIAGNOSIS_PATH,
    shared_state: Optional[Dict[str, Any]] = None,
) -> Tuple[Any, Dict[str, Any], Dict[str, Any]]:
    hint = load_remove_hint(diagnosis_path)
    if shared_state is None:
        shared_state = {}
    root = apply_remove_node_repair(hint, shared_state)
    child_names = [c.name for c in root.children]
    if hint["subject"] in child_names:
        raise RuntimeError(
            "Repaired tree still contains the diagnosed node — Stage 5 "
            "removal did not apply. Do not run this on hardware or dry-run."
        )
    if ROUTE_CLEAR_CHECK_NAME in child_names:
        raise RuntimeError(
            f"{ROUTE_CLEAR_CHECK_NAME!r} still present after repair."
        )
    return root, shared_state, hint


def write_outcome(
    *,
    hint: Dict[str, Any],
    final_status: str,
    shared_state: Dict[str, Any],
    child_names: list,
    dry_run: Dict[str, Any],
    path: Path = OUTCOME_PATH,
) -> Dict[str, Any]:
    reached = dry_run.get("checkpoint_reached") or {}
    outcome = {
        "removed_node": hint["subject"],
        "intervention_kind": hint.get("intervention_kind"),
        "child_names": list(child_names),
        "expected_children": list(EXPECTED_CHILDREN),
        "tree_status": final_status,
        "shared_state_after_run": dict(shared_state),
        "effects_present": {
            EFFECT_AT_A: bool(shared_state.get(EFFECT_AT_A)),
            EFFECT_FACING_B: bool(shared_state.get(EFFECT_FACING_B)),
            EFFECT_AT_B: bool(shared_state.get(EFFECT_AT_B)),
            EFFECT_FACING_C: bool(shared_state.get(EFFECT_FACING_C)),
            EFFECT_AT_C: bool(shared_state.get(EFFECT_AT_C)),
        },
        "dry_run_passed": bool(dry_run.get("passed")),
        "checkpoint_reached": reached,
        "checkpoint_errors_m": dry_run.get("checkpoint_errors_m"),
        "position_error_m": dry_run.get("position_error_m"),
        "heading_error_rad": dry_run.get("heading_error_rad"),
        "final_pose": dry_run.get("final_pose"),
        "reached_checkpoint_C": bool(reached.get("checkpoint_C")),
        "overall_passed": (
            final_status == "SUCCESS"
            and bool(dry_run.get("passed"))
            and bool(reached.get("checkpoint_A"))
            and bool(reached.get("checkpoint_B"))
            and bool(reached.get("checkpoint_C"))
        ),
        "hardware": False,
        "note": (
            "Validated on kinematic dry-run only. Do not proceed to real "
            "hardware until overall_passed is true and reviewed."
        ),
        "dry_run_artifact": str(REPAIRED_DRY_RUN_OUT),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(outcome, indent=2), encoding="utf-8")
    return outcome


def run_repaired_against_dry_run(
    *,
    enable_gui: bool = False,
    idle_stop_sec: float = 1.0,
) -> Dict[str, Any]:
    import rclpy

    root, shared_state, hint = build_repaired_for_execution()
    child_names = [c.name for c in root.children]
    print(f"Stage 6 (patrol dry-run): repair for {hint['subject']!r}")
    print(f"Repaired children: {child_names}")
    if child_names != EXPECTED_CHILDREN:
        print(
            f"WARNING: child order {child_names} != expected {EXPECTED_CHILDREN}"
        )

    if REPAIRED_DRY_RUN_OUT.exists():
        REPAIRED_DRY_RUN_OUT.unlink()

    env = os.environ.copy()
    if not enable_gui:
        env.setdefault("SDL_VIDEODRIVER", "dummy")
        env.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

    cmd = [
        sys.executable,
        str(DRY_RUN),
        "--task",
        "patrol_clean",  # score A+B+C after repair
        "--out",
        str(REPAIRED_DRY_RUN_OUT),
        "--idle-stop-sec",
        str(idle_stop_sec),
    ]
    if not enable_gui:
        cmd.append("--no-gui")

    plant = subprocess.Popen(
        cmd,
        cwd=str(_DEMO),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    time.sleep(1.5)

    rclpy.init()
    node = rclpy.create_node("btcause_patrol_stage6_dry_run")
    setup_stage1_tree(root, node)
    print(f"Running REPAIRED patrol against dry-run, topic: {TOPIC_NAME}")
    try:
        while rclpy.ok():
            root.tick_once()
            status = root.status
            print(f"  tick -> {status}")
            if status in (
                py_trees.common.Status.SUCCESS,
                py_trees.common.Status.FAILURE,
            ):
                break
            time.sleep(0.02)
        final = root.status.name
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()

    artifact = _wait_for_artifact(REPAIRED_DRY_RUN_OUT, timeout_sec=60.0)
    try:
        plant.wait(timeout=20)
    except subprocess.TimeoutExpired:
        plant.kill()
        plant.wait(timeout=5)

    outcome = write_outcome(
        hint=hint,
        final_status=final,
        shared_state=shared_state,
        child_names=child_names,
        dry_run=artifact,
    )
    print(json.dumps(
        {
            k: outcome[k]
            for k in (
                "tree_status",
                "dry_run_passed",
                "checkpoint_reached",
                "checkpoint_errors_m",
                "position_error_m",
                "reached_checkpoint_C",
                "overall_passed",
            )
        },
        indent=2,
    ))
    print(f"Saved outcome to {OUTCOME_PATH}")
    return outcome


def main(argv=None) -> int:
    outcome = run_repaired_against_dry_run(enable_gui=False)
    if not outcome.get("overall_passed"):
        print(
            "\nRepaired dry-run did NOT confirm reach of checkpoint C. "
            "Do not proceed to hardware."
        )
        return 1
    print(
        "\n=== REPAIR VALIDATED ON DRY-RUN ===\n"
        "Tree SUCCESS, checkpoints A/B/C reached. Ready for human review "
        "before any real-hardware Stage 6."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
