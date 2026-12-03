"""Unit + offline integration tests for the UGV 2D kinematic dry-run layer."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pytest

_DEMO = Path(__file__).resolve().parents[1]
if str(_DEMO) not in sys.path:
    sys.path.insert(0, str(_DEMO))

from unicycle_plant import (  # noqa: E402
    evaluate_final_pose,
    simulate_twist_segments,
    stage1_expected_final_pose,
    stage1_expected_waypoints,
    stage1_open_loop_segments,
    wrap_angle,
)


def test_wrap_angle_range() -> None:
    assert -math.pi < wrap_angle(3 * math.pi) <= math.pi
    assert abs(wrap_angle(math.pi) - math.pi) < 1e-9 or abs(
        wrap_angle(math.pi) + math.pi
    ) < 1e-9


def test_straight_line_integration() -> None:
    state = simulate_twist_segments([(1.0, 0.0, 2.0)], dt=0.01)
    assert state.pose.x == pytest.approx(2.0, abs=1e-6)
    assert state.pose.y == pytest.approx(0.0, abs=1e-6)
    assert state.pose.theta == pytest.approx(0.0, abs=1e-6)


def test_pure_rotation_integration() -> None:
    state = simulate_twist_segments([(0.0, -math.pi / 2, 1.0)], dt=0.001)
    assert state.pose.x == pytest.approx(0.0, abs=1e-5)
    assert state.pose.y == pytest.approx(0.0, abs=1e-5)
    assert wrap_angle(state.pose.theta) == pytest.approx(-math.pi / 2, abs=1e-4)


def test_stage1_open_loop_reaches_expected_final() -> None:
    """Known-good clean sequence → expected final pose (offline, no ROS)."""
    expected = stage1_expected_final_pose()
    state = simulate_twist_segments(stage1_open_loop_segments(), dt=0.01)
    report = evaluate_final_pose(
        state.pose, expected, position_tol_m=0.05, heading_tol_rad=0.20
    )
    assert report["passed"], report
    assert report["position_error_m"] < 1e-3
    assert report["heading_error_rad"] < 1e-3


def test_stage1_waypoints_progress_along_path() -> None:
    wps = stage1_expected_waypoints()
    assert len(wps) == 4
    assert wps[0].name == "after_move_straight_1"
    assert wps[0].pose.x == pytest.approx(0.3, abs=1e-9)
    # Two right turns ≈ 180° → second leg returns near origin.
    final = wps[-1].pose
    assert math.hypot(final.x, final.y) < 0.05
    assert abs(wrap_angle(final.theta + math.pi)) < 0.1


def test_stage1_constants_imported_not_duplicated() -> None:
    import stage1_hero_clean_sequence as stage1

    segs = stage1_open_loop_segments()
    assert segs[0][0] == stage1.LINEAR_SPEED
    assert segs[1][1] == -stage1.ANGULAR_SPEED
    assert segs[0][2] == stage1.STRAIGHT_DURATION


def test_dry_run_node_imports_stage1_topic_unchanged() -> None:
    import stage1_hero_clean_sequence as stage1

    assert stage1.TOPIC_NAME == "/cmd_vel"
    # Source file still has the same main entry — dry-run must not edit it.
    text = (Path(stage1.__file__)).read_text(encoding="utf-8")
    assert "def main():" in text
    assert 'TOPIC_NAME = "/cmd_vel"' in text


@pytest.mark.skipif(
    __import__("importlib").util.find_spec("rclpy") is None,
    reason="rclpy not available",
)
def test_paired_stage1_against_dry_run_success(tmp_path: Path) -> None:
    """Live ROS2: unmodified Stage-1 APIs + dry-run plant → SUCCESS + pose PASS."""
    from run_stage1_against_dry_run import run_paired_capture_status

    out = tmp_path / "hero_stage1_dry_run_result.json"
    summary = run_paired_capture_status(
        out_path=out, enable_gui=False, idle_stop_sec=0.8
    )
    assert summary["tree_status"] == "SUCCESS", summary
    assert summary["dry_run_passed"] is True, summary["dry_run"]
    assert summary["overall_passed"] is True
    assert summary["stage1_unmodified"] is True
    assert out.is_file()
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["passed"] is True
    assert payload["task"] == "stage1_clean"
    assert payload["n_cmd_vel_messages"] > 0
