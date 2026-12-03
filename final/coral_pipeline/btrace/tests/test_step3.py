from __future__ import annotations

from btrace.shared.data_types import FailureNode, NodeEvent, TickRecord
from btrace.step3_causal_graph import CausalGraphBuilder
from btrace.step3_causal_graph.failure_collector import (
    build_failure_nodes,
    collect_failure_events,
    inject_blocked_siblings,
)


def _simple_bt_records() -> tuple[list[TickRecord], dict[str, FailureNode]]:
    records: list[TickRecord] = []
    for t in range(10):
        if t < 5:
            events = [
                NodeEvent("MoveToGoal", "Action", "SUCCESS"),
                NodeEvent("RootSequence", "Sequence", "SUCCESS"),
            ]
        else:
            events = [
                NodeEvent("MoveToGoal", "Action", "FAILURE"),
                NodeEvent("RootSequence", "Sequence", "FAILURE"),
            ]
        records.append(TickRecord(tick=t, node_events=events, control_flow=[]))

    structure_map = {
        "MoveToGoal": FailureNode(
            node_name="MoveToGoal",
            tick=-1,
            node_type="Action",
            depth=1,
            child_index=1,
            sibling_count=3,
            parent_name="RootSequence",
            parent_type="Sequence",
            blackboard_reads=[],
            blackboard_writes=[],
        ),
        "PickUpItem": FailureNode(
            node_name="PickUpItem",
            tick=-1,
            node_type="Action",
            depth=1,
            child_index=2,
            sibling_count=3,
            parent_name="RootSequence",
            parent_type="Sequence",
            blackboard_reads=[],
            blackboard_writes=[],
        ),
        "RootSequence": FailureNode(
            node_name="RootSequence",
            tick=-1,
            node_type="Sequence",
            depth=0,
            child_index=0,
            sibling_count=1,
            parent_name=None,
            parent_type=None,
            blackboard_reads=[],
            blackboard_writes=[],
        ),
    }
    return records, structure_map


def _data_dependency_bt_records() -> tuple[list[TickRecord], dict[str, FailureNode]]:
    records: list[TickRecord] = []
    for t in range(8):
        if t < 2:
            events = [NodeEvent("PlanPath", "Action", "SUCCESS")]
        else:
            events = [
                NodeEvent("PlanPath", "Action", "FAILURE"),
                NodeEvent("FollowPath", "Action", "FAILURE"),
                NodeEvent("RootSequence", "Sequence", "FAILURE"),
            ]
        records.append(TickRecord(tick=t, node_events=events, control_flow=[]))

    structure_map = {
        "PlanPath": FailureNode(
            node_name="PlanPath",
            tick=-1,
            node_type="Action",
            depth=1,
            child_index=0,
            sibling_count=3,
            parent_name="RootSequence",
            parent_type="Sequence",
            blackboard_reads=[],
            blackboard_writes=["waypoints"],
        ),
        "FollowPath": FailureNode(
            node_name="FollowPath",
            tick=-1,
            node_type="Action",
            depth=1,
            child_index=1,
            sibling_count=3,
            parent_name="RootSequence",
            parent_type="Sequence",
            blackboard_reads=["waypoints"],
            blackboard_writes=[],
        ),
        "GrabItem": FailureNode(
            node_name="GrabItem",
            tick=-1,
            node_type="Action",
            depth=1,
            child_index=2,
            sibling_count=3,
            parent_name="RootSequence",
            parent_type="Sequence",
            blackboard_reads=[],
            blackboard_writes=[],
        ),
        "RootSequence": FailureNode(
            node_name="RootSequence",
            tick=-1,
            node_type="Sequence",
            depth=0,
            child_index=0,
            sibling_count=1,
            parent_name=None,
            parent_type=None,
            blackboard_reads=[],
            blackboard_writes=[],
        ),
    }
    return records, structure_map


def test_direct_failure_collected() -> None:
    tick_records, structure_map = _simple_bt_records()
    failure_ticks = collect_failure_events(tick_records, structure_map)
    assert "MoveToGoal" in failure_ticks
    assert failure_ticks["MoveToGoal"] == 5


def test_blocked_sibling_injected() -> None:
    tick_records, structure_map = _simple_bt_records()
    failure_ticks = collect_failure_events(tick_records, structure_map)
    enriched = inject_blocked_siblings(
        failure_ticks=failure_ticks,
        structure_map=structure_map,
        max_tick=max(r.tick for r in tick_records),
    )
    assert "PickUpItem" in enriched
    assert enriched["PickUpItem"] == max(r.tick for r in tick_records) + 1


def test_structural_edge_created() -> None:
    tick_records, structure_map = _simple_bt_records()
    result = CausalGraphBuilder().build(tick_records, structure_map)
    assert result.graph is not None
    assert result.graph.has_edge("MoveToGoal", "PickUpItem")
    evidence = result.edge_evidence[("MoveToGoal", "PickUpItem")]
    assert evidence["criterion2"]["structural_block"] is True


def test_data_edge_created() -> None:
    tick_records, structure_map = _data_dependency_bt_records()
    result = CausalGraphBuilder().build(tick_records, structure_map)
    assert result.graph is not None

    has_plan_follow = result.graph.has_edge("PlanPath", "FollowPath")
    has_follow_grab = result.graph.has_edge("FollowPath", "GrabItem")
    assert has_plan_follow or has_follow_grab

    if has_plan_follow:
        ev = result.edge_evidence[("PlanPath", "FollowPath")]
        assert "waypoints" in ev["shared_keys"]


def test_no_edge_without_mechanism() -> None:
    builder = CausalGraphBuilder()
    fa = FailureNode("A", 1, "Action", 0, 0, 1, None, None, [], [])
    fb = FailureNode("B", 2, "Action", 0, 0, 1, "OtherParent", "Sequence", [], [])
    assert builder._try_edge(fa, fb, {}) is None


def test_three_criteria_all_required() -> None:
    builder = CausalGraphBuilder()

    # Temporal holds, but no mechanism -> no edge.
    fa = FailureNode("N1", 1, "Action", 0, 0, 1, "P1", "Sequence", [], [])
    fb = FailureNode("N2", 2, "Action", 0, 0, 1, "P2", "Sequence", [], [])
    assert builder._try_edge(fa, fb, {}) is None

    # Mechanism holds (shared parent sequence), but temporal fails -> no edge.
    fa_late = FailureNode("N3", 10, "Action", 0, 0, 2, "P3", "Sequence", [], [])
    fb_early = FailureNode("N4", 5, "Action", 0, 1, 2, "P3", "Sequence", [], [])
    assert builder._try_edge(fa_late, fb_early, {}) is None
