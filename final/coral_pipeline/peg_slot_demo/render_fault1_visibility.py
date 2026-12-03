#!/usr/bin/env python3
"""One-fault visibility pass: clearer camera + higher-contrast peg/slot geometry.

Renders Fault #1 only for side-by-side comparison with the prior legible video.
"""

from __future__ import annotations

import json
import math
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Mapping

from peg_slot_demo.stage_fault1_repair_pybullet import (
    execute_repaired_on_pybullet,
    stitch_frames_to_mp4,
)

ROOT = Path(__file__).resolve().parent / "captures"

# Front-side three-quarter: full arm visible, gripper clearly *above* the mat
# (yaw 125 was the best of the static probes — not buried / not behind forearm).
VIS_CAMERA = {
    "distance": 1.2,
    "yaw": 125,
    "pitch": -25,
    "target": [0.50, 0.0, 0.30],
    "fov": 42,
    "width": 960,
    "height": 720,
}

FPS = 8
INSERT_HOLD = 8
FINAL_HOLD = 12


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


def apply_visibility_pass(config: Dict[str, Any]) -> Dict[str, Any]:
    cfg = json.loads(json.dumps(config))
    cfg["camera"] = dict(VIS_CAMERA)
    motion = dict(cfg.get("motion") or {})
    motion.setdefault("fps", 40)
    motion.setdefault("arm_seconds", 0.6)
    motion.setdefault("gripper_seconds", 0.25)
    motion["capture_stride"] = 2
    cfg["motion"] = motion

    # Larger parts + bright pegs on darker slots for seating readability.
    contrast = {
        "slot_red": {
            "radius": 0.022,
            "length": 0.07,
            "color": [0.45, 0.08, 0.08, 1.0],
        },
        "slot_blue": {
            "radius": 0.022,
            "length": 0.07,
            "color": [0.08, 0.15, 0.45, 1.0],
        },
        "slot_green": {
            "radius": 0.022,
            "length": 0.07,
            "color": [0.08, 0.35, 0.12, 1.0],
        },
        "peg_red": {
            "radius": 0.016,
            "length": 0.06,
            "color": [1.0, 0.45, 0.35, 1.0],
        },
        "peg_blue": {
            "radius": 0.016,
            "length": 0.06,
            "color": [0.45, 0.7, 1.0, 1.0],
        },
        "peg_green": {
            "radius": 0.016,
            "length": 0.06,
            "color": [0.45, 1.0, 0.5, 1.0],
        },
    }
    for item in cfg["objects"]:
        tweaks = contrast.get(item["name"])
        if not tweaks:
            continue
        geom = dict(item.get("geometry") or {})
        geom["radius"] = tweaks["radius"]
        geom["length"] = tweaks["length"]
        geom["color"] = tweaks["color"]
        item["geometry"] = geom
        # Lift pegs/slots a bit so the gripper has visible air above the mat.
        pose = list(item["pose"])
        pose[14] = float(pose[14]) + 0.025
        item["pose"] = pose

    # Compact mat under the row, low z — never a big slab the EE sinks into.
    names = {item["name"] for item in cfg["objects"]}
    table_spec = {
        "name": "work_table",
        "pose": [
            1,
            0,
            0,
            0,
            0,
            1,
            0,
            0,
            0,
            0,
            1,
            0,
            0.50,
            0.0,
            0.15,
            1,
        ],
        "mass": 0.0,
        "geometry": {
            "type": "box",
            "half_extents": [0.14, 0.20, 0.006],
            "color": [0.40, 0.48, 0.55, 1.0],
            "collision": False,
        },
    }
    if "work_table" in names:
        for item in cfg["objects"]:
            if item["name"] == "work_table":
                item.clear()
                item.update(table_spec)
                break
    else:
        cfg["objects"].append(table_spec)
    return cfg


