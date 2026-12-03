"""Phase 3: structural counterfactuals. Generic names only (Root, A, B, C)."""

from __future__ import annotations

import copy

from btrace.shared.counterfactual_state import (
    METHOD_STRUCTURAL,
    NOT_EXECUTED,
    TAXONOMY_COUNTERFACTUAL_UNKNOWN,
    TAXONOMY_MISSION_SUCCESS,
    SetNodeOutcome,
)
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.mission_outcome import FAILURE, SUCCESS, UNKNOWN
from btrace.step3_causal_graph import CausalGraphBuilder
from btrace.step4_causality_testing.halpern_pearl import HalpernPearlTester
from btrace.step4_causality_testing.structural_counterfactual import StructuralCounterfactualEngine


def _fn(name, node_type, depth, idx, sibs, parent, ptype):
    return FailureNode(name, -1, node_type, depth, idx, sibs, parent, ptype, [], [])


def _hp(records, smap, root="Root"):
    cg = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(records, smap, root_node_name=root, dag=cg.graph)
    results = tester.test_all_candidates(list(cg.failure_nodes))
    return tester, cg, results


def test_terminal_sequence_repair():
    smap = {
        "Root": _fn("Root", "Sequence", 0, 0, 1, None, None),
        "A": _fn("A", "Action", 1, 0, 2, "Root", "Sequence"),
        "B": _fn("B", "Action", 1, 1, 2, "Root", "Sequence"),
    }
    rec = [
        TickRecord(
            tick=0,
            node_events=[
                NodeEvent("A", "Action", "SUCCESS"),
                NodeEvent("B", "Action", "FAILURE"),
            ],
            control_flow=[
                ControlFlowEntry("Root", "Sequence", ["A", "B"], "FAILURE", "B"),
            ],
        )
    ]
    engine = StructuralCounterfactualEngine()
    cf = engine.evaluate(rec, smap, [SetNodeOutcome("B", SUCCESS)], "Root")
    assert cf.states["B"].status == SUCCESS
    assert cf.root_status == SUCCESS
    tester, _, results = _hp(rec, smap)
    b = next(r for r in results if r.node_name == "B")
    assert b.ac2_passed is True
    assert b.counterfactual_outcome == SUCCESS
    assert tester._mission_outcome(tester.original) == FAILURE


def test_nested_sequence_repair():
    smap = {
        "Root": _fn("Root", "Sequence", 0, 0, 1, None, None),
        "A": _fn("A", "Action", 1, 0, 2, "Root", "Sequence"),
        "Sub": _fn("Sub", "Sequence", 1, 1, 2, "Root", "Sequence"),
        "B": _fn("B", "Action", 2, 0, 2, "Sub", "Sequence"),
        "C": _fn("C", "Action", 2, 1, 2, "Sub", "Sequence"),
    }
    rec = [
        TickRecord(
            tick=0,
            node_events=[
                NodeEvent("A", "Action", "SUCCESS"),
                NodeEvent("B", "Action", "SUCCESS"),
                NodeEvent("C", "Action", "FAILURE"),
            ],
            control_flow=[
                ControlFlowEntry("Sub", "Sequence", ["B", "C"], "FAILURE", "C"),
                ControlFlowEntry("Root", "Sequence", ["A", "Sub"], "FAILURE", "Sub"),
            ],
        )
    ]
    cf = StructuralCounterfactualEngine().evaluate(
        rec, smap, [SetNodeOutcome("C", SUCCESS)], "Root"
    )
    assert cf.states["C"].status == SUCCESS
    assert cf.states["Sub"].status == SUCCESS
    assert cf.root_status == SUCCESS
    _, _, results = _hp(rec, smap)
    c = next(r for r in results if r.node_name == "C")
    assert c.ac2_passed is True


def test_selector_repair():
    smap = {
        "Root": _fn("Root", "Selector", 0, 0, 1, None, None),
        "A": _fn("A", "Action", 1, 0, 2, "Root", "Selector"),
        "B": _fn("B", "Action", 1, 1, 2, "Root", "Selector"),
    }
    rec = [
        TickRecord(
            tick=0,
            node_events=[
                NodeEvent("A", "Action", "FAILURE"),
                NodeEvent("B", "Action", "FAILURE"),
            ],
            control_flow=[
                ControlFlowEntry("Root", "Selector", ["A", "B"], "FAILURE", "B"),
            ],
        )
    ]
    cf = StructuralCounterfactualEngine().evaluate(
        rec, smap, [SetNodeOutcome("A", SUCCESS)], "Root"
    )
    assert cf.root_status == SUCCESS
    _, _, results = _hp(rec, smap)
    a = next(r for r in results if r.node_name == "A")
    assert a.ac2_passed is True
    assert a.intervention_taxonomy == TAXONOMY_MISSION_SUCCESS


