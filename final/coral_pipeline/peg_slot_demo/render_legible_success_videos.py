#!/usr/bin/env python3
"""Re-render legible success videos for Fault #1, #3, and #5 surgical only.

Camera: single framing that keeps the arm and ~12 cm slot spacing resolvable.
Sampling: every tick at 8 fps (smooth motion, not a blink).
Insert: honest kinematic teleport — hold clear before/after frames; no blend.
"""

from __future__ import annotations

import json
import math
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from peg_slot_demo.stage_fault1_repair_pybullet import (
    execute_repaired_on_pybullet,
    stitch_frames_to_mp4,
)

ROOT = Path(__file__).resolve().parent / "captures"

# Compromise framing: closer than 1.35 m (was ~39 px / 0.12 m), still shows arm.
LEGIBLE_CAMERA = {
    "distance": 0.82,
    "yaw": 52,
    "pitch": -40,
    "target": [0.42, 0.0, 0.26],
    "fov": 52,
}

FPS = 8
INSERT_HOLD = 6  # 6/8 ≈ 0.75 s pause on before and after
FINAL_HOLD = 10  # 10/8 = 1.25 s on completed state


def free_port() -> None:
    subprocess.run(["fuser", "-k", "12000/tcp"], check=False, capture_output=True)
    time.sleep(2.0)


def ffprobe(path: Path) -> Dict[str, Any]:
    r = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-count_packets",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=nb_read_packets,r_frame_rate:format=duration,size",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
    )
    payload = json.loads(r.stdout or "{}")
    st = (payload.get("streams") or [{}])[0]
    fmt = payload.get("format") or {}
    n = st.get("nb_read_packets")
    return {
        "duration_sec": float(fmt["duration"]) if fmt.get("duration") else None,
        "size_bytes": int(fmt["size"]) if fmt.get("size") else path.stat().st_size,
        "nb_read_packets": int(n) if n not in (None, "N/A") else None,
        "r_frame_rate": st.get("r_frame_rate"),
    }


def pixel_sep_estimate() -> Dict[str, Any]:
    """Predict slot_red–slot_blue pixel separation under LEGIBLE_CAMERA."""
    try:
        import numpy as np
        import pybullet as p
    except ImportError:
        return {"error": "pybullet unavailable for estimate"}
    W, H = 640, 480
    cid = p.connect(p.DIRECT)
    view = p.computeViewMatrixFromYawPitchRoll(
        cameraTargetPosition=LEGIBLE_CAMERA["target"],
        distance=float(LEGIBLE_CAMERA["distance"]),
        yaw=float(LEGIBLE_CAMERA["yaw"]),
        pitch=float(LEGIBLE_CAMERA["pitch"]),
        roll=0,
        upAxisIndex=2,
    )
    proj = p.computeProjectionMatrixFOV(
        fov=float(LEGIBLE_CAMERA["fov"]), aspect=1.0, nearVal=0.05, farVal=3.0
    )

    def to_px(pos):
        V = np.array(view, dtype=float).reshape(4, 4, order="F")
        P = np.array(proj, dtype=float).reshape(4, 4, order="F")
        clip = P @ V @ np.array([pos[0], pos[1], pos[2], 1.0])
        ndc = clip[:3] / clip[3]
        return (ndc[0] * 0.5 + 0.5) * W, (1.0 - (ndc[1] * 0.5 + 0.5)) * H

    a = to_px([0.45, -0.12, 0.28])
    b = to_px([0.45, 0.0, 0.28])
    c = to_px([0.45, 0.12, 0.28])
    p.disconnect(cid)
    return {
        "slot_red_px": [round(a[0], 1), round(a[1], 1)],
        "slot_blue_px": [round(b[0], 1), round(b[1], 1)],
        "slot_green_px": [round(c[0], 1), round(c[1], 1)],
        "red_blue_px": round(math.dist(a, b), 1),
        "blue_green_px": round(math.dist(b, c), 1),
        "camera": LEGIBLE_CAMERA,
    }


def apply_camera(config: Dict[str, Any]) -> Dict[str, Any]:
    cfg = json.loads(json.dumps(config))
    cfg["camera"] = dict(LEGIBLE_CAMERA)
    motion = dict(cfg.get("motion") or {})
    # Keep real scripted motion; denser RGB sampling via capture_stride.
    motion.setdefault("fps", 40)
    motion.setdefault("arm_seconds", 0.6)
    motion.setdefault("gripper_seconds", 0.25)
    motion["capture_stride"] = 2
    cfg["motion"] = motion
    return cfg


def build_hold_map(pb: Mapping[str, Any]) -> Dict[int, int]:
    holds: Dict[int, int] = {}
    for item in pb.get("insert_hold_indices") or []:
        before = item.get("before_index")
        after = item.get("after_index")
        if isinstance(before, int) and before >= 0:
            holds[before] = max(holds.get(before, 1), INSERT_HOLD)
        if isinstance(after, int) and after >= 0:
            holds[after] = max(holds.get(after, 1), INSERT_HOLD)
    return holds


