"""Offline Stage-4 diagnosis tests (synthetic capture, no ROS)."""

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
def capture_dir(tmp_path):
    _install_ros_stubs()
    for p in (str(_CORAL), str(_DEMO)):
        if p not in sys.path:
            sys.path.insert(0, p)

    import stage1_hero_clean_sequence as stage1
    import stage3_capture_faulty_run as stage3
    from stage2_faulty_sequence import build_faulty_tree

    stage1.STRAIGHT_DURATION = 0.0
    stage1.TURN_DURATION = 0.0

    shared: dict = {}
    tree = build_faulty_tree(shared)
    for child in tree.children:
        if isinstance(child, stage1.HeroCmdVelAction):
            child.pub = MagicMock()
            child.duration = 0.0

    logger = stage3.EnhancedExecutionLogger(shared_blackboard=shared)
    for tick_idx in range(20):
        logger.start_tick(tick_idx)
        tree.tick_once()
        for node in stage3.walk_deterministic(tree):
            logger.visit_node(node)
        logger.end_tick()
        if tree.status.name in {"SUCCESS", "FAILURE"}:
            break

    records = logger.get_tick_records()
    smap = stage3.build_structure_map(tree)
    smap = stage3.enrich_structure_map_from_runtime(smap, records)

    out = tmp_path / "captures"
    out.mkdir()
    tick_path = out / "hero_stage2_tick_records.json"
    map_path = out / "hero_stage2_structure_map.json"
    stage3.write_capture_artifacts(records, smap, tick_path=tick_path, map_path=map_path)
    return out, stage3


def test_stage4_api_and_fields(capture_dir) -> None:
    cap, _stage3 = capture_dir
    import stage4_diagnose_from_capture as stage4

    ticks, smap = stage4.load_capture(
        tick_path=cap / "hero_stage2_tick_records.json",
        map_path=cap / "hero_stage2_structure_map.json",
    )
    assert ticks
    assert "heading_check" in smap

    payload = stage4.run_diagnosis(ticks, smap, verbose=False)
    final = payload["final_causal_diagnosis"]

    # Real FinalCausalDiagnosis fields — not the draft names.
    assert "validation_class" in final
    assert "primary_root_cause" in final
    assert "final_status" not in final
    assert "confirmed_root_cause" not in final
    assert "structural_interventions" not in final

    assert "field_map_note" in payload
    # Pipeline produced structured intermediates.
    assert "gap_analysis" in payload
    assert isinstance(payload["hypotheses"], list)


def test_empty_legacy_causality_is_safe(capture_dir) -> None:
    """CausalEvidenceReconciler.build([], semantic) must not require legacy rows."""
    cap, _ = capture_dir
    import stage4_diagnose_from_capture as stage4

    ticks, smap = stage4.load_capture(
        tick_path=cap / "hero_stage2_tick_records.json",
        map_path=cap / "hero_stage2_structure_map.json",
    )
    payload = stage4.run_diagnosis(ticks, smap, verbose=False)
    ledger = payload["ledger"]
    assert "entries" in ledger
    # May be empty if no AC actual causes; must still be a well-formed dict.
    assert isinstance(ledger["entries"], list)
