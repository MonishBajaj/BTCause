from __future__ import annotations

from btrace.shared.data_types import (
    BlackboardDelta,
    BlackboardReadRef,
    ChangePoint,
    FailureNode,
    FrequentPattern,
    NodeEvent,
    TickRecord,
)
from btrace.step3_causal_graph import CausalGraphBuilder
from btrace.step4_causality_testing import HalpernPearlTester, build_chain_ordering
from btrace.step5_explanation import Explainer


def _simple_bt() -> tuple[list[TickRecord], dict[str, FailureNode]]:
    records: list[TickRecord] = []
    for t in range(10):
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


def _data_dependency_bt() -> tuple[list[TickRecord], dict[str, FailureNode]]:
    records: list[TickRecord] = []
    for t in range(8):
        if t < 2:
            events = [
                NodeEvent("PlanPath", "Action", "SUCCESS"),
                NodeEvent("FollowPath", "Action", "RUNNING"),
                NodeEvent("root_sequence", "Sequence", "RUNNING"),
            ]
            updates = [BlackboardDelta(tick=t, key="waypoints", old_value=None, new_value=[1, 2], writer_node="PlanPath")]
            reads = [BlackboardReadRef(node_name="FollowPath", key="waypoints")]
        else:
            events = [
                NodeEvent("PlanPath", "Action", "FAILURE"),
                NodeEvent("FollowPath", "Action", "FAILURE"),
                NodeEvent("root_sequence", "Sequence", "FAILURE"),
            ]
            updates = []
            reads = [BlackboardReadRef(node_name="FollowPath", key="waypoints")]
        records.append(TickRecord(tick=t, node_events=events, control_flow=[], blackboard_updates=updates, blackboard_reads=reads))
    structure_map = {
        "PlanPath": FailureNode("PlanPath", -1, "Action", 1, 0, 3, "root_sequence", "Sequence", [], ["waypoints"]),
        "FollowPath": FailureNode("FollowPath", -1, "Action", 1, 1, 3, "root_sequence", "Sequence", ["waypoints"], []),
        "GrabItem": FailureNode("GrabItem", -1, "Action", 1, 2, 3, "root_sequence", "Sequence", [], []),
        "root_sequence": FailureNode("root_sequence", -1, "Sequence", 0, 0, 1, None, None, [], []),
    }
    return records, structure_map


def _run_explainer(
    tick_records: list[TickRecord],
    structure_map: dict[str, FailureNode],
    patterns: list[FrequentPattern] | None = None,
    changepoints: list[ChangePoint] | None = None,
):
    cg = CausalGraphBuilder().build(tick_records, structure_map)
    tester = HalpernPearlTester(tick_records, structure_map, root_node_name="root_sequence", use_legacy_propagation=True)
    causality_results = tester.test_all_candidates(list(cg.failure_nodes))
    confirmed = [fn for fn in cg.failure_nodes if any(r.is_actual_cause and r.node_name == fn.node_name for r in causality_results)]
    chain = build_chain_ordering(cg.graph, confirmed)
    explanation = Explainer(
        tick_records=tick_records,
        structure_map=structure_map,
        causality_results=causality_results,
        causal_graph=cg,
        chain_ordering=chain,
        patterns=patterns or [],
        changepoints=changepoints or [],
    ).explain_mission()
    return explanation, cg


def test_success_mission_explanation() -> None:
    records = [
        TickRecord(
            tick=t,
            node_events=[NodeEvent("A", "Action", "SUCCESS"), NodeEvent("root_sequence", "Sequence", "SUCCESS")],
            control_flow=[],
        )
        for t in range(5)
    ]
    smap = {
        "A": FailureNode("A", -1, "Action", 1, 0, 1, "root_sequence", "Sequence", [], []),
        "root_sequence": FailureNode("root_sequence", -1, "Sequence", 0, 0, 1, None, None, [], []),
    }
    explanation, _ = _run_explainer(records, smap)
    assert explanation.mission_outcome == "SUCCESS"
    assert explanation.root_cause is None
    assert all(row["failure_count"] == 0 for row in explanation.node_summaries)


def test_root_cause_identified() -> None:
    records, smap = _simple_bt()
    explanation, _ = _run_explainer(records, smap)
    assert explanation.root_cause is not None
    assert explanation.root_cause["node_name"] == "MoveToGoal"
    assert explanation.root_cause["responsibility"] == 1.0