def test_early_sequence_repair_returns_unknown():
    smap = {
        "Root": _fn("Root", "Sequence", 0, 0, 1, None, None),
        "A": _fn("A", "Action", 1, 0, 3, "Root", "Sequence"),
        "B": _fn("B", "Action", 1, 1, 3, "Root", "Sequence"),
        "C": _fn("C", "Action", 1, 2, 3, "Root", "Sequence"),
    }
    rec = [
        TickRecord(
            tick=0,
            node_events=[
                NodeEvent("A", "Action", "SUCCESS"),
                NodeEvent("B", "Action", "FAILURE"),
            ],
            control_flow=[
                ControlFlowEntry("Root", "Sequence", ["A", "B", "C"], "FAILURE", "B"),
            ],
        )
    ]
    cf = StructuralCounterfactualEngine().evaluate(
        rec, smap, [SetNodeOutcome("B", SUCCESS)], "Root"
    )
    assert cf.states["A"].status == SUCCESS
    assert cf.states["B"].status == SUCCESS
    assert cf.states["C"].status in (UNKNOWN, NOT_EXECUTED)
    assert cf.states["C"].reachable is True
    assert cf.root_status == UNKNOWN
    _, _, results = _hp(rec, smap)
    b = next(r for r in results if r.node_name == "B")
    assert b.ac1_passed is True
    assert b.ac2_passed is False
    assert b.counterfactual_outcome == UNKNOWN
    assert b.intervention_taxonomy == TAXONOMY_COUNTERFACTUAL_UNKNOWN


def test_unknown_downstream_not_marked_success():
    smap = {
        "Root": _fn("Root", "Sequence", 0, 0, 1, None, None),
        "A": _fn("A", "Action", 1, 0, 2, "Root", "Sequence"),
        "B": _fn("B", "Action", 1, 1, 2, "Root", "Sequence"),
    }
    rec = [
        TickRecord(
            tick=0,
            node_events=[NodeEvent("A", "Action", "FAILURE")],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["A", "B"], "FAILURE", "A")],
        )
    ]
    cf = StructuralCounterfactualEngine().evaluate(
        rec, smap, [SetNodeOutcome("A", SUCCESS)], "Root"
    )
    assert cf.states["B"].status != SUCCESS
    assert cf.root_status != SUCCESS


def test_unrelated_failure_preserved():
    smap = {
        "Root": _fn("Root", "Selector", 0, 0, 1, None, None),
        "A": _fn("A", "Action", 1, 0, 2, "Root", "Selector"),
        "D": _fn("D", "Action", 1, 1, 2, "Root", "Selector"),
    }
    rec = [
        TickRecord(
            tick=0,
            node_events=[
                NodeEvent("A", "Action", "FAILURE"),
                NodeEvent("D", "Action", "FAILURE"),
            ],
            control_flow=[
                ControlFlowEntry("Root", "Selector", ["A", "D"], "FAILURE", "D"),
            ],
        )
    ]
    cf = StructuralCounterfactualEngine().evaluate(
        rec, smap, [SetNodeOutcome("A", SUCCESS)], "Root"
    )
    assert cf.states["D"].status == FAILURE
    assert cf.root_status == SUCCESS


def test_composite_status_recomputed():
    smap = {
        "Root": _fn("Root", "Sequence", 0, 0, 1, None, None),
        "A": _fn("A", "Action", 1, 0, 2, "Root", "Sequence"),
        "B": _fn("B", "Action", 1, 1, 2, "Root", "Sequence"),
    }
    rec = [
        TickRecord(
            tick=0,
            node_events=[
                NodeEvent("A", "Action", "SUCCESS"),
                NodeEvent("B", "Action", "FAILURE"),
            ],
            control_flow=[
                ControlFlowEntry("Root", "Sequence", ["A", "B"], "FAILURE", "B"),
            ],
        )
    ]
    cf = StructuralCounterfactualEngine().evaluate(
        rec, smap, [SetNodeOutcome("B", SUCCESS)], "Root"
    )
    assert cf.states["Root"].status == SUCCESS
    assert rec[0].control_flow[0].final_status == FAILURE


def test_root_status_recomputed():
    smap = {
        "Root": _fn("Root", "Selector", 0, 0, 1, None, None),
        "A": _fn("A", "Condition", 1, 0, 2, "Root", "Selector"),
        "B": _fn("B", "Action", 1, 1, 2, "Root", "Selector"),
    }
    rec = [
        TickRecord(
            tick=0,
            node_events=[
                NodeEvent("A", "Condition", "FAILURE"),
                NodeEvent("B", "Action", "FAILURE"),
            ],
            control_flow=[
                ControlFlowEntry("Root", "Selector", ["A", "B"], "FAILURE", "A"),
            ],
        )
    ]
    cf = StructuralCounterfactualEngine().evaluate(
        rec, smap, [SetNodeOutcome("B", SUCCESS)], "Root"
    )
    assert cf.root_status == SUCCESS


