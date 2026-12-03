"""Offline Stage-3 capture tests (no ROS / no hardware)."""

from __future__ import annotations

import json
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
def stage3(tmp_path):
    _install_ros_stubs()
    for p in (str(_CORAL), str(_DEMO)):
        if p not in sys.path:
            sys.path.insert(0, p)
    import stage1_hero_clean_sequence as stage1
    import stage3_capture_faulty_run as mod

    stage1.STRAIGHT_DURATION = 0.0
    stage1.TURN_DURATION = 0.0
    return mod, stage1, tmp_path


def test_capture_offline_json_roundtrip(stage3) -> None:
    mod, stage1, tmp_path = stage3
    from stage2_faulty_sequence import build_faulty_tree

    shared: dict = {}
    tree = build_faulty_tree(shared)
    for child in tree.children:
        if isinstance(child, stage1.HeroCmdVelAction):
            child.pub = MagicMock()
            child.duration = 0.0

    logger = mod.EnhancedExecutionLogger(shared_blackboard=shared)
    for tick_idx in range(20):
        logger.start_tick(tick_idx)
        tree.tick_once()
        for node in mod.walk_deterministic(tree):
            logger.visit_node(node)
        logger.end_tick()
        if tree.status.name in {"SUCCESS", "FAILURE"}:
            break

    records = logger.get_tick_records()
    assert records, "expected at least one tick with node events"
    # Must be dataclasses — default=str would mangle these.
    assert hasattr(records[0], "node_events")

    smap = mod.build_structure_map(tree)
    assert "heading_check" in smap
    assert smap["heading_check"].node_type == "Condition"

    tick_path = tmp_path / "ticks.json"
    map_path = tmp_path / "map.json"
    mod.write_capture_artifacts(records, smap, tick_path=tick_path, map_path=map_path)

    loaded_ticks = json.loads(tick_path.read_text(encoding="utf-8"))
    loaded_map = json.loads(map_path.read_text(encoding="utf-8"))
    assert isinstance(loaded_ticks, list)
    assert isinstance(loaded_ticks[0], dict)
    assert "node_events" in loaded_ticks[0]
    assert loaded_map["heading_check"]["node_type"] == "Condition"
    # Upstream effects should appear in some blackboard_state snapshot.
    states = [t.get("blackboard_state") or {} for t in loaded_ticks]
    assert any(s.get(stage1.EFFECT_AFTER_SECOND_TURN) is True for s in states)
    assert all(stage1.EFFECT_LEG2_DONE not in s for s in states)