def test_causal_chain_matches_graph() -> None:
    records, smap = _simple_bt()
    explanation, cg = _run_explainer(records, smap)
    for link in explanation.causal_chain:
        assert cg.graph is not None
        assert cg.graph.has_edge(link["from_node"], link["to_node"])


def test_timeline_flags_first_failure() -> None:
    records, smap = _simple_bt()
    explanation, _ = _run_explainer(records, smap)
    assert any(item.get("tick") == 5 and item.get("significance") == "first_failure" for item in explanation.timeline)


def test_failure_classification_one_time() -> None:
    records = []
    for t in range(8):
        status = "FAILURE" if t == 5 else "SUCCESS"
        records.append(
            TickRecord(
                tick=t,
                node_events=[NodeEvent("A", "Action", status), NodeEvent("root_sequence", "Sequence", status)],
                control_flow=[],
            )
        )
    smap = {
        "A": FailureNode("A", -1, "Action", 1, 0, 1, "root_sequence", "Sequence", [], []),
        "root_sequence": FailureNode("root_sequence", -1, "Sequence", 0, 0, 1, None, None, [], []),
    }
    explanation, _ = _run_explainer(records, smap)
    assert explanation.temporal_context["failure_classification"] == "one_time"


def test_failure_classification_intermittent() -> None:
    fail_ticks = {5, 12}
    records = []
    for t in range(15):
        status = "FAILURE" if t in fail_ticks else "SUCCESS"
        records.append(
            TickRecord(
                tick=t,
                node_events=[NodeEvent("A", "Action", status), NodeEvent("root_sequence", "Sequence", status)],
                control_flow=[],
            )
        )
    smap = {
        "A": FailureNode("A", -1, "Action", 1, 0, 1, "root_sequence", "Sequence", [], []),
        "root_sequence": FailureNode("root_sequence", -1, "Sequence", 0, 0, 1, None, None, [], []),
    }
    explanation, _ = _run_explainer(records, smap)
    assert explanation.temporal_context["failure_classification"] == "intermittent"


def test_failure_classification_escalating() -> None:
    fail_ticks = {5, 8, 12, 13, 14}
    records = []
    for t in range(15):
        status = "FAILURE" if t in fail_ticks else "SUCCESS"
        records.append(
            TickRecord(
                tick=t,
                node_events=[NodeEvent("A", "Action", status), NodeEvent("root_sequence", "Sequence", status)],
                control_flow=[],
            )
        )
    smap = {
        "A": FailureNode("A", -1, "Action", 1, 0, 1, "root_sequence", "Sequence", [], []),
        "root_sequence": FailureNode("root_sequence", -1, "Sequence", 0, 0, 1, None, None, [], []),
    }
    explanation, _ = _run_explainer(records, smap)
    assert explanation.temporal_context["failure_classification"] == "escalating"


def test_node_summaries_accurate() -> None:
    records, smap = _simple_bt()
    explanation, _ = _run_explainer(records, smap)
    for row in explanation.node_summaries:
        assert (
            row["success_count"] + row["failure_count"] + row["running_count"] == row["total_ticks_active"]
        )


def test_blackboard_narrative_present() -> None:
    records, smap = _data_dependency_bt()
    explanation, _ = _run_explainer(
        records,
        smap,
        patterns=[FrequentPattern(pattern=[("PlanPath", None, "FAILURE")], support=3, tick_ranges=[(0, 2)])],
        changepoints=[ChangePoint(tick=2, magnitude=0.8, before_mean=0.0, after_mean=1.0)],
    )
    assert any("waypoints" in line for line in explanation.blackboard_narrative)


def test_no_speculative_language() -> None:
    records, smap = _simple_bt()
    explanation, _ = _run_explainer(records, smap)
    banned = ["likely", "probably", "might", "suggests", "possibly", "perhaps", "appears to"]
    text = " ".join(
        [
            str(explanation.root_cause),
            str(explanation.causal_chain),
            str(explanation.timeline),
            str(explanation.temporal_context),
            " ".join(explanation.blackboard_narrative),
        ]
    ).lower()
    assert all(word not in text for word in banned)
