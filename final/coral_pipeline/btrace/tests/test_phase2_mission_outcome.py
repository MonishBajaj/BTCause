"""Phase 2: one framework-independent mission-outcome definition.

Generic names only (Root, C1, A1). No domain/runtime vocabulary.
"""

from __future__ import annotations

from btrace.runner import BTRACERunner
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.mission_outcome import (
    ABORT,
    ERROR,
    FAILURE,
    GOAL_FORMULA,
    LEGACY_SUCCESS_LEAF,
    MissionOutcomeEvaluator,
    RUNNING,
    ROOT_AND_GOAL,
    ROOT_STATUS,
    SUCCESS,
    TIMEOUT,
    UNKNOWN,
    evaluate_mission_outcome,
)
from btrace.step4_causality_testing.halpern_pearl import HalpernPearlTester, recompute_mission_outcome
from btrace.step5_explanation.explainer import Explainer
from btrace.step3_causal_graph import CausalGraphBuilder
from btrace.step4_causality_testing.chain_ordering import build_chain_ordering


def _fn(name, node_type, depth, idx, sibs, parent, ptype):
    return FailureNode(name, -1, node_type, depth, idx, sibs, parent, ptype, [], [])


def _map():
    return {
        "Root": _fn("Root", "Sequence", 0, 0, 1, None, None),
        "C1": _fn("C1", "Condition", 1, 0, 2, "Root", "Sequence"),
        "A1": _fn("A1", "Action", 1, 1, 2, "Root", "Sequence"),
    }


def _record(root_status, c1="SUCCESS", a1="FAILURE", bb=None, tick=0):
    events = [NodeEvent("C1", "Condition", c1), NodeEvent("A1", "Action", a1)]
    flow = [ControlFlowEntry("Root", "Sequence", ["C1", "A1"], root_status, "A1" if root_status == "FAILURE" else None)]
    return TickRecord(tick=tick, node_events=events, control_flow=flow, blackboard_state=bb or {})


def _explain(records, smap, root="Root", evaluator=None):
    cg = CausalGraphBuilder().build(records, smap)
    tester = HalpernPearlTester(
        records, smap, root_node_name=root, dag=cg.graph, outcome_evaluator=evaluator
    )
    hp = tester.test_all_candidates(list(cg.failure_nodes))
    confirmed = [fn for fn in cg.failure_nodes if any(r.is_actual_cause and r.node_name == fn.node_name for r in hp)]
    chain = build_chain_ordering(cg.graph, confirmed)
    explanation = Explainer(
        records, smap, hp, cg, chain, [], [],
        root_node_name=root,
        outcome_evaluator=evaluator,
    ).explain_mission()
    return tester, explanation, hp


def test_root_success_is_success():
    rec = [_record("SUCCESS", a1="SUCCESS")]
    assert evaluate_mission_outcome(rec, _map(), root_node_name="Root") == SUCCESS


def test_root_failure_is_failure():
    rec = [_record("FAILURE")]
    assert evaluate_mission_outcome(rec, _map(), root_node_name="Root") == FAILURE


def test_root_running_is_running():
    rec = [_record("RUNNING", a1="RUNNING")]
    assert evaluate_mission_outcome(rec, _map(), root_node_name="Root") == RUNNING


def test_root_unavailable_is_unknown():
    rec = [TickRecord(tick=0, node_events=[NodeEvent("A1", "Action", "SUCCESS")], control_flow=[])]
    smap = {"A1": _fn("A1", "Action", 1, 0, 1, "Root", "Sequence")}
    assert evaluate_mission_outcome(rec, smap, root_node_name="Root") == UNKNOWN


def test_empty_ticks_are_unknown():
    assert evaluate_mission_outcome([], _map(), root_node_name="Root") == UNKNOWN


def test_successful_leaves_do_not_override_root_failure():
    rec = [_record("FAILURE", c1="SUCCESS", a1="SUCCESS")]
    assert evaluate_mission_outcome(rec, _map(), root_node_name="Root") == FAILURE


def test_mixed_leaf_success_and_failure_with_root_failure():
    rec = [_record("FAILURE", c1="SUCCESS", a1="FAILURE")]
    assert evaluate_mission_outcome(rec, _map(), root_node_name="Root") == FAILURE


