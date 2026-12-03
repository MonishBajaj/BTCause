from __future__ import annotations

import networkx as nx

from btrace.shared.data_types import FailureNode, NodeEvent, TickRecord
from btrace.step3_causal_graph import CausalGraphBuilder
from btrace.step4_causality_testing import HalpernPearlTester, build_chain_ordering


def _simple_bt() -> tuple[list[TickRecord], dict[str, FailureNode]]:
    records: list[TickRecord] = []
    for t in range(10):
        status = "SUCCESS" if t < 5 else "FAILURE"
        records.append(
            TickRecord(
                tick=t,
                node_events=[
                    NodeEvent("MoveToGoal", "Action", status),
                    NodeEvent("PickUpItem", "Action", "RUNNING" if t < 5 else "RUNNING"),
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
        else:
            events = [
                NodeEvent("PlanPath", "Action", "FAILURE"),
                NodeEvent("FollowPath", "Action", "FAILURE"),
                NodeEvent("root_sequence", "Sequence", "FAILURE"),
            ]
        records.append(TickRecord(tick=t, node_events=events, control_flow=[]))
    structure_map = {
        "PlanPath": FailureNode("PlanPath", -1, "Action", 1, 0, 3, "root_sequence", "Sequence", [], ["waypoints"]),
        "FollowPath": FailureNode("FollowPath", -1, "Action", 1, 1, 3, "root_sequence", "Sequence", ["waypoints"], []),
        "GrabItem": FailureNode("GrabItem", -1, "Action", 1, 2, 3, "root_sequence", "Sequence", [], []),
        "root_sequence": FailureNode("root_sequence", -1, "Sequence", 0, 0, 1, None, None, [], []),
    }
    return records, structure_map


def test_ac1_mission_success_rejects() -> None:
    records = [
        TickRecord(
            tick=t,
            node_events=[NodeEvent("A", "Action", "SUCCESS"), NodeEvent("root_sequence", "Sequence", "SUCCESS")],
            control_flow=[],
        )
        for t in range(3)
    ]
    smap = {
        "A": FailureNode("A", -1, "Action", 1, 0, 1, "root_sequence", "Sequence", [], []),
        "root_sequence": FailureNode("root_sequence", -1, "Sequence", 0, 0, 1, None, None, [], []),
    }
    tester = HalpernPearlTester(records, smap, root_node_name="root_sequence", use_legacy_propagation=True)
    result = tester.test_candidate(smap["A"], [])
    assert result.is_actual_cause is False
    assert result.ac1_passed is False


def test_ac1_node_not_failed_rejects() -> None:
    records, smap = _simple_bt()
    tester = HalpernPearlTester(records, smap, root_node_name="root_sequence", use_legacy_propagation=True)
    # PickUpItem never fails in this trace.
    result = tester.test_candidate(smap["PickUpItem"], [smap["MoveToGoal"]])
    assert result.is_actual_cause is False


def test_direct_cause_responsibility_1() -> None:
    records, smap = _simple_bt()
    graph = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name="root_sequence", use_legacy_propagation=True)
    move = next(f for f in graph.failure_nodes if f.node_name == "MoveToGoal")
    others = [f for f in graph.failure_nodes if f.node_name != "MoveToGoal"]
    result = tester.test_candidate(move, others)
    assert result.is_actual_cause is True
    assert result.responsibility == 1.0
    assert result.contingency_set == []


def test_symptom_rejected() -> None:
    records, smap = _simple_bt()
    graph = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name="root_sequence", use_legacy_propagation=True)
    blocked = next(f for f in graph.failure_nodes if f.node_name == "PickUpItem")
    others = [f for f in graph.failure_nodes if f.node_name != "PickUpItem"]
    result = tester.test_candidate(blocked, others)
    assert result.is_actual_cause is False


def test_data_dependency_root_cause() -> None:
    records, smap = _data_dependency_bt()
    graph = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name="root_sequence", use_legacy_propagation=True)
    plan = next(f for f in graph.failure_nodes if f.node_name == "PlanPath")
    result = tester.test_candidate(plan, [f for f in graph.failure_nodes if f.node_name != "PlanPath"])
    assert result.is_actual_cause is True
    cf = tester._build_counterfactual(plan, [])
    # FollowPath should be lifted via intra-agent data propagation.
    assert any(
        ev.node_name == "FollowPath" and ev.status == "SUCCESS"
        for rec in cf
        if rec.tick >= plan.tick
        for ev in rec.node_events
    )


def test_chain_ordering_topological() -> None:
    G = nx.DiGraph()
    G.add_edge("A", "B")
    G.add_edge("B", "C")
    confirmed = [
        FailureNode("A", 1, "Action", 0, 0, 1, None, None, [], []),
        FailureNode("B", 2, "Action", 0, 0, 1, None, None, [], []),
        FailureNode("C", 3, "Action", 0, 0, 1, None, None, [], []),
    ]
    chains = build_chain_ordering(G, confirmed)
    assert chains.topological_order == ["A", "B", "C"]


def test_chain_ordering_depth() -> None:
    G = nx.DiGraph()
    G.add_edge("A", "B")
    G.add_edge("B", "C")
    confirmed = [
        FailureNode("A", 1, "Action", 0, 0, 1, None, None, [], []),
        FailureNode("B", 2, "Action", 0, 0, 1, None, None, [], []),
        FailureNode("C", 3, "Action", 0, 0, 1, None, None, [], []),
    ]
    chains = build_chain_ordering(G, confirmed)
    assert chains.propagation_depth["A"] == 2
    assert chains.propagation_depth["B"] == 1
    assert chains.propagation_depth["C"] == 0


def test_structural_propagation() -> None:
    records, smap = _simple_bt()
    tester = HalpernPearlTester(records, smap, root_node_name="root_sequence", use_legacy_propagation=True)
    move = FailureNode("MoveToGoal", 5, "Action", 1, 0, 2, "root_sequence", "Sequence", [], [])
    cf = tester._build_counterfactual(move, [])
    assert any(
        ev.node_name == "PickUpItem" and ev.status == "SUCCESS"
        for rec in cf
        if rec.tick >= 5
        for ev in rec.node_events
    )


def test_data_propagation() -> None:
    records, smap = _data_dependency_bt()
    tester = HalpernPearlTester(records, smap, root_node_name="root_sequence", use_legacy_propagation=True)
    plan = FailureNode("PlanPath", 2, "Action", 1, 0, 3, "root_sequence", "Sequence", [], ["waypoints"])
    cf = tester._build_counterfactual(plan, [])
    assert any(
        ev.node_name == "FollowPath" and ev.status == "SUCCESS"
        for rec in cf
        if rec.tick >= 2
        for ev in rec.node_events
    )
