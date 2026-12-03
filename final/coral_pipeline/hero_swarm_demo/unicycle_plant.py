"""2D unicycle kinematic plant (no ROS dependency).

Standard model (body frame forward = +x when theta=0):

    x_dot     = v * cos(theta)
    y_dot     = v * sin(theta)
    theta_dot = omega

``v`` is Twist.linear.x, ``omega`` is Twist.angular.z (REP-103).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple


@dataclass
class Pose2D:
    x: float = 0.0
    y: float = 0.0
    theta: float = 0.0

    def as_dict(self) -> Dict[str, float]:
        return {"x": self.x, "y": self.y, "theta": self.theta}

    def copy(self) -> "Pose2D":
        return Pose2D(self.x, self.y, self.theta)


def wrap_angle(theta: float) -> float:
    """Wrap to (-pi, pi]."""
    out = math.fmod(theta + math.pi, 2.0 * math.pi)
    if out <= 0.0:
        out += 2.0 * math.pi
    return out - math.pi


def pose_error(
    actual: Pose2D, expected: Pose2D
) -> Tuple[float, float]:
    """Return (position_error_m, heading_error_rad_abs)."""
    dx = actual.x - expected.x
    dy = actual.y - expected.y
    pos = math.hypot(dx, dy)
    heading = abs(wrap_angle(actual.theta - expected.theta))
    return pos, heading


@dataclass
class UnicycleState:
    pose: Pose2D = field(default_factory=Pose2D)
    v: float = 0.0
    omega: float = 0.0
    trail: List[Pose2D] = field(default_factory=list)

    def set_command(self, v: float, omega: float) -> None:
        self.v = float(v)
        self.omega = float(omega)

    def step(self, dt: float, *, record: bool = True) -> Pose2D:
        if dt <= 0.0:
            return self.pose.copy()
        # Exact integration for constant (v, omega) over dt.
        th0 = self.pose.theta
        if abs(self.omega) < 1e-12:
            self.pose.x += self.v * dt * math.cos(th0)
            self.pose.y += self.v * dt * math.sin(th0)
            # theta unchanged
        else:
            th1 = th0 + self.omega * dt
            # chord formula
            self.pose.x += (
                self.v / self.omega * (math.sin(th1) - math.sin(th0))
            )
            self.pose.y += (
                self.v / self.omega * (-math.cos(th1) + math.cos(th0))
            )
            self.pose.theta = wrap_angle(th1)
        if record:
            self.trail.append(self.pose.copy())
        return self.pose.copy()


@dataclass(frozen=True)
class WaypointCheck:
    name: str
    pose: Pose2D
    position_tol_m: float = 0.05
    heading_tol_rad: float = 0.20


def evaluate_final_pose(
    actual: Pose2D,
    expected: Pose2D,
    *,
    position_tol_m: float = 0.05,
    heading_tol_rad: float = 0.20,
) -> Dict[str, Any]:
    pos_err, head_err = pose_error(actual, expected)
    passed = pos_err <= position_tol_m and head_err <= heading_tol_rad
    return {
        "passed": passed,
        "final_pose": actual.as_dict(),
        "expected_final_pose": expected.as_dict(),
        "position_error_m": pos_err,
        "heading_error_rad": head_err,
        "tolerances": {
            "position_m": position_tol_m,
            "heading_rad": heading_tol_rad,
        },
    }


def simulate_twist_segments(
    segments: Sequence[Tuple[float, float, float]],
    *,
    dt: float = 0.01,
    initial: Optional[Pose2D] = None,
) -> UnicycleState:
    """Integrate a list of (v, omega, duration_sec) open-loop segments."""
    state = UnicycleState(pose=(initial or Pose2D()).copy())
    state.trail.append(state.pose.copy())
    for v, omega, duration in segments:
        state.set_command(v, omega)
        remaining = float(duration)
        while remaining > 1e-12:
            step = min(dt, remaining)
            state.step(step)
            remaining -= step
        state.set_command(0.0, 0.0)
    return state


def stage1_open_loop_segments() -> List[Tuple[float, float, float]]:
    """Mirror stage1_hero_clean_sequence timed leaves (import constants)."""
    from stage1_hero_clean_sequence import (
        ANGULAR_SPEED,
        LINEAR_SPEED,
        STRAIGHT_DURATION,
        TURN_DURATION,
    )

    return [
        (LINEAR_SPEED, 0.0, STRAIGHT_DURATION),  # move_straight_1
        (0.0, -ANGULAR_SPEED, TURN_DURATION),  # turn_right_1
        (0.0, -ANGULAR_SPEED, TURN_DURATION),  # turn_right_2
        (LINEAR_SPEED, 0.0, STRAIGHT_DURATION),  # move_straight_2
    ]


def stage1_expected_waypoints(
    *,
    position_tol_m: float = 0.05,
    heading_tol_rad: float = 0.20,
) -> List[WaypointCheck]:
    """Analytic poses after each Stage-1 leaf (same numbers the plant should hit)."""
    names = [
        "after_move_straight_1",
        "after_turn_right_1",
        "after_turn_right_2",
        "after_move_straight_2",
    ]
    waypoints: List[WaypointCheck] = []
    pose = Pose2D()
    for name, (v, omega, duration) in zip(names, stage1_open_loop_segments()):
        state = UnicycleState(pose=pose.copy())
        state.set_command(v, omega)
        state.step(duration, record=False)
        pose = state.pose.copy()
        waypoints.append(
            WaypointCheck(
                name=name,
                pose=pose.copy(),
                position_tol_m=position_tol_m,
                heading_tol_rad=heading_tol_rad,
            )
        )
    return waypoints


def stage1_expected_final_pose(**tol_kwargs: Any) -> Pose2D:
    return stage1_expected_waypoints(**tol_kwargs)[-1].pose.copy()


def trail_as_dicts(trail: Sequence[Pose2D], *, stride: int = 1) -> List[Dict[str, float]]:
    out: List[Dict[str, float]] = []
    for i, pose in enumerate(trail):
        if i % max(1, stride) == 0:
            out.append(pose.as_dict())
    if trail and (len(trail) - 1) % max(1, stride) != 0:
        out.append(trail[-1].as_dict())
    return out


def waypoint_report(
    actual: Pose2D, checks: Sequence[WaypointCheck]
) -> List[Dict[str, Any]]:
    """Compare ``actual`` only against the final check by default callers;
    also expose all expected waypoints for the artifact."""
    rows = []
    for wp in checks:
        pos_err, head_err = pose_error(actual, wp.pose)
        rows.append(
            {
                "name": wp.name,
                "expected": wp.pose.as_dict(),
                "position_error_if_final_m": pos_err,
                "heading_error_if_final_rad": head_err,
                "is_final": wp is checks[-1] if checks else False,
            }
        )
    return rows


def patrol_expected_waypoints(
    *,
    position_tol_m: float = 0.05,
    heading_tol_rad: float = 0.20,
) -> List[WaypointCheck]:
    """Labeled checkpoints A/B/C for the open-loop 3-leg patrol."""
    from patrol_task import (
        CHECKPOINT_A,
        CHECKPOINT_B,
        CHECKPOINT_C,
        patrol_clean_open_loop_segments,
    )

    labels_after_leg = {
        0: CHECKPOINT_A,
        2: CHECKPOINT_B,
        4: CHECKPOINT_C,
    }
    waypoints: List[WaypointCheck] = []
    pose = Pose2D()
    for i, (v, omega, duration) in enumerate(patrol_clean_open_loop_segments()):
        state = UnicycleState(pose=pose.copy())
        state.set_command(v, omega)
        state.step(duration, record=False)
        pose = state.pose.copy()
        label = labels_after_leg.get(i)
        if label is None:
            continue
        waypoints.append(
            WaypointCheck(
                name=label,
                pose=pose.copy(),
                position_tol_m=position_tol_m,
                heading_tol_rad=heading_tol_rad,
            )
        )
    return waypoints


def closest_approach(
    trail: Sequence[Pose2D], target: Pose2D
) -> Tuple[Pose2D, float, float]:
    """Return (closest_pose, position_error_m, heading_error_rad) along trail."""
    if not trail:
        pos_err, head_err = pose_error(Pose2D(), target)
        return Pose2D(), pos_err, head_err
    best = trail[0]
    best_pos, best_head = pose_error(best, target)
    for pose in trail[1:]:
        pos_err, head_err = pose_error(pose, target)
        if pos_err < best_pos:
            best = pose
            best_pos = pos_err
            best_head = head_err
    return best.copy(), best_pos, best_head


def evaluate_checkpoints_along_trail(
    trail: Sequence[Pose2D],
    checks: Sequence[WaypointCheck],
    *,
    must_reach: Optional[Sequence[str]] = None,
    must_not_reach: Optional[Sequence[str]] = None,
) -> Dict[str, Any]:
    """Score each labeled checkpoint by closest approach on the trail.

    ``passed`` is True when every name in ``must_reach`` is within its
    tolerance and every name in ``must_not_reach`` is outside tolerance.
    Defaults: must_reach = all checks, must_not_reach = empty.
    """
    must_reach_set = set(must_reach) if must_reach is not None else {c.name for c in checks}
    must_not_reach_set = set(must_not_reach or ())
    rows: List[Dict[str, Any]] = []
    reached: Dict[str, bool] = {}
    for wp in checks:
        closest, pos_err, head_err = closest_approach(trail, wp.pose)
        within = (
            pos_err <= wp.position_tol_m and head_err <= wp.heading_tol_rad
        )
        reached[wp.name] = within
        rows.append(
            {
                "name": wp.name,
                "expected": wp.pose.as_dict(),
                "closest_pose": closest.as_dict(),
                "position_error_m": pos_err,
                "heading_error_rad": head_err,
                "reached": within,
                "tolerances": {
                    "position_m": wp.position_tol_m,
                    "heading_rad": wp.heading_tol_rad,
                },
            }
        )

    reach_ok = all(reached.get(name, False) for name in must_reach_set)
    avoid_ok = all(not reached.get(name, False) for name in must_not_reach_set)
    return {
        "passed": bool(reach_ok and avoid_ok),
        "checkpoints": rows,
        "reached": reached,
        "must_reach": sorted(must_reach_set),
        "must_not_reach": sorted(must_not_reach_set),
    }
