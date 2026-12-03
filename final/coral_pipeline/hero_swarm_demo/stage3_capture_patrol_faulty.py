#!/usr/bin/env python3
"""
Stage 3 (patrol) — capture real tick records from the faulty 3-checkpoint tree.

Same structure as ``stage3_capture_faulty_run.py``, pointed at
``stage_patrol_faulty.build_faulty_tree`` instead of Stage 2.

Output (under hero_swarm_demo/captures/):
  - hero_patrol_tick_records.json
  - hero_patrol_structure_map.json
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
from stage_patrol_faulty import build_faulty_tree  # noqa: E402

CAPTURE_DIR = _DEMO / "captures"
TICK_RECORDS_PATH = CAPTURE_DIR / "hero_patrol_tick_records.json"
STRUCTURE_MAP_PATH = CAPTURE_DIR / "hero_patrol_structure_map.json"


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


def _setup_tree(root: Any, ros_node: Any = None) -> None:
    """py_trees version-tolerant leaf setup (same as Stage-1 dry-run driver)."""
    if ros_node is None:
        root.setup_with_descendants()
        return
    try:
        root.setup_with_descendants(node=ros_node)
        needs_retry = any(
            getattr(beh, "pub", "missing") is None
            for beh in root.iterate()
            if hasattr(beh, "pub")
        )
        if not needs_retry:
            return
    except TypeError:
        pass
    root.setup_with_descendants()
    for beh in root.iterate():
        beh.setup(node=ros_node)


def capture_faulty_run(
    *,
    shared_state: Optional[Dict[str, Any]] = None,
    setup_tree: bool = True,
    tick_hz: float = 50.0,
    use_ros: bool = True,
    ros_node: Any = None,
) -> Tuple[List[Any], Dict[str, Any], Any]:
    """
    Run the faulty patrol tree once and return (tick_records, structure_map, root).

    ``use_ros=False`` is for offline tests (no rclpy loop). Pass
    ``ros_node`` when ``use_ros=True`` so leaves can create publishers.
    """
    if shared_state is None:
        shared_state = {}

    root = build_faulty_tree(shared_state)
    if setup_tree:
        _setup_tree(root, ros_node=ros_node if use_ros else None)

    logger = EnhancedExecutionLogger(shared_blackboard=shared_state)
    tick_idx = 0
    period = 1.0 / tick_hz if tick_hz > 0 else 0.02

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
        for tick_idx in range(500):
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
    node = rclpy.create_node("btcause_patrol_stage3_capture")

    print(f"Capturing a real faulty patrol run, topic: {TOPIC_NAME}")
    shared_state: Dict[str, Any] = {}
    tick_records, structure_map, root = capture_faulty_run(
        shared_state=shared_state, use_ros=True, ros_node=node
    )

    write_capture_artifacts(tick_records, structure_map)

    print(f"Run finished with status: {root.status}")
    print(f"shared_state: {shared_state}")
    print(f"Saved {len(tick_records)} tick records -> {TICK_RECORDS_PATH}")
    print(f"Saved structure map ({len(structure_map)} nodes) -> {STRUCTURE_MAP_PATH}")
    print("This is the real evidence Stage 4 (patrol) will feed into BTCause.")

    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