def test_original_trace_not_mutated():
    smap = {
        "Root": _fn("Root", "Sequence", 0, 0, 1, None, None),
        "A": _fn("A", "Action", 1, 0, 2, "Root", "Sequence"),
        "B": _fn("B", "Action", 1, 1, 2, "Root", "Sequence"),
    }
    rec = [
        TickRecord(
            tick=0,
            node_events=[
                NodeEvent("A", "Action", "SUCCESS"),
                NodeEvent("B", "Action", "FAILURE"),
            ],
            control_flow=[
                ControlFlowEntry("Root", "Sequence", ["A", "B"], "FAILURE", "B"),
            ],
        )
    ]
    before = copy.deepcopy(rec)
    _hp(rec, smap)
    assert rec[0].node_events[1].status == "FAILURE"
    assert rec[0].control_flow[0].final_status == "FAILURE"
    assert before[0].node_events[1].status == rec[0].node_events[1].status


def test_structural_counterfactual_method_recorded():
    smap = {
        "Root": _fn("Root", "Sequence", 0, 0, 1, None, None),
        "A": _fn("A", "Action", 1, 0, 1, "Root", "Sequence"),
    }
    rec = [
        TickRecord(
            tick=0,
            node_events=[NodeEvent("A", "Action", "FAILURE")],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["A"], "FAILURE", "A")],
        )
    ]
    _, _, results = _hp(rec, smap)
    assert results[0].counterfactual_method == METHOD_STRUCTURAL


def test_ac2_passes_only_on_counterfactual_success():
    smap = {
        "Root": _fn("Root", "Sequence", 0, 0, 1, None, None),
        "A": _fn("A", "Action", 1, 0, 1, "Root", "Sequence"),
    }
    rec = [
        TickRecord(
            tick=0,
            node_events=[NodeEvent("A", "Action", "FAILURE")],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["A"], "FAILURE", "A")],
        )
    ]
    _, _, results = _hp(rec, smap)
    assert results[0].counterfactual_outcome == SUCCESS
    assert results[0].ac2_passed is True


def test_ac2_does_not_pass_on_unknown():
    smap = {
        "Root": _fn("Root", "Sequence", 0, 0, 1, None, None),
        "A": _fn("A", "Action", 1, 0, 2, "Root", "Sequence"),
        "B": _fn("B", "Action", 1, 1, 2, "Root", "Sequence"),
    }
    rec = [
        TickRecord(
            tick=0,
            node_events=[NodeEvent("A", "Action", "FAILURE")],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["A", "B"], "FAILURE", "A")],
        )
    ]
    _, _, results = _hp(rec, smap)
    a = next(r for r in results if r.node_name == "A")
    assert a.counterfactual_outcome == UNKNOWN
    assert a.ac2_passed is False
    assert a.is_actual_cause is False


def test_nested_early_failure_root_unknown():
    smap = {
        "Root": _fn("Root", "Sequence", 0, 0, 1, None, None),
        "Sub": _fn("Sub", "Sequence", 1, 0, 2, "Root", "Sequence"),
        "A": _fn("A", "Action", 2, 0, 2, "Sub", "Sequence"),
        "B": _fn("B", "Action", 2, 1, 2, "Sub", "Sequence"),
        "C": _fn("C", "Action", 1, 1, 2, "Root", "Sequence"),
    }
    rec = [
        TickRecord(
            tick=0,
            node_events=[NodeEvent("A", "Action", "FAILURE")],
            control_flow=[
                ControlFlowEntry("Sub", "Sequence", ["A", "B"], "FAILURE", "A"),
                ControlFlowEntry("Root", "Sequence", ["Sub", "C"], "FAILURE", "Sub"),
            ],
        )
    ]
    cf = StructuralCounterfactualEngine().evaluate(
        rec, smap, [SetNodeOutcome("A", SUCCESS)], "Root"
    )
    assert cf.root_status == UNKNOWN


def test_production_shape_uses_control_flow_composites():
    smap = {
        "Root": _fn("Root", "Sequence", 0, 0, 1, None, None),
        "A": _fn("A", "Condition", 1, 0, 2, "Root", "Sequence"),
        "B": _fn("B", "Action", 1, 1, 2, "Root", "Sequence"),
    }
    rec = [
        TickRecord(
            tick=0,
            node_events=[
                NodeEvent("A", "Condition", "SUCCESS"),
                NodeEvent("B", "Action", "FAILURE"),
            ],
            control_flow=[
                ControlFlowEntry("Root", "Sequence", ["A", "B"], "FAILURE", "B"),
            ],
        )
    ]
    cf = StructuralCounterfactualEngine().evaluate(
        rec, smap, [SetNodeOutcome("B", SUCCESS)], "Root"
    )
    assert "Root" not in [e.node_name for e in rec[0].node_events]
    assert cf.root_status == SUCCESS
