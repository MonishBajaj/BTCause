"""Offline Stage-6 repaired-execution tests (no ROS / no hardware)."""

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
def stage6(tmp_path):
    _install_ros_stubs()
    for p in (str(_CORAL), str(_DEMO)):
        if p not in sys.path:
            sys.path.insert(0, p)

    import stage1_hero_clean_sequence as stage1
    import stage5_apply_repair as stage5
    import stage6_execute_repaired as mod

    stage1.STRAIGHT_DURATION = 0.0
    stage1.TURN_DURATION = 0.0

    diagnosis = {
        "derived_remove_hint": {
            "intervention_kind": "REMOVE_NODE",
            "subject": "heading_check",
            "note": "offline test",
        }
    }
    diag_path = tmp_path / "hero_stage4_diagnosis.json"
    diag_path.write_text(json.dumps(diagnosis, indent=2), encoding="utf-8")
    return mod, stage1, stage5, diag_path, tmp_path


def test_topic_imported_from_stage1_no_hostname(stage6) -> None:
    mod, stage1, _s5, _diag, _tmp = stage6
    assert mod.TOPIC_NAME is stage1.TOPIC_NAME
    assert mod.TOPIC_NAME == "/cmd_vel"
    assert not hasattr(mod, "HOSTNAME")
    assert not hasattr(stage1, "HOSTNAME")


def test_fresh_rebuild_matches_stage5_child_order(stage6) -> None:
    mod, stage1, stage5, diag_path, _tmp = stage6
    hint = stage5.load_remove_hint(diag_path)

    shared_a: dict = {}
    shared_b: dict = {}
    via_stage5 = stage5.apply_remove_node_repair(hint, shared_a)
    via_stage6, shared_b2, hint2 = mod.build_repaired_for_execution(
        diagnosis_path=diag_path, shared_state=shared_b
    )

    assert hint2["subject"] == hint["subject"]
    assert [c.name for c in via_stage5.children] == list(mod.EXPECTED_CHILDREN)
    assert [c.name for c in via_stage6.children] == list(mod.EXPECTED_CHILDREN)
    assert hint["subject"] not in [c.name for c in via_stage6.children]

    # Effect keys wired via shared faulty_child_specs.
    for child in via_stage6.children:
        if isinstance(child, stage1.HeroCmdVelAction):
            assert child.effect_key is not None
            assert child.shared_state is shared_b2


def test_offline_repaired_run_succeeds_and_writes_effects(stage6) -> None:
    mod, stage1, _s5, diag_path, tmp_path = stage6
    root, shared, hint = mod.build_repaired_for_execution(
        diagnosis_path=diag_path
    )
    for child in root.children:
        if isinstance(child, stage1.HeroCmdVelAction):
            child.pub = MagicMock()
            child.duration = 0.0

    status = mod.run_repaired_offline(root)
    assert status == "SUCCESS"
    assert shared.get(stage1.EFFECT_LEG1_DONE) is True
    assert shared.get(stage1.EFFECT_AFTER_FIRST_TURN) is True
    assert shared.get(stage1.EFFECT_AFTER_SECOND_TURN) is True
    assert shared.get(stage1.EFFECT_LEG2_DONE) is True

    out_path = tmp_path / "hero_stage6_repaired_outcome.json"
    outcome = mod.write_outcome(
        hint=hint,
        final_status=status,
        shared_state=shared,
        child_names=[c.name for c in root.children],
        path=out_path,
    )
    loaded = json.loads(out_path.read_text(encoding="utf-8"))
    assert loaded["expected_success"] is True
    assert loaded["removed_node"] == "heading_check"
    assert loaded["effects_present"][stage1.EFFECT_LEG2_DONE] is True
    assert outcome["child_names"] == list(mod.EXPECTED_CHILDREN)
