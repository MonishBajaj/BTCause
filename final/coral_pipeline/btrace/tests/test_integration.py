from __future__ import annotations

from btrace.shared.data_types import (
    BlackboardDelta,
    BlackboardReadRef,
    FailureNode,
    NodeEvent,
    TickRecord,
)
from btrace.runner import BTRACERunner


def _simple_bt_20() -> tuple[list[TickRecord], dict[str, FailureNode]]:
    records = []
    for t in range(20):
        status = "SUCCESS" if t < 5 else "FAILURE"
        records.append(
            TickRecord(
                tick=t,
                node_events=[
                    NodeEvent("MoveToGoal", "Action", status),
                    NodeEvent("PickUpItem", "Action", "RUNNING"),
                    NodeEvent("root_sequence", "Sequence", status),
                ],
                control_flow=[],
            )
        )
    structure_map = {
        "MoveToGoal": FailureNode("MoveToGoal", -1, "Action", 1, 0, 2, "root_sequence", "Sequence", [], []),
        "PickUpItem": FailureNode("PickUpItem", -1, "Action", 1, 1, 2, "root_sequence", "Sequence", [], []),
        "root_sequence": FailureNode("root_sequence", -1, "Sequence", 0, 0, 1, None, None, [], []),
    }
    return records, structure_map


def _data_dependency_bt_20() -> tuple[list[TickRecord], dict[str, FailureNode]]:
    records = []
    for t in range(20):
        if t < 2:
            events = [
                NodeEvent("PlanPath", "Action", "SUCCESS"),
                NodeEvent("FollowPath", "Action", "RUNNING"),
                NodeEvent("root_sequence", "Sequence", "RUNNING"),
            ]
            updates = [BlackboardDelta(tick=t, key="waypoints", old_value=None, new_value=[1, 2], writer_node="PlanPath")]
            reads = [BlackboardReadRef("FollowPath", "waypoints")]
        else:
            events = [
                NodeEvent("PlanPath", "Action", "FAILURE"),
                NodeEvent("FollowPath", "Action", "FAILURE"),
                NodeEvent("root_sequence", "Sequence", "FAILURE"),
            ]
            updates = []
            reads = [BlackboardReadRef("FollowPath", "waypoints")]
        records.append(
            TickRecord(
                tick=t,
                node_events=events,
                control_flow=[],
                blackboard_updates=updates,
                blackboard_reads=reads,
                blackboard_state={"phase": "demo", "tick": t},
            )
        )
    structure_map = {
        "PlanPath": FailureNode("PlanPath", -1, "Action", 1, 0, 3, "root_sequence", "Sequence", [], ["waypoints"]),
        "FollowPath": FailureNode("FollowPath", -1, "Action", 1, 1, 3, "root_sequence", "Sequence", ["waypoints"], []),
        "GrabItem": FailureNode("GrabItem", -1, "Action", 1, 2, 3, "root_sequence", "Sequence", [], []),
        "root_sequence": FailureNode("root_sequence", -1, "Sequence", 0, 0, 1, None, None, [], []),
    }
    return records, structure_map


def _deep_cascade_bt_20() -> tuple[list[TickRecord], dict[str, FailureNode]]:
    records = []
    for t in range(20):
        if t < 5:
            events = [
                NodeEvent("FollowPath", "Action", "SUCCESS"),
                NodeEvent("GrabItem", "Action", "RUNNING"),
                NodeEvent("PlaceItem", "Action", "RUNNING"),
                NodeEvent("root_sequence", "Sequence", "RUNNING"),
            ]
        else:
            events = [
                NodeEvent("FollowPath", "Action", "FAILURE"),
                NodeEvent("GrabItem", "Action", "FAILURE"),
                NodeEvent("PlaceItem", "Action", "FAILURE"),
                NodeEvent("root_sequence", "Sequence", "FAILURE"),
            ]
        records.append(TickRecord(tick=t, node_events=events, control_flow=[]))
    structure_map = {
        "FollowPath": FailureNode("FollowPath", -1, "Action", 1, 0, 3, "root_sequence", "Sequence", [], ["target_pose"]),
        "GrabItem": FailureNode("GrabItem", -1, "Action", 1, 1, 3, "root_sequence", "Sequence", ["target_pose"], ["grasped"]),
        "PlaceItem": FailureNode("PlaceItem", -1, "Action", 1, 2, 3, "root_sequence", "Sequence", ["grasped"], []),
        "root_sequence": FailureNode("root_sequence", -1, "Sequence", 0, 0, 1, None, None, [], []),
    }
    return records, structure_map


def test_simple_failure_end_to_end() -> None:
    tick_records, structure_map = _simple_bt_20()
    result = BTRACERunner().run(tick_records, structure_map, root_node_name="root_sequence")
    move = next(r for r in result.causality_results if r.node_name == "MoveToGoal")
    assert move.ac1_passed is True
    # Later sibling remains RUNNING; structural φ is not SUCCESS.
    assert move.ac2_passed is False
    assert move.counterfactual_method == "STRUCTURAL"
    assert result.explanation.mission_outcome == "FAILURE"


def test_data_dependency_end_to_end() -> None:
    tick_records, structure_map = _data_dependency_bt_20()
    result = BTRACERunner().run(tick_records, structure_map, root_node_name="root_sequence")
    plan = next(r for r in result.causality_results if r.node_name == "PlanPath")
    assert plan.ac1_passed is True
    # Observed FollowPath FAILURE is not erased by structural intervention.
    assert plan.ac2_passed is False
    assert result.explanation.mission_outcome == "FAILURE"


def test_deep_cascade_end_to_end() -> None:
    tick_records, structure_map = _deep_cascade_bt_20()
    result = BTRACERunner().run(tick_records, structure_map, root_node_name="root_sequence")
    assert result.explanation.mission_outcome == "FAILURE"
    assert result.causality_results


def test_success_mission_end_to_end() -> None:
    tick_records = [
        TickRecord(
            tick=t,
            node_events=[NodeEvent("A", "Action", "SUCCESS"), NodeEvent("root_sequence", "Sequence", "SUCCESS")],
            control_flow=[],
        )
        for t in range(20)
    ]
    structure_map = {
        "A": FailureNode("A", -1, "Action", 1, 0, 1, "root_sequence", "Sequence", [], []),
        "root_sequence": FailureNode("root_sequence", -1, "Sequence", 0, 0, 1, None, None, [], []),
    }
    result = BTRACERunner().run(tick_records, structure_map)
    assert result.explanation.mission_outcome == "SUCCESS"
    assert result.explanation.root_cause is None
    assert result.merit.composite == 1.0


def test_pipeline_does_not_crash() -> None:
    runner = BTRACERunner()
    smap = {"A": FailureNode("A", -1, "Action", 1, 0, 1, "root", "Sequence", [], [])}

    runner.run([], smap)

    runner.run(
        [TickRecord(tick=0, node_events=[NodeEvent("A", "Action", "SUCCESS")], control_flow=[])],
        smap,
    )

    thousand = [
        TickRecord(
            tick=t,
            node_events=[NodeEvent("A", "Action", "SUCCESS"), NodeEvent("root", "Sequence", "SUCCESS")],
            control_flow=[],
        )
        for t in range(1000)
    ]
    smap_large = {
        "A": FailureNode("A", -1, "Action", 1, 0, 1, "root", "Sequence", [], []),
        "root": FailureNode("root", -1, "Sequence", 0, 0, 1, None, None, [], []),
    }
    runner.run(thousand, smap_large)
