"""
Stage 3 — capture real tick records, ROS2 port.

Wires EnhancedExecutionLogger around stage2's build_faulty_tree(),
using the explicit start_tick / tick / visit_node / end_tick loop
confirmed against:
  coral_pipeline/btrace/step1_tick_capture/execution_logger.py

The logger itself has no ROS dependency (duck-typed over the tree).
Only the execution loop around it changed (rclpy vs rospy).

Verified against current scaffold:
  - tick_records_to_dict — execution_logger.py (NOT a serialization module)
  - enrich_structure_map_from_runtime(structure_map, tick_records)
  - structure_map_to_dict — local helper here via dataclasses.asdict
  - No HOSTNAME / HERO_HOSTNAME guard: this UGV uses flat /cmd_vel

Output (under hero_swarm_demo/captures/):
  - hero_stage2_tick_records.json
  - hero_stage2_structure_map.json
"""

from __future__ import annotations

import json
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import py_trees
import rclpy

_DEMO = Path(__file__).resolve().parent
_CORAL = _DEMO.parent
if str(_DEMO) not in sys.path:
    sys.path.insert(0, str(_DEMO))
if str(_CORAL) not in sys.path:
    sys.path.insert(0, str(_CORAL))

from btrace.step1_tick_capture.execution_logger import (  # noqa: E402
    EnhancedExecutionLogger,
    tick_records_to_dict,
)
from btrace.step1_tick_capture.structure_extractor import (  # noqa: E402
    build_structure_map,
    enrich_structure_map_from_runtime,
)
from stage1_hero_clean_sequence import TOPIC_NAME  # noqa: E402
from stage2_faulty_sequence import build_faulty_tree  # noqa: E402

CAPTURE_DIR = _DEMO / "captures"
TICK_RECORDS_PATH = CAPTURE_DIR / "hero_stage2_tick_records.json"
STRUCTURE_MAP_PATH = CAPTURE_DIR / "hero_stage2_structure_map.json"


def walk_deterministic(node: Any) -> Iterable[Any]:
    """Deterministic pre-order walk matching structure_map walk order."""
    yield node
    for child in getattr(node, "children", []) or []:
        yield from walk_deterministic(child)


def structure_map_to_dict(structure_map: Dict[str, Any]) -> Dict[str, Any]:
    """Serialize FailureNode values without default=str mangling."""
    out: Dict[str, Any] = {}
    for name, node in structure_map.items():
        out[str(name)] = asdict(node) if hasattr(node, "__dataclass_fields__") else node
    return out


def capture_faulty_run(
    *,
    shared_state: Optional[Dict[str, Any]] = None,
    setup_tree: bool = True,
    tick_hz: float = 10.0,
    use_ros: bool = True,
    ros_node: Any = None,
) -> Tuple[List[Any], Dict[str, Any], Any]:
    """
    Run the faulty tree once and return (tick_records, structure_map, root).

    ``use_ros=False`` is for offline tests (no rclpy loop). Pass
    ``ros_node`` when ``use_ros=True`` so leaves can create publishers.
    """
    if shared_state is None:
        shared_state = {}

    root = build_faulty_tree(shared_state)
    if setup_tree:
        if ros_node is not None:
            root.setup_with_descendants(node=ros_node)
        else:
            root.setup_with_descendants()

    logger = EnhancedExecutionLogger(shared_blackboard=shared_state)
    tick_idx = 0
    period = 1.0 / tick_hz if tick_hz > 0 else 0.1

    if use_ros:
        while rclpy.ok():
            logger.start_tick(tick_idx)
            root.tick_once()
            for node in walk_deterministic(root):
                logger.visit_node(node)
            logger.end_tick()
            print(f"  tick {tick_idx} -> {root.status}")
            if root.status in (
                py_trees.common.Status.SUCCESS,
                py_trees.common.Status.FAILURE,
            ):
                break
            tick_idx += 1
            time.sleep(period)
    else:
        # Offline / unit: bounded ticks until terminal status.
        for tick_idx in range(200):
            logger.start_tick(tick_idx)
            root.tick_once()
            for node in walk_deterministic(root):
                logger.visit_node(node)
            logger.end_tick()
            if root.status in (
                py_trees.common.Status.SUCCESS,
                py_trees.common.Status.FAILURE,
            ):
                break

    tick_records = logger.get_tick_records()
    structure_map = build_structure_map(root)
    structure_map = enrich_structure_map_from_runtime(structure_map, tick_records)
    return tick_records, structure_map, root


def write_capture_artifacts(
    tick_records: List[Any],
    structure_map: Dict[str, Any],
    *,
    tick_path: Path = TICK_RECORDS_PATH,
    map_path: Path = STRUCTURE_MAP_PATH,
) -> None:
    tick_path.parent.mkdir(parents=True, exist_ok=True)
    map_path.parent.mkdir(parents=True, exist_ok=True)
    with tick_path.open("w", encoding="utf-8") as f:
        json.dump(tick_records_to_dict(tick_records), f, indent=2)
    with map_path.open("w", encoding="utf-8") as f:
        json.dump(structure_map_to_dict(structure_map), f, indent=2)


def main() -> None:
    rclpy.init()
    node = rclpy.create_node("btcause_hero_demo_stage3_capture")

    print(f"Capturing a real faulty run, topic: {TOPIC_NAME}")
    shared_state: Dict[str, Any] = {}
    tick_records, structure_map, root = capture_faulty_run(
        shared_state=shared_state, use_ros=True, ros_node=node
    )

    write_capture_artifacts(tick_records, structure_map)

    print(f"Run finished with status: {root.status}")
    print(f"shared_state: {shared_state}")
    print(f"Saved {len(tick_records)} tick records -> {TICK_RECORDS_PATH}")
    print(f"Saved structure map ({len(structure_map)} nodes) -> {STRUCTURE_MAP_PATH}")
    print("This is the real evidence Stage 4 will feed into BTCause.")

    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