def pixel_sep_estimate() -> Dict[str, Any]:
    try:
        import numpy as np
        import pybullet as p
    except ImportError:
        return {"error": "pybullet unavailable"}
    W = int(VIS_CAMERA.get("width", 960))
    H = int(VIS_CAMERA.get("height", 720))
    cid = p.connect(p.DIRECT)
    view = p.computeViewMatrixFromYawPitchRoll(
        cameraTargetPosition=VIS_CAMERA["target"],
        distance=float(VIS_CAMERA["distance"]),
        yaw=float(VIS_CAMERA["yaw"]),
        pitch=float(VIS_CAMERA["pitch"]),
        roll=0,
        upAxisIndex=2,
    )
    proj = p.computeProjectionMatrixFOV(
        fov=float(VIS_CAMERA["fov"]),
        aspect=W / float(H),
        nearVal=0.05,
        farVal=3.0,
    )

    def to_px(pos):
        V = np.array(view, dtype=float).reshape(4, 4, order="F")
        P = np.array(proj, dtype=float).reshape(4, 4, order="F")
        clip = P @ V @ np.array([pos[0], pos[1], pos[2], 1.0])
        ndc = clip[:3] / clip[3]
        return (ndc[0] * 0.5 + 0.5) * W, (1.0 - (ndc[1] * 0.5 + 0.5)) * H

    a = to_px([0.45, -0.12, 0.28])
    b = to_px([0.45, 0.0, 0.28])
    p.disconnect(cid)
    return {
        "red_blue_px": round(math.dist(a, b), 1),
        "camera": VIS_CAMERA,
        "resolution": [W, H],
    }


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


def main() -> None:
    estimate = pixel_sep_estimate()
    print("Visibility camera pixel separation:", estimate, flush=True)

    c1 = ROOT / "fault1_repair_pybullet_automated_2026-09-15_043042Z"
    tree = json.loads((c1 / "04_repaired_tree.json").read_text())
    world = json.loads((c1 / "00_initial_world.json").read_text())
    config = apply_visibility_pass(json.loads((c1 / "06_pybullet_config.json").read_text()))
    (c1 / "06_pybullet_config_visibility.json").write_text(json.dumps(config, indent=2) + "\n")

    frames_dir = c1 / "07_frames_visibility"
    if frames_dir.exists():
        shutil.rmtree(frames_dir)
    frames_dir.mkdir(parents=True)

    free_port()
    print("=== fault1_visibility: PyBullet re-sim ===", flush=True)
    pb = execute_repaired_on_pybullet(
        tree,
        world,
        config,
        frames_dir=frames_dir,
        timeout_sec=180.0,
        frame_every_n_ticks=1,
    )
    holds = build_hold_map(pb)
    out_mp4 = c1 / "08_pybullet_run_visibility.mp4"
    stitch_frames_to_mp4(
        pb.get("frame_paths") or [],
        out_mp4,
        hold_final_repeats=FINAL_HOLD,
        framerate=FPS,
        hold_index_repeats=holds,
    )
    seq = out_mp4.parent / "frame_seq"
    n_stitched = len(list(seq.glob("f_*.png"))) if seq.is_dir() else None
    probe = ffprobe(out_mp4) if out_mp4.is_file() else {}
    meta = {
        "label": "fault1_visibility",
        "video": str(out_mp4.resolve()) if out_mp4.is_file() else None,
        "compare_against": str((c1 / "08_pybullet_run_legible.mp4").resolve()),
        "n_source_frames": len(pb.get("frame_paths") or []),
        "n_stitched_frames": n_stitched,
        "fps": FPS,
        "duration_sec": probe.get("duration_sec"),
        "ffprobe": probe,
        "tick_count": pb.get("tick_count"),
        "kios_result": (pb.get("kios_tree_result") or {}).get("result"),
        "goal_pairs_satisfied": pb.get("goal_pairs_satisfied"),
        "error": pb.get("error"),
        "camera": VIS_CAMERA,
        "predicted_pixel_separation": estimate,
        "insert_hold_indices": pb.get("insert_hold_indices"),
        "insert_is_kinematic_teleport": True,
        "insert_interpolated": False,
        "contrast_pass": {
            "peg_radius_m": 0.016,
            "slot_radius_m": 0.022,
            "work_table": True,
            "bright_pegs_on_dark_slots": True,
        },
    }
    (c1 / "08_pybullet_run_visibility.mp4.meta.json").write_text(
        json.dumps(meta, indent=2) + "\n"
    )
    free_port()
    print(json.dumps(meta, indent=2), flush=True)


if __name__ == "__main__":
    main()
