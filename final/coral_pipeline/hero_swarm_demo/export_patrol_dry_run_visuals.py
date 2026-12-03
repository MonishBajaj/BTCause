#!/usr/bin/env python3
"""
Export Pygame visuals for clean + faulty 3-checkpoint patrol dry-runs.

Runs each variant against the kinematic plant with frame recording, then
stitches PNG frames into MP4 + GIF and keeps a labeled final-state snapshot
(expected A/B/C marked; trail shows reach-C vs stop-before-C).

Usage (ROS2 sourced)::

    python3 export_patrol_dry_run_visuals.py
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

_DEMO = Path(__file__).resolve().parent
if str(_DEMO) not in sys.path:
    sys.path.insert(0, str(_DEMO))

from run_patrol_against_dry_run import VARIANT_CFG  # noqa: E402
from run_stage1_against_dry_run import (  # noqa: E402
    _wait_for_artifact,
    setup_stage1_tree,
)

DRY_RUN = _DEMO / "kinematic_dry_run_node.py"
VIS_ROOT = _DEMO / "captures" / "patrol_dry_run_visuals"


def _stitch(frames_dir: Path, stem: Path, *, fps: int = 20) -> Dict[str, str]:
    frames = sorted(frames_dir.glob("frame_*.png"))
    out: Dict[str, str] = {}
    if not frames:
        return out
    mp4 = stem.with_suffix(".mp4")
    gif = stem.with_suffix(".gif")
    pattern = str(frames_dir / "frame_%05d.png")
    # MP4 (easy scrubbing, same spirit as peg/slot videos)
    cmd_mp4 = [
        "ffmpeg",
        "-y",
        "-framerate",
        str(fps),
        "-i",
        pattern,
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(mp4),
    ]
    subprocess.run(cmd_mp4, check=True, capture_output=True)
    out["mp4"] = str(mp4)
    # GIF (quick glance in chat / file browsers)
    cmd_gif = [
        "ffmpeg",
        "-y",
        "-framerate",
        str(fps),
        "-i",
        pattern,
        "-vf",
        "fps=12,scale=540:-1:flags=lanczos",
        "-loop",
        "0",
        str(gif),
    ]
    subprocess.run(cmd_gif, check=True, capture_output=True)
    out["gif"] = str(gif)
    return out


def run_variant_with_visuals(variant: str) -> Dict[str, Any]:
    import py_trees
    import rclpy

    cfg = VARIANT_CFG[variant]
    stage = __import__(cfg["module"])

    out_dir = VIS_ROOT / variant
    frames_dir = out_dir / "frames"
    if out_dir.exists():
        shutil.rmtree(out_dir)
    frames_dir.mkdir(parents=True, exist_ok=True)

    json_out = out_dir / f"hero_patrol_{variant}_dry_run_result.json"
    final_png = out_dir / f"patrol_{variant}_final.png"
    stem = out_dir / f"patrol_{variant}_trail"

    env = os.environ.copy()
    env.setdefault("SDL_VIDEODRIVER", "dummy")
    env.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

    plant = subprocess.Popen(
        [
            sys.executable,
            str(DRY_RUN),
            "--task",
            cfg["task"],
            "--out",
            str(json_out),
            "--idle-stop-sec",
            "1.0",
            "--record-dir",
            str(frames_dir),
            "--final-png",
            str(final_png),
            # keep view alive for recording even under dummy SDL
        ],
        cwd=str(_DEMO),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    time.sleep(1.5)

    rclpy.init()
    node = rclpy.create_node(f"patrol_visuals_{variant}")
    shared: Dict[str, Any] = {}
    tree = stage.build_tree(shared)
    setup_stage1_tree(tree, node)
    print(f"[{variant}] ticking tree against recording dry-run…", flush=True)
    try:
        while rclpy.ok():
            tree.tick_once()
            if tree.status in (
                py_trees.common.Status.SUCCESS,
                py_trees.common.Status.FAILURE,
            ):
                break
            time.sleep(0.02)
        tree_status = tree.status.name
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()

    artifact = _wait_for_artifact(json_out, timeout_sec=60.0)
    try:
        plant.wait(timeout=25)
    except subprocess.TimeoutExpired:
        plant.kill()
        plant.wait(timeout=5)

    media = _stitch(frames_dir, stem, fps=20)
    n_frames = len(list(frames_dir.glob("frame_*.png")))
    summary = {
        "variant": variant,
        "tree_status": tree_status,
        "expected_tree_status": cfg["expected_tree_status"],
        "dry_run_passed": bool(artifact.get("passed")),
        "checkpoint_reached": artifact.get("checkpoint_reached"),
        "checkpoint_errors_m": artifact.get("checkpoint_errors_m"),
        "final_pose": artifact.get("final_pose"),
        "n_frames": n_frames,
        "final_png": str(final_png) if final_png.exists() else None,
        "mp4": media.get("mp4"),
        "gif": media.get("gif"),
        "json": str(json_out),
    }
    (out_dir / "visual_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2), flush=True)
    return summary


def main() -> int:
    VIS_ROOT.mkdir(parents=True, exist_ok=True)
    results: List[Dict[str, Any]] = []
    for variant in ("clean", "faulty"):
        results.append(run_variant_with_visuals(variant))
    index = {
        "artifact": "patrol_dry_run_visuals_index",
        "variants": results,
    }
    index_path = VIS_ROOT / "index.json"
    index_path.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    print(f"\nIndex: {index_path}")
    ok = all(
        r.get("final_png") and r.get("mp4") and Path(r["final_png"]).is_file()
        for r in results
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
