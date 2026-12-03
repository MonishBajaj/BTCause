#!/usr/bin/env python3
"""
Run the 3-checkpoint patrol (clean or faulty) against the kinematic dry-run.

Starts ``kinematic_dry_run_node.py`` in a child process, then ticks the
patrol tree via its public ``build_tree`` API. Scores labeled checkpoints
A/B/C from the plant artifact (mm-level closest-approach errors).

Usage (ROS2 sourced)::

    python3 run_patrol_against_dry_run.py --variant clean
    python3 run_patrol_against_dry_run.py --variant faulty
    python3 run_patrol_against_dry_run.py --variant both
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, Optional

_DEMO = Path(__file__).resolve().parent
if str(_DEMO) not in sys.path:
    sys.path.insert(0, str(_DEMO))

from kinematic_dry_run_node import (  # noqa: E402
    DEFAULT_PATROL_CLEAN_OUT,
    DEFAULT_PATROL_FAULTY_OUT,
)
from run_stage1_against_dry_run import (  # noqa: E402
    _wait_for_artifact,
    setup_stage1_tree,
)

DRY_RUN = _DEMO / "kinematic_dry_run_node.py"

VARIANT_CFG = {
    "clean": {
        "task": "patrol_clean",
        "module": "stage_patrol_clean",
        "out": DEFAULT_PATROL_CLEAN_OUT,
        "expected_tree_status": "SUCCESS",
        "summary_name": "hero_patrol_clean_dry_run_paired_summary.json",
    },
    "faulty": {
        "task": "patrol_faulty",
        "module": "stage_patrol_faulty",
        "out": DEFAULT_PATROL_FAULTY_OUT,
        "expected_tree_status": "FAILURE",
        "summary_name": "hero_patrol_faulty_dry_run_paired_summary.json",
    },
}


def run_patrol_paired(
    *,
    variant: str,
    out_path: Optional[Path] = None,
    enable_gui: bool = False,
    idle_stop_sec: float = 1.0,
) -> Dict[str, Any]:
    if variant not in VARIANT_CFG:
        raise ValueError(f"unknown variant {variant!r}")
    cfg = VARIANT_CFG[variant]
    out_path = Path(out_path) if out_path is not None else Path(cfg["out"])

    import py_trees
    import rclpy

    stage = __import__(cfg["module"])

    if out_path.exists():
        out_path.unlink()

    env = os.environ.copy()
    if not enable_gui:
        env.setdefault("SDL_VIDEODRIVER", "dummy")
        env.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

    cmd = [
        sys.executable,
        str(DRY_RUN),
        "--task",
        cfg["task"],
        "--out",
        str(out_path),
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
    node = rclpy.create_node(f"btcause_patrol_{variant}_dry_run_driver")
    shared_state: Dict[str, Any] = {}
    tree = stage.build_tree(shared_state)
    setup_stage1_tree(tree, node)
    print(
        f"Running patrol ({variant}) against dry-run plant, "
        f"topic: {getattr(stage, 'TOPIC_NAME', '/cmd_vel')}",
        flush=True,
    )
    try:
        while rclpy.ok():
            tree.tick_once()
            status = tree.status
            print(f"  tick -> {status}", flush=True)
            if status in (
                py_trees.common.Status.SUCCESS,
                py_trees.common.Status.FAILURE,
            ):
                break
            # Tighter than Stage-1's 0.1 s so timed Twist segments
            # overshoot less (keeps checkpoint error in the mm range).
            time.sleep(0.02)
        tree_status = tree.status.name
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()

    artifact = _wait_for_artifact(out_path, timeout_sec=60.0)
    try:
        plant.wait(timeout=20)
    except subprocess.TimeoutExpired:
        plant.kill()
        plant.wait(timeout=5)
    plant_log = plant.stdout.read() if plant.stdout else ""

    expected_status = cfg["expected_tree_status"]
    overall_pass = (
        bool(artifact.get("passed")) and tree_status == expected_status
    )
    summary = {
        "artifact": f"hero_patrol_{variant}_against_dry_run",
        "variant": variant,
        "patrol_module": cfg["module"],
        "dry_run_task": cfg["task"],
        "tree_status": tree_status,
        "expected_tree_status": expected_status,
        "shared_state_after_run": dict(shared_state),
        "dry_run_passed": bool(artifact.get("passed")),
        "overall_passed": overall_pass,
        "checkpoint_errors_m": artifact.get("checkpoint_errors_m"),
        "checkpoint_reached": artifact.get("checkpoint_reached"),
        "final_pose": artifact.get("final_pose"),
        "position_error_m": artifact.get("position_error_m"),
        "heading_error_rad": artifact.get("heading_error_rad"),
        "dry_run": artifact,
        "plant_returncode": plant.returncode,
        "plant_log_tail": "\n".join(plant_log.splitlines()[-40:]),
        "out_path": str(out_path),
    }
    summary_path = out_path.with_name(cfg["summary_name"])
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                k: summary[k]
                for k in (
                    "variant",
                    "tree_status",
                    "dry_run_passed",
                    "overall_passed",
                    "checkpoint_reached",
                    "checkpoint_errors_m",
                    "position_error_m",
                    "out_path",
                )
            },
            indent=2,
        ),
        flush=True,
    )
    return summary


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--variant",
        choices=["clean", "faulty", "both"],
        default="both",
        help="Which patrol tree to pair with the dry-run plant",
    )
    parser.add_argument(
        "--gui",
        action="store_true",
        help="Show Pygame window in the plant process",
    )
    args = parser.parse_args(argv)

    variants = ["clean", "faulty"] if args.variant == "both" else [args.variant]
    results = []
    for variant in variants:
        results.append(
            run_patrol_paired(variant=variant, enable_gui=args.gui)
        )
    return 0 if all(r.get("overall_passed") for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
