#!/usr/bin/env python3
"""
Offline: replay saved patrol dry-run trajectories through Pygame and export
final PNG + trail MP4/GIF with expected A/B/C marked.

Uses the confirmed JSON artifacts (not a live re-run), so visuals match the
mm-level scored paths.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

_DEMO = Path(__file__).resolve().parent
if str(_DEMO) not in sys.path:
    sys.path.insert(0, str(_DEMO))

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

from pygame_unicycle_view import PygameUnicycleView  # noqa: E402
from unicycle_plant import Pose2D, patrol_expected_waypoints  # noqa: E402

VIS_ROOT = _DEMO / "captures" / "patrol_dry_run_visuals"
SOURCES = {
    "clean": _DEMO / "captures" / "hero_patrol_clean_dry_run_result.json",
    "faulty": _DEMO / "captures" / "hero_patrol_faulty_dry_run_result.json",
}


def _pose(d: Dict[str, Any]) -> Pose2D:
    return Pose2D(float(d["x"]), float(d["y"]), float(d.get("theta", 0.0)))


def _stitch(frames_dir: Path, stem: Path, *, fps: int = 24) -> Dict[str, str]:
    frames = sorted(frames_dir.glob("frame_*.png"))
    out: Dict[str, str] = {}
    if not frames:
        return out
    pattern = str(frames_dir / "frame_%05d.png")
    mp4 = stem.with_suffix(".mp4")
    gif = stem.with_suffix(".gif")
    subprocess.run(
        [
            "ffmpeg", "-y", "-framerate", str(fps), "-i", pattern,
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            str(mp4),
        ],
        check=True,
        capture_output=True,
    )
    out["mp4"] = str(mp4)
    # Palette GIF keeps size reasonable
    palette = frames_dir / "_palette.png"
    subprocess.run(
        [
            "ffmpeg", "-y", "-framerate", str(fps), "-i", pattern,
            "-vf", "fps=12,scale=540:-1:flags=lanczos,palettegen",
            str(palette),
        ],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-framerate", str(fps), "-i", pattern,
            "-i", str(palette),
            "-lavfi", "fps=12,scale=540:-1:flags=lanczos[x];[x][1:v]paletteuse",
            "-loop", "0", str(gif),
        ],
        check=True,
        capture_output=True,
    )
    out["gif"] = str(gif)
    return out


def render_variant(variant: str, src: Path) -> Dict[str, Any]:
    payload = json.loads(src.read_text(encoding="utf-8"))
    trail_dicts = payload.get("trajectory") or []
    if len(trail_dicts) < 2:
        raise RuntimeError(f"{src} has insufficient trajectory")
    trail = [_pose(p) for p in trail_dicts]
    # densify a bit by repeating for smoother video if sparse
    waypoints = patrol_expected_waypoints()
    expected = waypoints[-1].pose if variant == "clean" else waypoints[1].pose

    out_dir = VIS_ROOT / variant
    frames_dir = out_dir / "frames"
    if out_dir.exists():
        shutil.rmtree(out_dir)
    frames_dir.mkdir(parents=True, exist_ok=True)

    final_png = out_dir / f"patrol_{variant}_final.png"
    stem = out_dir / f"patrol_{variant}_trail"
    title = (
        "Patrol CLEAN — expect A→B→C"
        if variant == "clean"
        else "Patrol FAULTY — stop after B (never C)"
    )
    reached = payload.get("checkpoint_reached") or {}
    errs = payload.get("checkpoint_errors_m") or {}
    status = " | ".join(
        f"{k.replace('checkpoint_', '')}:"
        f"{'OK' if reached.get(k) else 'MISS'}"
        f"({float(errs.get(k, 0.0))*1000:.1f}mm)"
        for k in ("checkpoint_A", "checkpoint_B", "checkpoint_C")
    )

    view = PygameUnicycleView(
        title=title,
        meters_span=1.4,
        record_dir=frames_dir,
        record_every_n=1,
    )
    if not view.enabled:
        raise RuntimeError(f"Pygame failed: {getattr(view, '_error', '?')}")

    # subsample long trails for ~4–6 s video
    step = max(1, len(trail) // 120)
    growing: List[Pose2D] = []
    for i, pose in enumerate(trail):
        growing.append(pose)
        if i % step != 0 and i != len(trail) - 1:
            continue
        view.draw(
            pose,
            growing,
            expected=expected,
            waypoints=list(waypoints),
            status_line=status,
            force_record=True,
        )

    view.draw(
        trail[-1],
        trail,
        expected=expected,
        waypoints=list(waypoints),
        status_line=status,
        force_record=True,
    )
    view.save_frame(final_png)
    view.close()

    # copy source json beside visuals for provenance
    shutil.copy2(src, out_dir / src.name)
    media = _stitch(frames_dir, stem, fps=24)
    summary = {
        "variant": variant,
        "source_json": str(src),
        "checkpoint_reached": reached,
        "checkpoint_errors_m": errs,
        "final_pose": payload.get("final_pose"),
        "n_trajectory_poses": len(trail),
        "n_frames": len(list(frames_dir.glob("frame_*.png"))),
        "final_png": str(final_png),
        "mp4": media.get("mp4"),
        "gif": media.get("gif"),
        "note": (
            "Offline Pygame replay of the scored dry-run trajectory with "
            "expected checkpoints A/B/C marked."
        ),
    }
    (out_dir / "visual_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))
    return summary


def main() -> int:
    VIS_ROOT.mkdir(parents=True, exist_ok=True)
    results = []
    for variant, src in SOURCES.items():
        if not src.is_file():
            raise FileNotFoundError(src)
        results.append(render_variant(variant, src))
    index = {"artifact": "patrol_dry_run_visuals_index", "variants": results}
    (VIS_ROOT / "index.json").write_text(
        json.dumps(index, indent=2) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