def run_one(
    *,
    label: str,
    capture: Path,
    tree_path: Path,
    world_path: Path,
    config_path: Path,
    frames_subdir: str,
    out_mp4_name: str,
) -> Dict[str, Any]:
    free_port()
    tree = json.loads(tree_path.read_text())
    world = json.loads(world_path.read_text())
    config = apply_camera(json.loads(config_path.read_text()))
    frames_dir = capture / frames_subdir
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True)
    print(f"\n=== {label} ===", flush=True)
    pb = execute_repaired_on_pybullet(
        tree,
        world,
        config,
        frames_dir=frames_dir,
        timeout_sec=120.0,
        frame_every_n_ticks=1,
    )
    holds = build_hold_map(pb)
    out_mp4 = capture / out_mp4_name
    video = stitch_frames_to_mp4(
        pb.get("frame_paths") or [],
        out_mp4,
        hold_final_repeats=FINAL_HOLD,
        framerate=FPS,
        hold_index_repeats=holds,
    )
    # Also publish under the familiar *_readable.mp4 name.
    readable_name = out_mp4_name.replace("_legible.mp4", "_readable.mp4")
    if readable_name != out_mp4_name and out_mp4.is_file():
        readable_path = capture / readable_name
        shutil.copy2(out_mp4, readable_path)
    # Count stitched frames from frame_seq
    seq = out_mp4.parent / "frame_seq"
    n_stitched = len(list(seq.glob("f_*.png"))) if seq.is_dir() else None
    probe = ffprobe(out_mp4) if out_mp4.is_file() else {}
    n_src = len(pb.get("frame_paths") or [])
    insert_events = [
        e
        for e in (pb.get("event_log") or [])
        if isinstance(e, dict) and e.get("event") == "insert"
    ]
    n_place_holds = len(pb.get("insert_hold_indices") or [])
    meta = {
        "label": label,
        "video": str(out_mp4.resolve()) if out_mp4.is_file() else video,
        "video_readable_alias": str((capture / readable_name).resolve())
        if readable_name != out_mp4_name
        else None,
        "capture": str(capture),
        "n_source_frames": n_src,
        "n_stitched_frames": n_stitched,
        "fps": FPS,
        "duration_sec": probe.get("duration_sec"),
        "ffprobe": probe,
        "tick_count": pb.get("tick_count"),
        "kios_result": (pb.get("kios_tree_result") or {}).get("result"),
        "goal_pairs_satisfied": pb.get("goal_pairs_satisfied"),
        "error": pb.get("error"),
        "camera": LEGIBLE_CAMERA,
        "frame_every_n_ticks": 1,
        "motion_capture_stride": (config.get("motion") or {}).get("capture_stride"),
        "insert_presentation": pb.get("insert_presentation"),
        "insert_events": insert_events,
        "insert_hold_indices": pb.get("insert_hold_indices"),
        "n_insert_place_holds": n_place_holds,
        "hold_index_repeats": holds,
        "insert_hold_frames_each": INSERT_HOLD,
        "final_hold_frames": FINAL_HOLD,
        "insert_is_kinematic_teleport": True,
        "insert_interpolated": False,
        "frame_tags": pb.get("frame_tags"),
    }
    (capture / f"{out_mp4_name}.legible_meta.json").write_text(
        json.dumps(meta, indent=2) + "\n"
    )
    print(
        f"  ticks={meta['tick_count']} src_frames={n_src} stitched={n_stitched} "
        f"fps={FPS} dur={meta['duration_sec']} inserts={len(insert_events)} "
        f"holds={holds} video={out_mp4.name}",
        flush=True,
    )
    free_port()
    return meta


def main() -> None:
    estimate = pixel_sep_estimate()
    print("Predicted slot pixel separation under legible camera:", estimate)

    results: List[Dict[str, Any]] = []

    c1 = ROOT / "fault1_repair_pybullet_automated_2026-09-15_043042Z"
    results.append(
        run_one(
            label="fault1_success_legible",
            capture=c1,
            tree_path=c1 / "04_repaired_tree.json",
            world_path=c1 / "00_initial_world.json",
            config_path=c1 / "06_pybullet_config.json",
            frames_subdir="07_frames_legible",
            out_mp4_name="08_pybullet_run_legible.mp4",
        )
    )

    c3 = ROOT / "fault3_repair_pybullet_2026-09-15_043315Z"
    results.append(
        run_one(
            label="fault3_success_legible",
            capture=c3,
            tree_path=c3 / "04_repaired_tree.json",
            world_path=c3 / "00_initial_world.json",
            config_path=c3 / "06_pybullet_config.json",
            frames_subdir="07_frames_legible",
            out_mp4_name="08_pybullet_run_legible.mp4",
        )
    )

    c5 = ROOT / "fault5_repair_pybullet_2026-09-15_043545Z"
    cfg = json.loads((c5 / "06_pybullet_config_base.json").read_text())
    cfg["initial_tool"] = "clampgripper"
    surg_cfg = c5 / "06_pybullet_config_surgical_legible.json"
    surg_cfg.write_text(json.dumps(cfg, indent=2) + "\n")
    results.append(
        run_one(
            label="fault5_surgical_legible",
            capture=c5,
            tree_path=c5 / "04b_btrace_faithful_tree.json",
            world_path=c5 / "04b_btrace_faithful_world.json",
            config_path=surg_cfg,
            frames_subdir="07_frames_surgical_legible",
            out_mp4_name="08b_pybullet_surgical_run_legible.mp4",
        )
    )

    summary = {
        "camera": LEGIBLE_CAMERA,
        "predicted_pixel_separation": estimate,
        "fps": FPS,
        "insert_hold_frames": INSERT_HOLD,
        "final_hold_frames": FINAL_HOLD,
        "insert_policy": (
            "Kinematic single-tick teleport confirmed; videos hold discrete "
            "before/after frames — no interpolated insert motion."
        ),
        "results": results,
    }
    out = ROOT / "legible_success_videos_summary.json"
    out.write_text(json.dumps(summary, indent=2) + "\n")
    print("\n=== SUMMARY ===")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
