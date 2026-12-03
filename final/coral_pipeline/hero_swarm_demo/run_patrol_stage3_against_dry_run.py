#!/usr/bin/env python3
"""
Capture faulty patrol tick records against the kinematic dry-run plant.

Starts ``kinematic_dry_run_node.py --task patrol_faulty``, then runs
``stage3_capture_patrol_faulty.capture_faulty_run`` so Stage 3 evidence is
real timed ticks without touching hardware.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

_DEMO = Path(__file__).resolve().parent
if str(_DEMO) not in sys.path:
    sys.path.insert(0, str(_DEMO))

from kinematic_dry_run_node import DEFAULT_PATROL_FAULTY_OUT  # noqa: E402
from stage3_capture_patrol_faulty import (  # noqa: E402
    STRUCTURE_MAP_PATH,
    TICK_RECORDS_PATH,
    capture_faulty_run,
    write_capture_artifacts,
)

DRY_RUN = _DEMO / "kinematic_dry_run_node.py"
CAPTURE_PLANT_OUT = (
    _DEMO / "captures" / "hero_patrol_stage3_capture_plant_result.json"
)


def main() -> int:
    import rclpy

    if CAPTURE_PLANT_OUT.exists():
        CAPTURE_PLANT_OUT.unlink()

    env = os.environ.copy()
    env.setdefault("SDL_VIDEODRIVER", "dummy")
    env.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

    plant = subprocess.Popen(
        [
            sys.executable,
            str(DRY_RUN),
            "--task",
            "patrol_faulty",
            "--out",
            str(CAPTURE_PLANT_OUT),
            "--no-gui",
        ],
        cwd=str(_DEMO),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    time.sleep(1.5)

    rclpy.init()
    node = rclpy.create_node("btcause_patrol_stage3_capture_driver")
    shared_state = {}
    try:
        tick_records, structure_map, root = capture_faulty_run(
            shared_state=shared_state, use_ros=True, ros_node=node, tick_hz=50.0
        )
        write_capture_artifacts(tick_records, structure_map)
        print(f"Run finished with status: {root.status}")
        print(f"shared_state: {shared_state}")
        print(f"Saved {len(tick_records)} ticks -> {TICK_RECORDS_PATH}")
        print(f"Saved structure map -> {STRUCTURE_MAP_PATH}")
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()

    try:
        plant.wait(timeout=25)
    except subprocess.TimeoutExpired:
        plant.kill()
        plant.wait(timeout=5)

    summary = {
        "tree_status": root.status.name,
        "shared_state": shared_state,
        "n_ticks": len(tick_records),
        "tick_records_path": str(TICK_RECORDS_PATH),
        "structure_map_path": str(STRUCTURE_MAP_PATH),
        "plant_returncode": plant.returncode,
    }
    summary_path = _DEMO / "captures" / "hero_patrol_stage3_capture_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0 if root.status.name == "FAILURE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
