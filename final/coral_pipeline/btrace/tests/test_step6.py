from __future__ import annotations

from copy import deepcopy

from btrace.shared.data_types import FailureNode, NodeEvent, TickRecord
from btrace.step3_causal_graph import CausalGraphBuilder
from btrace.step4_causality_testing import HalpernPearlTester, build_chain_ordering
from btrace.step5_explanation import Explainer
from btrace.step6_merit import MERITScorer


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


def _build_bundle(tick_records: list[TickRecord], structure_map: dict[str, FailureNode]):
    cg = CausalGraphBuilder().build(tick_records, structure_map)
    tester = HalpernPearlTester(tick_records, structure_map, root_node_name="root_sequence", use_legacy_propagation=True)
    causality_results = tester.test_all_candidates(list(cg.failure_nodes))
    confirmed = [
        fn
        for fn in cg.failure_nodes
        if any(r.is_actual_cause and r.node_name == fn.node_name for r in causality_results)
    ]
    chain = build_chain_ordering(cg.graph, confirmed)
    explanation = Explainer(
        tick_records=tick_records,
        structure_map=structure_map,
        causality_results=causality_results,
        causal_graph=cg,
        chain_ordering=chain,
        patterns=[],
        changepoints=[],
    ).explain_mission()
    return explanation, cg, causality_results, chain


def _score(explanation, tick_records, structure_map, cg, causality_results, chain):
    return MERITScorer(
        explanation=explanation,
        tick_records=tick_records,
        structure_map=structure_map,
        causal_graph=cg,
        causality_results=causality_results,
        chain_ordering=chain,
        patterns=[],
        changepoints=[],
    ).score()


def test_perfect_score_on_correct_explanation() -> None:
    tick_records, structure_map = _simple_bt()
    explanation, cg, causality_results, chain = _build_bundle(tick_records, structure_map)
    merit = _score(explanation, tick_records, structure_map, cg, causality_results, chain)
    assert merit.temporal_accuracy >= 0.95
    assert merit.causal_consistency >= 0.95


def test_ta_penalizes_wrong_tick() -> None:
    tick_records, structure_map = _simple_bt()
    explanation, cg, causality_results, chain = _build_bundle(tick_records, structure_map)
    bad = deepcopy(explanation)
    assert bad.root_cause is not None
    bad.root_cause["tick"] = bad.root_cause["tick"] + 10
    merit = _score(bad, tick_records, structure_map, cg, causality_results, chain)
    assert merit.temporal_accuracy < 0.9


def test_ta_distance_proportional() -> None:
    records: list[TickRecord] = []
    for t in range(60):
        status = "SUCCESS" if t < 10 else "FAILURE"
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
    structure_map = _simple_bt()[1]
    explanation, cg, causality_results, chain = _build_bundle(records, structure_map)

    near = deepcopy(explanation)
    far = deepcopy(explanation)
    assert near.root_cause is not None and far.root_cause is not None
    near.root_cause["tick"] = 12
    far.root_cause["tick"] = 50

    near_ta = _score(near, records, structure_map, cg, causality_results, chain).temporal_accuracy
    far_ta = _score(far, records, structure_map, cg, causality_results, chain).temporal_accuracy
    assert near_ta > far_ta


def test_cc_penalizes_missing_edge() -> None:
    tick_records, structure_map = _simple_bt()
    explanation, cg, causality_results, chain = _build_bundle(tick_records, structure_map)
    baseline = _score(explanation, tick_records, structure_map, cg, causality_results, chain).causal_consistency
    bad = deepcopy(explanation)
    bad.causal_chain = []
    lowered = _score(bad, tick_records, structure_map, cg, causality_results, chain).causal_consistency
    assert lowered < baseline


def test_cc_penalizes_invented_edge() -> None:
    tick_records, structure_map = _simple_bt()
    explanation, cg, causality_results, chain = _build_bundle(tick_records, structure_map)
    baseline = _score(explanation, tick_records, structure_map, cg, causality_results, chain).causal_consistency
    bad = deepcopy(explanation)
    bad.causal_chain.append({"from_node": "FakeA", "to_node": "FakeB"})
    lowered = _score(bad, tick_records, structure_map, cg, causality_results, chain).causal_consistency
    assert lowered < baseline


def test_cc_wrong_root_cause() -> None:
    tick_records, structure_map = _simple_bt()
    explanation, cg, causality_results, chain = _build_bundle(tick_records, structure_map)
    bad = deepcopy(explanation)
    assert bad.root_cause is not None
    bad.root_cause["node_name"] = "PickUpItem"
    bad.root_cause["responsibility"] = 1.0
    merit = _score(bad, tick_records, structure_map, cg, causality_results, chain)
    assert merit.details["causal_consistency"]["root_cause_validity"] == 0.0
    assert merit.causal_consistency < 0.8


def test_merit_composite() -> None:
    tick_records, structure_map = _simple_bt()
    explanation, cg, causality_results, chain = _build_bundle(tick_records, structure_map)
    merit = _score(explanation, tick_records, structure_map, cg, causality_results, chain)
    assert merit.composite == (merit.temporal_accuracy + merit.causal_consistency) / 2


def test_success_mission_full_score() -> None:
    records = [
        TickRecord(
            tick=t,
            node_events=[NodeEvent("A", "Action", "SUCCESS"), NodeEvent("root_sequence", "Sequence", "SUCCESS")],
            control_flow=[],
        )
        for t in range(5)
    ]
    structure_map = {
        "A": FailureNode("A", -1, "Action", 1, 0, 1, "root_sequence", "Sequence", [], []),
        "root_sequence": FailureNode("root_sequence", -1, "Sequence", 0, 0, 1, None, None, [], []),
    }
    explanation, cg, causality_results, chain = _build_bundle(records, structure_map)
    merit = _score(explanation, records, structure_map, cg, causality_results, chain)
    assert merit.temporal_accuracy == 1.0
    assert merit.causal_consistency == 1.0
    assert merit.composite == 1.0
