"""3-checkpoint open-loop patrol (timed Twist segments — no closed-loop nav).

Geometry (start at origin, facing +x), using the same speeds as Stage 1:

    LEG_LENGTH = LINEAR_SPEED * LEG_DURATION = 0.15 m/s * 2.0 s = 0.30 m
    TURN_90    = ANGULAR_SPEED * TURN_DURATION with TURN_DURATION = (π/2)/ω

Checkpoints (labels used by the dry-run waypoint config):

    checkpoint_A  ( 0.30,  0.00), θ = 0
    checkpoint_B  ( 0.30, -0.30), θ = -π/2
    checkpoint_C  ( 0.00, -0.30), θ = -π

Clean sequence: move→A, turn right 90°, move→B, turn right 90°, move→C.
Faulty: orphan precondition after B gates the B→C transition (no turn/move to C).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

# Match Stage-1 linear/angular magnitudes so the plant + hardware feel consistent.
LINEAR_SPEED = 0.15  # m/s
ANGULAR_SPEED = 0.6  # rad/s (magnitude; turns use negative = right)
LEG_DURATION = 2.0  # s → 0.30 m legs
TURN_DURATION = (math.pi / 2.0) / ANGULAR_SPEED  # exact 90°

# Opaque blackboard / contract keys.
EFFECT_AT_A = "at_checkpoint_A"
EFFECT_FACING_B = "facing_checkpoint_B"
EFFECT_AT_B = "at_checkpoint_B"
EFFECT_FACING_C = "facing_checkpoint_C"
EFFECT_AT_C = "at_checkpoint_C"

# Orphan precondition — nothing ever sets this (Stage-2 heading_check pattern).
ROUTE_CLEAR_BC_KEY = "route_clear_B_to_C"
ROUTE_CLEAR_CHECK_NAME = "route_clear_check"

CHECKPOINT_A = "checkpoint_A"
CHECKPOINT_B = "checkpoint_B"
CHECKPOINT_C = "checkpoint_C"


def patrol_motion_constants() -> Dict[str, float]:
    return {
        "linear_speed_m_s": LINEAR_SPEED,
        "angular_speed_rad_s": ANGULAR_SPEED,
        "leg_duration_s": LEG_DURATION,
        "turn_duration_s": TURN_DURATION,
        "leg_length_m": LINEAR_SPEED * LEG_DURATION,
        "turn_angle_rad": -ANGULAR_SPEED * TURN_DURATION,
    }


def patrol_clean_open_loop_segments() -> List[Tuple[float, float, float]]:
    """(v, omega, duration) for the full A→B→C patrol."""
    return [
        (LINEAR_SPEED, 0.0, LEG_DURATION),  # → A
        (0.0, -ANGULAR_SPEED, TURN_DURATION),  # face B
        (LINEAR_SPEED, 0.0, LEG_DURATION),  # → B
        (0.0, -ANGULAR_SPEED, TURN_DURATION),  # face C
        (LINEAR_SPEED, 0.0, LEG_DURATION),  # → C
    ]


def patrol_faulty_open_loop_segments() -> List[Tuple[float, float, float]]:
    """Motion actually published before the orphan precondition fails."""
    return [
        (LINEAR_SPEED, 0.0, LEG_DURATION),  # → A
        (0.0, -ANGULAR_SPEED, TURN_DURATION),  # face B
        (LINEAR_SPEED, 0.0, LEG_DURATION),  # → B
        # route_clear_check FAILS — no turn/move toward C
    ]


def checkpoint_poses() -> Dict[str, Dict[str, float]]:
    """Nominal checkpoint poses (analytic, from clean open-loop segments)."""
    from unicycle_plant import patrol_expected_waypoints

    return {wp.name: wp.pose.as_dict() for wp in patrol_expected_waypoints()}