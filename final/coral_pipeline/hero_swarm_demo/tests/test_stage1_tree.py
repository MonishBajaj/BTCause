"""Offline Stage-1 tree shape tests (no ROS / no hardware)."""

from __future__ import annotations

import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import pytest

_DEMO = Path(__file__).resolve().parents[1]
_CORAL = Path(__file__).resolve().parents[2]


def _install_ros_stubs() -> None:
    if "rclpy" not in sys.modules:
        rclpy = MagicMock(name="rclpy")
        sys.modules["rclpy"] = rclpy
        sys.modules["rclpy.node"] = MagicMock(name="rclpy.node")
    if "geometry_msgs" not in sys.modules:
        geometry_msgs = types.ModuleType("geometry_msgs")
        msg = types.ModuleType("geometry_msgs.msg")

        class Twist:
            def __init__(self) -> None:
                self.linear = types.SimpleNamespace(x=0.0, y=0.0, z=0.0)
                self.angular = types.SimpleNamespace(x=0.0, y=0.0, z=0.0)

        msg.Twist = Twist
        geometry_msgs.msg = msg
        sys.modules["geometry_msgs"] = geometry_msgs
        sys.modules["geometry_msgs.msg"] = msg


@pytest.fixture()
def stage1(monkeypatch):
    _install_ros_stubs()
    coral = str(_CORAL)
    if coral not in sys.path:
        sys.path.insert(0, coral)
    demo = str(_DEMO)
    if demo not in sys.path:
        sys.path.insert(0, demo)
    import stage1_hero_clean_sequence as mod

    return mod


def test_build_tree_order_and_names(stage1) -> None:
    root = stage1.build_tree()
    assert root.name == "hero_demo_sequence"
    names = [c.name for c in root.children]
    assert names == [
        "move_straight_1",
        "turn_right_1",
        "turn_right_2",
        "move_straight_2",
    ]


def test_move_straight_and_turn_signs(stage1) -> None:
    straight = stage1.make_move_straight("s")
    turn = stage1.make_turn_right("t")
    assert straight.linear_x > 0.0
    assert straight.angular_z == 0.0
    assert turn.linear_x == 0.0
    assert turn.angular_z < 0.0  # REP-103 clockwise = right


def test_success_writes_effect_key_without_touching_cmd_vel(stage1) -> None:
    shared: dict = {}
    action = stage1.HeroCmdVelAction(
        "leg",
        linear_x=0.1,
        angular_z=0.0,
        duration=0.0,
        shared_state=shared,
        effect_key=stage1.EFFECT_LEG1_DONE,
    )
    action.pub = MagicMock()
    action.initialise()
    status = action.update()
    assert status.name == "SUCCESS"
    assert shared[stage1.EFFECT_LEG1_DONE] is True
    action.pub.publish.assert_called()  # stop Twist only; no motor-logic change


def test_flat_cmd_vel_topic_no_hostname(stage1) -> None:
    assert stage1.TOPIC_NAME == "/cmd_vel"
    assert not hasattr(stage1, "HOSTNAME")
    assert not hasattr(stage1, "HERO_HOSTNAME")
