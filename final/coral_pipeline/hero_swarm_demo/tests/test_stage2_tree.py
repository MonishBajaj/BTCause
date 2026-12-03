"""Offline Stage-2 faulty-tree tests (no ROS / no hardware)."""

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
        sys.modules["rclpy"] = MagicMock(name="rclpy")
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
def stage2():
    _install_ros_stubs()
    coral = str(_CORAL)
    if coral not in sys.path:
        sys.path.insert(0, coral)
    demo = str(_DEMO)
    if demo not in sys.path:
        sys.path.insert(0, demo)
    import stage1_hero_clean_sequence as stage1
    import stage2_faulty_sequence as mod

    # Instant SUCCESS for offline ticks (no real timed motion).
    stage1.STRAIGHT_DURATION = 0.0
    stage1.TURN_DURATION = 0.0
    return mod, stage1


def test_faulty_tree_order(stage2) -> None:
    mod, _stage1 = stage2
    root = mod.build_faulty_tree({})
    assert [c.name for c in root.children] == [
        "move_straight_1",
        "turn_right_1",
        "turn_right_2",
        "heading_check",
        "move_straight_2",
    ]
    assert [n for n, _ in mod.faulty_child_specs({})] == [
        c.name for c in root.children
    ]


def test_heading_condition_fails_when_key_absent(stage2) -> None:
    mod, _ = stage2
    cond = mod.HeadingConfirmedCondition("heading_check", {})
    assert cond.update().name == "FAILURE"


def test_offline_faulty_run_stops_after_upstream_effects(stage2) -> None:
    mod, stage1 = stage2
    shared: dict = {}
    root = mod.build_faulty_tree(shared)
    for child in root.children:
        if isinstance(child, stage1.HeroCmdVelAction):
            child.pub = MagicMock()
            child.duration = 0.0

    # Tick until sequence fails at heading_check (memory sequence).
    terminal = None
    for _ in range(20):
        root.tick_once()
        if root.status.name in {"SUCCESS", "FAILURE"}:
            terminal = root.status.name
            break

    assert terminal == "FAILURE"
    assert shared.get(stage1.EFFECT_LEG1_DONE) is True
    assert shared.get(stage1.EFFECT_AFTER_FIRST_TURN) is True
    assert shared.get(stage1.EFFECT_AFTER_SECOND_TURN) is True
    assert mod.HEADING_CONFIRMED_KEY not in shared
    assert stage1.EFFECT_LEG2_DONE not in shared
