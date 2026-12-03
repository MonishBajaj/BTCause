#!/usr/bin/env python3
"""
Run unmodified Stage-1 clean sequence against the kinematic dry-run plant.

Starts the dry-run ROS2 node in a child process, then drives the Stage-1
tree via its **public API only** (``build_tree``, ``TOPIC_NAME``) — the
Stage-1 source file is not modified. Waits for the pass/fail JSON artifact.

Usage (ROS2 sourced)::

    python3 run_stage1_against_dry_run.py
    python3 run_stage1_against_dry_run.py --gui
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict

_DEMO = Path(__file__).resolve().parent
if str(_DEMO) not in sys.path:
    sys.path.insert(0, str(_DEMO))

from kinematic_dry_run_node import DEFAULT_OUT  # noqa: E402

STAGE1 = _DEMO / "stage1_hero_clean_sequence.py"
DRY_RUN = _DEMO / "kinematic_dry_run_node.py"


def setup_stage1_tree(root, ros_node) -> None:
    """Call Stage-1 leaf ``setup(node=…)`` across py_trees versions.

    Newer py_trees forwards ``setup_with_descendants(**kwargs)``; the version
    on this machine only calls ``setup()`` with no kwargs. Either way Stage-1
    source stays untouched.
    """
    try:
        root.setup_with_descendants(node=ros_node)
        # If kwargs were ignored, pubs would still be None — detect and retry.
        needs_retry = any(
            getattr(beh, "pub", "missing") is None
            for beh in root.iterate()
            if hasattr(beh, "pub")
        )
        if not needs_retry:
            return
    except TypeError:
        pass
    root.setup_with_descendants()
    for beh in root.iterate():
        beh.setup(node=ros_node)


def _wait_for_artifact(
    path: Path, *, timeout_sec: float = 90.0
) -> Dict[str, Any]:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        if path.is_file():
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                time.sleep(0.1)
                continue
            if "passed" in payload and "final_pose" in payload:
                return payload
        time.sleep(0.1)
    raise TimeoutError(f"dry-run artifact not written: {path}")


def run_paired_capture_status(
    *,
    out_path: Path = DEFAULT_OUT,
    enable_gui: bool = False,
    idle_stop_sec: float = 1.0,
) -> Dict[str, Any]:
    """Stage-1 public API + dry-run plant; capture BT status and pose PASS/FAIL."""
    import py_trees
    import rclpy

    import stage1_hero_clean_sequence as stage1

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
        "stage1_clean",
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
    node = rclpy.create_node("btcause_hero_demo_dry_run_driver")
    shared_state: Dict[str, Any] = {}
    tree = stage1.build_tree(shared_state)
    setup_stage1_tree(tree, node)
    print(
        f"Running clean sequence against dry-run plant, topic: {stage1.TOPIC_NAME}",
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
            time.sleep(0.1)
        tree_status = tree.status.name
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()

    artifact = _wait_for_artifact(out_path, timeout_sec=45.0)
    try:
        plant.wait(timeout=20)
    except subprocess.TimeoutExpired:
        plant.kill()
        plant.wait(timeout=5)
    plant_log = plant.stdout.read() if plant.stdout else ""

    overall_pass = bool(artifact.get("passed")) and tree_status == "SUCCESS"
    summary = {
        "artifact": "hero_stage1_against_dry_run",
        "stage1_script": str(STAGE1),
        "stage1_unmodified": True,
        "stage1_api_used": [
            "TOPIC_NAME",
            "build_tree",
            "HeroCmdVelAction.setup(node=…)",
        ],
        "also_works_with": "python3 stage1_hero_clean_sequence.py (separate terminal)",
        "tree_status": tree_status,
        "shared_state_after_run": dict(shared_state),
        "dry_run_passed": bool(artifact.get("passed")),
        "overall_passed": overall_pass,
        "dry_run": artifact,
        "plant_returncode": plant.returncode,
        "plant_log_tail": "\n".join(plant_log.splitlines()[-40:]),
        "out_path": str(out_path),
    }
    summary_path = out_path.with_name("hero_stage1_dry_run_paired_summary.json")
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                k: summary[k]
                for k in (
                    "tree_status",
                    "dry_run_passed",
                    "overall_passed",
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
        "--gui",
        action="store_true",
        help="Show Pygame window in the plant process",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help="Dry-run JSON artifact path",
    )
    args = parser.parse_args(argv)
    summary = run_paired_capture_status(
        out_path=args.out, enable_gui=args.gui
    )
    return 0 if summary.get("overall_passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
