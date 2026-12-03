"""Synthetic single-agent BT scenarios for BTrace tests."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Dict, List, Tuple

from btrace.shared.data_types import (
    BlackboardDelta,
    BlackboardReadRef,
    ControlFlowEntry,
    FailureNode,
    NodeEvent,
    TickRecord,
)


def _record(tick: int, bb_state: Dict[str, object]) -> TickRecord:
    node_events: List[NodeEvent] = []
    control_flow: List[ControlFlowEntry] = []
    updates: List[BlackboardDelta] = []

    if tick == 1:
        old_value = bb_state.get("target_item")
        bb_state["target_item"] = "item_42"
        updates.append(
            BlackboardDelta(
                tick=1,
                key="target_item",
                old_value=old_value,
                new_value="item_42",
                writer_node="environment_init",
            )
        )

    if tick <= 9:
        node_events.extend(
            [
                NodeEvent("NavigateToShelf", "Action", "RUNNING"),
                NodeEvent("robot_0_root_sequence", "Sequence", "RUNNING"),
            ]
        )
        control_flow.append(
            ControlFlowEntry(
                composite_name="robot_0_root_sequence",
                composite_type="Sequence",
                children=["NavigateToShelf", "PickItem", "PlaceOnConveyor"],
                final_status="RUNNING",
            )
        )
    elif tick == 10:
        old_value = bb_state.get("agent_at_shelf")
        bb_state["agent_at_shelf"] = True
        updates.append(
            BlackboardDelta(
                tick=tick,
                key="agent_at_shelf",
                old_value=old_value,
                new_value=True,
                writer_node="NavigateToShelf",
            )
        )
        node_events.extend(
            [
                NodeEvent("NavigateToShelf", "Action", "SUCCESS"),
                NodeEvent("PickItem", "Action", "RUNNING"),
                NodeEvent("robot_0_root_sequence", "Sequence", "RUNNING"),
            ]
        )
        control_flow.append(
            ControlFlowEntry(
                composite_name="robot_0_root_sequence",
                composite_type="Sequence",
                children=["NavigateToShelf", "PickItem", "PlaceOnConveyor"],
                final_status="RUNNING",
            )
        )
    elif 11 <= tick <= 22:
        node_events.extend(
            [
                NodeEvent("PickItem", "Action", "RUNNING"),
                NodeEvent("robot_0_root_sequence", "Sequence", "RUNNING"),
            ]
        )
        control_flow.append(
            ControlFlowEntry(
                composite_name="robot_0_root_sequence",
                composite_type="Sequence",
                children=["NavigateToShelf", "PickItem", "PlaceOnConveyor"],
                final_status="RUNNING",
            )
        )
    else:
        node_events.extend(
            [
                NodeEvent("PickItem", "Action", "FAILURE"),
                NodeEvent("robot_0_root_sequence", "Sequence", "FAILURE"),
            ]
        )
        control_flow.append(
            ControlFlowEntry(
                composite_name="robot_0_root_sequence",
                composite_type="Sequence",
                children=["NavigateToShelf", "PickItem", "PlaceOnConveyor"],
                final_status="FAILURE",
                failed_child="PickItem",
            )
        )

    reads: List[BlackboardReadRef] = []
    if tick >= 10:
        reads = [
            BlackboardReadRef("PickItem", "agent_at_shelf"),
            BlackboardReadRef("PickItem", "target_item"),
        ]

    return TickRecord(
        tick=tick,
        node_events=node_events,
        control_flow=control_flow,
        blackboard_state=dict(bb_state),
        blackboard_updates=updates,
        blackboard_reads=reads,
    )


def generate_scenario(num_ticks: int = 100) -> Tuple[List[TickRecord], Dict[str, object]]:
    blackboard: Dict[str, object] = {}
    records: List[TickRecord] = []
    for tick in range(1, num_ticks + 1):
        records.append(_record(tick=tick, bb_state=blackboard))

    ground_truth: Dict[str, object] = {
        "true_root_cause": {
            "node_name": "PickItem",
            "tick": 23,
            "missing_write": "carrying_item",
        },
    }

    return records, ground_truth


def generate_structure_map() -> Dict[str, FailureNode]:
    return {
        "NavigateToShelf": FailureNode(
            node_name="NavigateToShelf",
            tick=-1,
            node_type="Action",
            depth=1,
            parent_name="robot_0_root_sequence",
            parent_type="Sequence",
            child_index=0,
            sibling_count=3,
            blackboard_reads=["target_shelf_id"],
            blackboard_writes=["agent_at_shelf"],
        ),
        "PickItem": FailureNode(
            node_name="PickItem",
            tick=23,
            node_type="Action",
            depth=1,
            parent_name="robot_0_root_sequence",
            parent_type="Sequence",
            child_index=1,
            sibling_count=3,
            blackboard_reads=["agent_at_shelf", "target_item"],
            blackboard_writes=["carrying_item"],
        ),
        "PlaceOnConveyor": FailureNode(
            node_name="PlaceOnConveyor",
            tick=-1,
            node_type="Action",
            depth=1,
            parent_name="robot_0_root_sequence",
            parent_type="Sequence",
            child_index=2,
            sibling_count=3,
            blackboard_reads=["carrying_item"],
            blackboard_writes=["items_delivered"],
        ),
    }


def save_scenario(path: Path) -> None:
    tick_records, ground_truth = generate_scenario()
    payload = {
        "tick_records": [asdict(record) for record in tick_records],
        "ground_truth": ground_truth,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def save_structure_map(path: Path) -> None:
    structure_map = generate_structure_map()
    payload = {node_name: asdict(failure_node) for node_name, failure_node in structure_map.items()}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