def test_goal_formula_success_and_failure():
    ev = MissionOutcomeEvaluator(policy=GOAL_FORMULA)
    smap = _map()
    ok = [_record("RUNNING", a1="RUNNING", bb={"goal_held": True})]
    bad = [_record("RUNNING", a1="RUNNING", bb={"goal_held": False})]
    assert ev.evaluate_ticks(ok, smap, root_node_name="Root", goal_predicates=["goal_held"]) == SUCCESS
    assert ev.evaluate_ticks(bad, smap, root_node_name="Root", goal_predicates=["goal_held"]) == FAILURE


def test_root_and_goal_requires_both():
    ev = MissionOutcomeEvaluator(policy=ROOT_AND_GOAL)
    smap = _map()
    both = [_record("SUCCESS", a1="SUCCESS", bb={"goal_held": True})]
    root_only = [_record("SUCCESS", a1="SUCCESS", bb={"goal_held": False})]
    goal_only = [_record("FAILURE", a1="FAILURE", bb={"goal_held": True})]
    assert ev.evaluate_ticks(both, smap, root_node_name="Root", goal_predicates=["goal_held"]) == SUCCESS
    assert ev.evaluate_ticks(root_only, smap, root_node_name="Root", goal_predicates=["goal_held"]) == FAILURE
    assert ev.evaluate_ticks(goal_only, smap, root_node_name="Root", goal_predicates=["goal_held"]) == FAILURE


def test_root_status_ignores_goals():
    rec = [_record("FAILURE", bb={"goal_held": True})]
    ev = MissionOutcomeEvaluator(policy=ROOT_STATUS)
    assert ev.evaluate_ticks(rec, _map(), root_node_name="Root", goal_predicates=["goal_held"]) == FAILURE


def test_timeout_maps_running_root_to_failure():
    rec = [_record("RUNNING", a1="RUNNING")]
    out = evaluate_mission_outcome(
        rec, _map(), root_node_name="Root", termination_status=TIMEOUT
    )
    assert out == FAILURE


def test_timeout_does_not_override_explicit_success():
    rec = [_record("SUCCESS", a1="SUCCESS")]
    out = evaluate_mission_outcome(
        rec, _map(), root_node_name="Root", termination_status=TIMEOUT
    )
    assert out == SUCCESS


def test_abort_and_error_map_unknown_to_failure():
    rec = [TickRecord(tick=0, node_events=[], control_flow=[])]
    smap = _map()
    assert evaluate_mission_outcome(rec, smap, root_node_name="Root", termination_status=ABORT) == FAILURE
    assert evaluate_mission_outcome(rec, smap, root_node_name="Root", termination_status=ERROR) == FAILURE


def test_legacy_success_leaf_is_opt_in_only():
    rec = [_record("FAILURE", c1="SUCCESS", a1="SUCCESS")]
    production = evaluate_mission_outcome(rec, _map(), root_node_name="Root")
    legacy = MissionOutcomeEvaluator(policy=LEGACY_SUCCESS_LEAF).evaluate_ticks(
        rec, _map(), root_node_name="Root"
    )
    assert production == FAILURE
    assert legacy == SUCCESS


def test_hp_and_explainer_share_outcome():
    rec = [_record("FAILURE", c1="SUCCESS", a1="FAILURE")]
    tester, explanation, _ = _explain(rec, _map())
    hp_phi = tester._mission_outcome(rec)
    assert hp_phi == explanation.mission_outcome == FAILURE


def test_hp_and_explainer_share_running():
    rec = [_record("RUNNING", a1="RUNNING")]
    tester, explanation, _ = _explain(rec, _map())
    assert tester._mission_outcome(rec) == explanation.mission_outcome == RUNNING
    assert explanation.root_cause is None


def test_runner_exposes_runtime_and_btrace_outcome():
    rec = [_record("FAILURE")]
    result = BTRACERunner().run(rec, _map(), root_node_name="Root", runtime_outcome="FAILURE")
    assert result.btrace_outcome == FAILURE
    assert result.runtime_outcome == "FAILURE"
    assert result.outcome_alignment is True
    assert result.explanation.mission_outcome == result.btrace_outcome


def test_recompute_mission_outcome_uses_canonical_evaluator():
    rec = [_record("FAILURE", c1="SUCCESS", a1="SUCCESS")]
    assert recompute_mission_outcome(rec, _map(), "Root") == FAILURE


def test_production_does_not_guess_success_from_unrelated_leaves():
    rec = [
        TickRecord(
            tick=0,
            node_events=[
                NodeEvent("C1", "Condition", "SUCCESS"),
                NodeEvent("A1", "Action", "SUCCESS"),
            ],
            control_flow=[],
        )
    ]
    smap = _map()
    assert evaluate_mission_outcome(rec, smap, root_node_name="Root") == UNKNOWN
