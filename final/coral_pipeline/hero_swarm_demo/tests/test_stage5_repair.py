"""Offline Stage-5 repair applicator tests."""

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
def stage5(tmp_path):
    _install_ros_stubs()
    for p in (str(_CORAL), str(_DEMO)):
        if p not in sys.path:
            sys.path.insert(0, p)
    import stage2_faulty_sequence as stage2
    import stage5_apply_repair as mod

    return mod, stage2, tmp_path


def test_derived_remove_hint_roundtrip_shape(stage5) -> None:
    """Confirm on-disk JSON shape matches what Stage 4 writes."""
    mod, _stage2, tmp_path = stage5
    payload = {
        "final_causal_diagnosis": {"validation_class": "SYMBOLIC_CAUSAL_VALIDATED"},
        "derived_remove_hint": {
            "intervention_kind": "REMOVE_NODE",
            "subject": "heading_check",
            "note": "test",
        },
    }
    path = tmp_path / "hero_stage4_diagnosis.json"
    # Same serialization path Stage 4 uses (top-level key, json.dumps).
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")

    hint = mod.load_remove_hint(path)
    assert hint["intervention_kind"] == "REMOVE_NODE"
    assert hint["subject"] == "heading_check"
    assert "note" in hint


def test_null_hint_rejected(stage5) -> None:
    mod, _stage2, tmp_path = stage5
    path = tmp_path / "hero_stage4_diagnosis.json"
    path.write_text(
        json.dumps({"derived_remove_hint": None}, indent=2), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="null"):
        mod.load_remove_hint(path)


def test_repair_removes_subject_keeps_effect_keys(stage5) -> None:
    mod, stage2, _tmp = stage5
    import stage1_hero_clean_sequence as stage1

    shared: dict = {}
    hint = {
        "intervention_kind": "REMOVE_NODE",
        "subject": "heading_check",
        "note": "test",
    }
    repaired = mod.apply_remove_node_repair(hint, shared)
    names = [c.name for c in repaired.children]
    assert names == [
        "move_straight_1",
        "turn_right_1",
        "turn_right_2",
        "move_straight_2",
    ]
    assert "heading_check" not in names
    # Shared specs must preserve Stage-2 effect_key wiring (draft duplication risk).
    motion = [
        c for c in repaired.children if isinstance(c, stage1.HeroCmdVelAction)
    ]
    assert len(motion) == 4
    for child in motion:
        assert child.effect_key is not None
        assert child.shared_state is shared


def test_stage2_and_stage5_share_specs(stage5) -> None:
    mod, stage2, _tmp = stage5
    # Stage 5 imports the same function object from stage2.
    assert mod.faulty_child_specs is stage2.faulty_child_specs
    shared: dict = {}
    assert [n for n, _ in stage2.faulty_child_specs(shared)] == [
        "move_straight_1",
        "turn_right_1",
        "turn_right_2",
        "heading_check",
        "move_straight_2",
    ]


def test_unknown_subject_raises(stage5) -> None:
    mod, _stage2, _tmp = stage5
    with pytest.raises(ValueError, match="does not match"):
        mod.apply_remove_node_repair(
            {"intervention_kind": "REMOVE_NODE", "subject": "nope"}, {}
        )
