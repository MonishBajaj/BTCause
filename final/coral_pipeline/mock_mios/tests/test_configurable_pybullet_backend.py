from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import pytest

from coral_pipeline.mock_mios.configurable_pybullet_backend import (
    ConfigurablePyBulletBackend,
)

_ROOT = Path(__file__).resolve().parents[3]
_CONFIG = _ROOT / "coral_pipeline" / "tier_b_gear002" / "config" / "gear002.json"


def _task(skill: str, context: dict) -> dict:
    return {
        "task": "GenericTask",
        "parameters": {
            "parameters": {
                "skill_names": [skill],
                "skill_types": [f"Kios{skill.title()}"],
                "as_queue": False,
            },
            "skills": {skill: context},
        },
        "queue": True,
    }


def _config() -> dict:
    config = json.loads(_CONFIG.read_text(encoding="utf-8"))
    config["motion"] = {"fps": 10, "arm_seconds": 0.1, "gripper_seconds": 0.1}
    return config


def test_explicit_object_identity_disambiguates_duplicate_poses() -> None:
    config = _config()
    duplicate = copy.deepcopy(config["objects"][0])
    duplicate["name"] = "same_pose_other_object"
    config["objects"].append(duplicate)
    backend = ConfigurablePyBulletBackend(config)
    try:
        backend.dispatch("grasp", {"object": "same_pose_other_object", "width": 0.01})
        assert backend.snapshot()["held_object"] == "same_pose_other_object"
        assert backend.snapshot()["objects"]["gear2"]["held"] is False
    finally:
        backend.close()


def test_tool_identity_does_not_collapse_equal_tcp_offsets() -> None:
    config = _config()
    second = copy.deepcopy(config["tools"][0])
    second["name"] = "different_tool_same_tcp"
    config["tools"].append(second)
    backend = ConfigurablePyBulletBackend(config)
    try:
        backend.dispatch(
            "change_tool",
            {
                "tool": "different_tool_same_tcp",
                "EE_T_TCP": [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0.125, 1],
            },
        )
        assert backend.snapshot()["current_tool"] == "different_tool_same_tcp"
    finally:
        backend.close()


def test_gear002_named_grasp_insert_and_release() -> None:
    config = _config()
    backend = ConfigurablePyBulletBackend(config)
    try:
        gear_pose = config["objects"][0]["pose"]
        shaft_pose = config["objects"][1]["pose"]
        backend.dispatch(
            "start_task",
            _task("cartesian_move", {"skill": {"p0": {"T_T_EE_g": gear_pose}}}),
        )
        backend.dispatch("grasp", {"object": "gear2", "width": 0.01})
        backend.dispatch(
            "start_task",
            _task(
                "insert",
                {
                    "skill": {
                        "objects": {"Insertable": "gear2", "Container": "shaft2"},
                        "p0": {"O_T_TCP": shaft_pose},
                    }
                },
            ),
        )
        backend.dispatch("move_gripper", {"width": 0.08})
        snapshot = backend.snapshot()
        assert snapshot["held_object"] is None
        assert snapshot["active_relation"]["insertable"] == "gear2"
        assert snapshot["active_relation"]["container"] == "shaft2"
        assert math.isfinite(snapshot["active_relation"]["distance"])
        assert snapshot["active_relation"]["distance"] <= 0.01
    finally:
        backend.close()


def test_unknown_identity_fails_closed() -> None:
    backend = ConfigurablePyBulletBackend(_config())
    try:
        with pytest.raises(ValueError, match="unknown object"):
            backend.dispatch("grasp", {"object": "not_configured", "width": 0.01})
        with pytest.raises(ValueError, match="unknown tool"):
            backend.dispatch("change_tool", {"tool": "not_configured"})
    finally:
        backend.close()

