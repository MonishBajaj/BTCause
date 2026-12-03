from __future__ import annotations

import math

from coral_pipeline.mock_mios.pybullet_backend import (
    LAMPBASE_WIRE_POSE,
    LAMPBULB_WIRE_POSE,
    PyBulletBackend,
    wire_pose_to_bullet,
)


def _task(skill: str, skill_type: str, context: dict) -> dict:
    return {
        "task": "GenericTask",
        "parameters": {
            "parameters": {
                "skill_names": [skill],
                "skill_types": [skill_type],
                "as_queue": False,
            },
            "skills": {skill: context},
        },
        "queue": True,
    }


def test_captured_wire_poses_decode_to_recorded_positions() -> None:
    bulb, _ = wire_pose_to_bullet(LAMPBULB_WIRE_POSE)
    base, _ = wire_pose_to_bullet(LAMPBASE_WIRE_POSE)
    assert bulb == [0.450180845344367, -0.20396252810056903, 0.3133148892783764]
    assert base == [0.4577471412088044, 0.14481611021382101, 0.3222289699729451]


def test_scenario_actions_move_grasp_insert_and_release() -> None:
    backend = PyBulletBackend()
    try:
        backend.dispatch(
            "change_tool",
            {
                "EE_T_TCP": [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0.085, 1],
                "EE_finger_width_max": 0.04,
                "EE_finger_width_min": 0.01,
                "tool_mass": 0.5,
            },
        )
        backend.dispatch(
            "start_task",
            _task(
                "cartesian_move",
                "KiosCartesianMove",
                {"skill": {"p0": {"T_T_EE_g": list(LAMPBULB_WIRE_POSE)}}},
            ),
        )
        assert backend.snapshot()["tcp_tracking_error"] < 0.005
        backend.dispatch("grasp", {"width": 0.01})
        backend.dispatch(
            "start_task",
            _task(
                "insert",
                "KiosInsertion",
                {"skill": {"p0": {"O_T_TCP": list(LAMPBASE_WIRE_POSE)}}},
            ),
        )
        backend.dispatch(
            "start_task",
            _task("drivein", "KiosDriveIn", {"skill": {"p0": {}}}),
        )
        backend.dispatch("move_gripper", {"width": 0.08})
        backend.dispatch(
            "start_task",
            _task(
                "cartesian_move",
                "KiosCartesianMove",
                {"skill": {"p0": {"T_T_EE_g": list(LAMPBULB_WIRE_POSE)}}},
            ),
        )
        snapshot = backend.snapshot()
        assert snapshot["current_tool"] == "clampgripper"
        assert snapshot["gripper_open"] is True
        assert snapshot["rpc_count"] == 7
        assert math.isfinite(snapshot["bulb_base_distance"])
        assert math.isclose(snapshot["bulb_base_distance"], 0.02, abs_tol=1e-6)
    finally:
        backend.close()
