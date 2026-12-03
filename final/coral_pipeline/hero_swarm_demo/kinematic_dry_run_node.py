#!/usr/bin/env python3
"""
ROS2 2D kinematic dry-run plant for the HeRoSwarm / UGV demo.

Subscribes to flat ``/cmd_vel`` (geometry_msgs/Twist), integrates the
unicycle model in real time, optionally draws with Pygame, and writes a
pass/fail JSON artifact under ``captures/`` — same spirit as Stage 3/6.

Designed to run **alongside** unmodified ``stage1_hero_clean_sequence.py``
(or instead of the real robot driver). Zero changes to Stage 1.

Usage (two terminals, ROS2 sourced)::

    python3 kinematic_dry_run_node.py --task stage1_clean
    python3 stage1_hero_clean_sequence.py

Or the orchestrator::

    python3 run_stage1_against_dry_run.py
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

_DEMO = Path(__file__).resolve().parent
if str(_DEMO) not in sys.path:
    sys.path.insert(0, str(_DEMO))

from unicycle_plant import (  # noqa: E402
    UnicycleState,
    evaluate_checkpoints_along_trail,
    evaluate_final_pose,
    patrol_expected_waypoints,
    stage1_expected_waypoints,
    trail_as_dicts,
)
from patrol_task import CHECKPOINT_A, CHECKPOINT_B, CHECKPOINT_C  # noqa: E402

CAPTURES_DIR = _DEMO / "captures"
DEFAULT_OUT = CAPTURES_DIR / "hero_stage1_dry_run_result.json"
DEFAULT_PATROL_CLEAN_OUT = CAPTURES_DIR / "hero_patrol_clean_dry_run_result.json"
DEFAULT_PATROL_FAULTY_OUT = CAPTURES_DIR / "hero_patrol_faulty_dry_run_result.json"

# Hold last Twist and integrate on a wall-clock timer so sparse publishes
# still produce continuous motion (Stage 1 ticks ~10 Hz while RUNNING).
INTEGRATE_HZ = 50.0
# After motion has been seen, this long of near-zero cmd ends the run.
IDLE_STOP_SEC = 1.0
# Safety: don't hang forever if Stage 1 never starts.
MAX_WAIT_FOR_MOTION_SEC = 30.0
MAX_RUN_SEC = 60.0


KNOWN_TASKS = ("stage1_clean", "patrol_clean", "patrol_faulty")


def _task_expectation(task: str):
    if task == "stage1_clean":
        waypoints = stage1_expected_waypoints()
        return {
            "task": task,
            "description": (
                "Stage-1 clean open-loop sequence: "
                "straight → right → right → straight"
            ),
            "waypoints": waypoints,
            "expected_final": waypoints[-1].pose.copy(),
            "position_tol_m": waypoints[-1].position_tol_m,
            "heading_tol_rad": waypoints[-1].heading_tol_rad,
            "scoring": "final_pose",
            "must_reach": None,
            "must_not_reach": None,
        }
    if task == "patrol_clean":
        waypoints = patrol_expected_waypoints()
        return {
            "task": task,
            "description": (
                "3-checkpoint open-loop patrol (clean): "
                "checkpoint_A → checkpoint_B → checkpoint_C"
            ),
            "waypoints": waypoints,
            "expected_final": waypoints[-1].pose.copy(),  # C
            "position_tol_m": waypoints[-1].position_tol_m,
            "heading_tol_rad": waypoints[-1].heading_tol_rad,
            "scoring": "checkpoints_along_trail",
            "must_reach": [CHECKPOINT_A, CHECKPOINT_B, CHECKPOINT_C],
            "must_not_reach": [],
        }
    if task == "patrol_faulty":
        waypoints = patrol_expected_waypoints()
        # Expected stop is at B (after orphan precondition fires).
        wp_b = next(wp for wp in waypoints if wp.name == CHECKPOINT_B)
        return {
            "task": task,
            "description": (
                "3-checkpoint open-loop patrol (faulty): "
                "reach A and B, then orphan route_clear_check blocks B→C"
            ),
            "waypoints": waypoints,
            "expected_final": wp_b.pose.copy(),
            "position_tol_m": wp_b.position_tol_m,
            "heading_tol_rad": wp_b.heading_tol_rad,
            "scoring": "checkpoints_along_trail",
            "must_reach": [CHECKPOINT_A, CHECKPOINT_B],
            "must_not_reach": [CHECKPOINT_C],
        }
    raise ValueError(f"unknown task {task!r} (known: {', '.join(KNOWN_TASKS)})")


class KinematicDryRunNode:
    """rclpy node: /cmd_vel → unicycle → JSON (+ optional Pygame)."""

    def __init__(
        self,
        *,
        task: str = "stage1_clean",
        topic: str = "/cmd_vel",
        out_path: Path = DEFAULT_OUT,
        enable_gui: bool = True,
        idle_stop_sec: float = IDLE_STOP_SEC,
        record_dir: Optional[Path] = None,
        final_png: Optional[Path] = None,
    ) -> None:
        import rclpy
        from geometry_msgs.msg import Twist
        from rclpy.node import Node

        self._rclpy = rclpy
        self._Twist = Twist
        self.expectation = _task_expectation(task)
        self.out_path = Path(out_path)
        self.idle_stop_sec = float(idle_stop_sec)
        self.final_png = Path(final_png) if final_png is not None else None
        self.state = UnicycleState()
        self.state.trail.append(self.state.pose.copy())
        self._last_cmd_time = time.monotonic()
        self._last_step_time = time.monotonic()
        self._seen_motion = False
        self._motion_start: Optional[float] = None
        self._idle_since: Optional[float] = None
        self._finished = False
        self._result: Optional[Dict[str, Any]] = None
        self._n_cmd = 0

        self.node = Node("ugv_kinematic_dry_run")
        self.node.create_subscription(Twist, topic, self._on_twist, 10)
        period = 1.0 / INTEGRATE_HZ
        self.node.create_timer(period, self._on_timer)

        self.view = None
        if enable_gui or record_dir is not None or self.final_png is not None:
            try:
                from pygame_unicycle_view import PygameUnicycleView

                self.view = PygameUnicycleView(
                    title=f"UGV dry-run ({task})",
                    meters_span=1.4,
                    record_dir=Path(record_dir) if record_dir else None,
                    record_every_n=3,
                )
                if not self.view.enabled:
                    self.node.get_logger().warn(
                        f"Pygame view disabled: {getattr(self.view, '_error', '?')}"
                    )
                    self.view = None
            except Exception as exc:  # noqa: BLE001
                self.node.get_logger().warn(f"Pygame unavailable: {exc}")
                self.view = None

        self.node.get_logger().info(
            f"Listening on {topic}; task={task}; "
            f"expected_final={self.expectation['expected_final'].as_dict()}"
        )

    def _on_twist(self, msg) -> None:
        v = float(msg.linear.x)
        omega = float(msg.angular.z)
        self.state.set_command(v, omega)
        self._last_cmd_time = time.monotonic()
        self._n_cmd += 1
        if abs(v) > 1e-6 or abs(omega) > 1e-6:
            if not self._seen_motion:
                self._seen_motion = True
                self._motion_start = time.monotonic()
            self._idle_since = None
        else:
            if self._seen_motion and self._idle_since is None:
                self._idle_since = time.monotonic()

    def _on_timer(self) -> None:
        if self._finished:
            return
        now = time.monotonic()
        dt = now - self._last_step_time
        self._last_step_time = now
        # Cap dt so a stall doesn't teleport.
        dt = max(0.0, min(dt, 0.1))
        if dt > 0.0:
            self.state.step(dt)

        if self.view is not None:
            reached = ""
            if self.expectation.get("scoring") == "checkpoints_along_trail":
                names = [wp.name for wp in self.expectation["waypoints"]]
                reached = "checkpoints: " + ", ".join(names)
            self.view.draw(
                self.state.pose,
                self.state.trail,
                expected=self.expectation["expected_final"],
                waypoints=list(self.expectation["waypoints"]),
                status_line=reached or None,
            )

        if not self._seen_motion:
            if now - self._last_cmd_time > MAX_WAIT_FOR_MOTION_SEC:
                self._finalize(reason="timeout_waiting_for_cmd_vel")
            return

        assert self._motion_start is not None
        if now - self._motion_start > MAX_RUN_SEC:
            self._finalize(reason="max_run_timeout")
            return

        idle_ref = self._idle_since
        # Also treat "no messages at all" after motion as idle.
        if idle_ref is None and (now - self._last_cmd_time) > 0.5:
            if abs(self.state.v) < 1e-6 and abs(self.state.omega) < 1e-6:
                idle_ref = self._last_cmd_time

        if idle_ref is not None and (now - idle_ref) >= self.idle_stop_sec:
            self._finalize(reason="idle_after_motion")

    def _finalize(self, *, reason: str) -> None:
        if self._finished:
            return
        self._finished = True
        # Freeze at zero command.
        self.state.set_command(0.0, 0.0)
        exp = self.expectation
        eval_block = evaluate_final_pose(
            self.state.pose,
            exp["expected_final"],
            position_tol_m=exp["position_tol_m"],
            heading_tol_rad=exp["heading_tol_rad"],
        )
        checkpoint_block: Optional[Dict[str, Any]] = None
        if exp.get("scoring") == "checkpoints_along_trail":
            checkpoint_block = evaluate_checkpoints_along_trail(
                self.state.trail,
                exp["waypoints"],
                must_reach=exp.get("must_reach"),
                must_not_reach=exp.get("must_not_reach"),
            )
            passed = bool(checkpoint_block["passed"])
        else:
            passed = bool(eval_block["passed"])

        payload: Dict[str, Any] = {
            "artifact": "hero_ugv_kinematic_dry_run",
            "timestamp_utc": datetime.now(timezone.utc).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            ),
            "task": exp["task"],
            "description": exp["description"],
            "stop_reason": reason,
            "passed": passed,
            "scoring": exp.get("scoring", "final_pose"),
            "n_cmd_vel_messages": self._n_cmd,
            "seen_motion": self._seen_motion,
            "final_pose": eval_block["final_pose"],
            "expected_final_pose": eval_block["expected_final_pose"],
            "position_error_m": eval_block["position_error_m"],
            "heading_error_rad": eval_block["heading_error_rad"],
            "tolerances": eval_block["tolerances"],
            "expected_waypoints": [
                {"name": wp.name, "pose": wp.pose.as_dict()}
                for wp in exp["waypoints"]
            ],
            "trajectory_stride": 5,
            "trajectory": trail_as_dicts(self.state.trail, stride=5),
            "model": {
                "type": "unicycle",
                "equations": [
                    "x_dot = v * cos(theta)",
                    "y_dot = v * sin(theta)",
                    "theta_dot = omega",
                ],
                "topic": "/cmd_vel",
                "message": "geometry_msgs/msg/Twist",
            },
            "notes": (
                "Pass/fail is geometric only. Tree SUCCESS/FAILURE is reported "
                "by the Stage script that publishes cmd_vel; this plant does "
                "not tick the BT."
            ),
        }
        if checkpoint_block is not None:
            payload["checkpoints"] = checkpoint_block["checkpoints"]
            payload["checkpoint_reached"] = checkpoint_block["reached"]
            payload["must_reach"] = checkpoint_block["must_reach"]
            payload["must_not_reach"] = checkpoint_block["must_not_reach"]
            # Surface per-checkpoint mm errors at top level for clean reports.
            payload["checkpoint_errors_m"] = {
                row["name"]: row["position_error_m"]
                for row in checkpoint_block["checkpoints"]
            }

        self.out_path.parent.mkdir(parents=True, exist_ok=True)
        self.out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        self._result = payload
        ck_summary = ""
        if checkpoint_block is not None:
            parts = [
                f"{row['name']}={'REACHED' if row['reached'] else 'MISS'}"
                f"(err={row['position_error_m']*1000:.2f}mm)"
                for row in checkpoint_block["checkpoints"]
            ]
            ck_summary = " checkpoints=[" + ", ".join(parts) + "]"
        self.node.get_logger().info(
            f"Dry-run finished reason={reason} passed={payload['passed']} "
            f"pos_err={payload['position_error_m']:.4f}m "
            f"head_err={payload['heading_error_rad']:.4f}rad "
            f"wrote {self.out_path}{ck_summary}"
        )
        if self.view is not None:
            status = f"passed={payload['passed']}  pos_err={payload['position_error_m']*1000:.1f}mm"
            if checkpoint_block is not None:
                bits = [
                    f"{row['name'].replace('checkpoint_', '')}:"
                    f"{'OK' if row['reached'] else 'MISS'}"
                    f"({row['position_error_m']*1000:.1f}mm)"
                    for row in checkpoint_block["checkpoints"]
                ]
                status = " | ".join(bits)
            self.view.draw(
                self.state.pose,
                self.state.trail,
                expected=self.expectation["expected_final"],
                waypoints=list(self.expectation["waypoints"]),
                status_line=status,
                force_record=True,
            )
            if self.final_png is not None:
                self.view.save_frame(self.final_png)
                payload["final_png"] = str(self.final_png)
                self.out_path.write_text(
                    json.dumps(payload, indent=2) + "\n", encoding="utf-8"
                )
            time.sleep(0.8)
            self.view.close()

    @property
    def result(self) -> Optional[Dict[str, Any]]:
        return self._result

    @property
    def finished(self) -> bool:
        return self._finished


def spin_until_done(
    plant: KinematicDryRunNode, *, poll_sec: float = 0.05
) -> Dict[str, Any]:
    while not plant.finished and plant._rclpy.ok():
        plant._rclpy.spin_once(plant.node, timeout_sec=poll_sec)
    if plant.result is None:
        plant._finalize(reason="rclpy_shutdown")
    assert plant.result is not None
    return plant.result


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--task",
        default="stage1_clean",
        choices=list(KNOWN_TASKS),
        help="Which expected waypoint set to score against",
    )
    parser.add_argument(
        "--topic",
        default="/cmd_vel",
        help="Twist command topic (must match Stage 1)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help="Pass/fail JSON artifact path",
    )
    parser.add_argument(
        "--no-gui",
        action="store_true",
        help="Disable Pygame window (headless / CI)",
    )
    parser.add_argument(
        "--idle-stop-sec",
        type=float,
        default=IDLE_STOP_SEC,
        help="Seconds of near-zero cmd after motion before scoring",
    )
    parser.add_argument(
        "--record-dir",
        type=Path,
        default=None,
        help="Directory for PNG frames of the trail forming over time",
    )
    parser.add_argument(
        "--final-png",
        type=Path,
        default=None,
        help="Path for the final-state snapshot PNG",
    )
    args = parser.parse_args(argv)

    import rclpy

    # Recording / final PNG needs the view even under --no-gui (dummy SDL).
    want_view = (not args.no_gui) or args.record_dir is not None or args.final_png is not None

    rclpy.init()
    plant = KinematicDryRunNode(
        task=args.task,
        topic=args.topic,
        out_path=args.out,
        enable_gui=want_view,
        idle_stop_sec=args.idle_stop_sec,
        record_dir=args.record_dir,
        final_png=args.final_png,
    )
    try:
        result = spin_until_done(plant)
    finally:
        plant.node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()

    print(json.dumps({k: result[k] for k in ("passed", "stop_reason", "final_pose", "position_error_m", "heading_error_rad")}, indent=2))
    return 0 if result.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
