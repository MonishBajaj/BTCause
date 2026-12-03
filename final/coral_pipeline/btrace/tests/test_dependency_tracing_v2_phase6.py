"""V2 Phase 6: counterfactual executability and causal validation integration."""

from __future__ import annotations

import copy
import json

import pytest

from btrace.runner import BTRACERunner
from btrace.shared.behavior_contract import (
    BehaviorContract,
    InMemoryBehaviorContractProvider,
)
from btrace.shared.causal_evidence import CausalEvidenceReconciler
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.executable_replay import (
    INT_ORDER,
    INT_REACHABILITY,
    INT_STATE_INIT_REPAIR,
    OUTCOME_FAILURE,
    OUTCOME_SUCCESS,
    VAL_CONFIRMS,
    VAL_UNSUPPORTED,
    CounterfactualReplayRequest,
    ExecutableReplayAnalyzer,
    InMemoryCounterfactualExecutor,
    ReplayIntervention,
    translate_entry_to_intervention,
)
from btrace.shared.hypothesis_intervention import HypothesisInterventionPlanner
from btrace.shared.semantic_causality import (
    EVIDENCE_CONTRACT,
    VAR_BEHAVIOR_ORDER,
    SemanticActualCauseAnalysis,
    SemanticActualCauseResult,
    SemanticCausalVariable,
)
from btrace.shared.semantic_fault import (
    HYP_EFFECT,
    HYP_ORDER,
    HYP_REACH,
    HYP_STATE,
    SemanticFaultHypothesis,
)
from btrace.shared.sequence_order_intervention import (
    GenericSequenceCounterfactualExecutor,
    apply_sequence_reorder_plan,
    ensure_sequence_child_before,
    has_executable_sequence_plan,
    plan_order_intervention,
    plan_reachability_sequence_intervention,
)
from btrace.shared.state_model import add_effect, eq_true
from btrace.shared.structural_tree_ops import clone_tree


def _fn(name, node_type="Action", parent="Root", index=0):
    return FailureNode(
        name, -1, node_type, 0 if parent is None else 1, index, 3, parent, "Sequence", [], []
    )


def _rec(tick, events, state, cf=None):
    names = [e[0] for e in events]
    failed = next((n for n, _t, st in events if st == "FAILURE"), None)
    if cf is None:
        cf = [ControlFlowEntry("Root", "Sequence", names, "FAILURE" if failed else "SUCCESS", failed)]
    return TickRecord(
        tick=tick,
        node_events=[NodeEvent(n, t, st) for n, t, st in events],
        control_flow=cf,
        blackboard_state=dict(state),
    )


def _tree():
    return {
        "name": "Root",
        "type_name": "Sequence",
        "children": [
            {"name": "B", "type_name": "Action", "children": []},
            {"name": "A", "type_name": "Action", "children": []},
        ],
    }


def _contracts():
    return {
        "A": {"requires": [], "provides": ["X"]},
        "B": {"requires": ["X"], "provides": []},
    }


def _sem_row(hid, hyp_type, variables, *, ac2=True):
    return SemanticActualCauseResult(
        hypothesis_id=hid,
        hypothesis_type=hyp_type,
        causal_variables=variables,
        ac1_passed=True,
        ac2_passed=ac2,
        ac3_passed=True,
        is_actual_cause=ac2,
        causal_status="ACTUAL_CAUSE" if ac2 else "INCONCLUSIVE",
        minimal_cause_set=[v.variable_id for v in variables],
        minimal_cause_sets=[[v.variable_id for v in variables]],
        evidence_method=EVIDENCE_CONTRACT,
        eligibility="eligible",
    )


def _ledger(row):
    return CausalEvidenceReconciler().build([], SemanticActualCauseAnalysis(results=[row]))


@pytest.fixture(autouse=True)
def _reset_v2(monkeypatch):
    monkeypatch.delenv("BTRACE_DEPENDENCY_TRACING_V2", raising=False)


def test_capability_order_executor_mutates_tree_and_reexecutes():
    tree = _tree()
    intervention = ReplayIntervention(
        kind=INT_ORDER,
        producer="A",
        consumer="B",
        metadata={"producer": "A", "consumer": "B"},
    )
    plan = plan_order_intervention(intervention, tree=tree)
    assert plan and plan.get("executable_sequence_reorder")
    modified, applied = apply_sequence_reorder_plan(tree, plan)
    names = [c["name"] for c in modified["children"]]
    assert names.index("A") < names.index("B")
    assert applied.get("operation") == "SEQUENCE_REORDER"
    executor = GenericSequenceCounterfactualExecutor(contracts=_contracts())
    result = executor.execute(
        CounterfactualReplayRequest(
            cause_id="H1",
            intervention=intervention,
            original_bt=tree,
            initial_state={"X": False},
            metadata={"original_mission_outcome": OUTCOME_FAILURE},
            hypothesis_type=HYP_ORDER,
        )
    )
    assert result.intervention_applied
    assert result.metadata.get("bt_unchanged") is False
    assert result.replay_completed
    assert "A" in str(result.metadata.get("execution_events"))


def test_capability_inmemory_order_not_executable_without_tree_mutation():
    executor = InMemoryCounterfactualExecutor(outcomes_by_kind={INT_ORDER: OUTCOME_SUCCESS})
    intervention = ReplayIntervention(kind=INT_ORDER, producer="A", consumer="B")
    assert executor.supports(intervention)
    result = executor.execute(
        CounterfactualReplayRequest(
            cause_id="H1",
            intervention=intervention,
            original_bt=_tree(),
            initial_state={"X": False},
        )
    )
    assert result.intervention_applied
    assert executor.last_request is not None
    assert executor.last_request.original_bt == _tree()


def test_state_intervention_still_works():
    executor = InMemoryCounterfactualExecutor(outcomes_by_kind={INT_STATE_INIT_REPAIR: OUTCOME_SUCCESS})
    intervention = ReplayIntervention(kind=INT_STATE_INIT_REPAIR, state_key="X", state_value=True)
    result = executor.execute(
        CounterfactualReplayRequest(
            cause_id="Hs",
            intervention=intervention,
            original_bt=_tree(),
            initial_state={"X": False},
            metadata={"original_mission_outcome": OUTCOME_FAILURE},
        )
    )
    assert result.mission_outcome == OUTCOME_SUCCESS


def test_upstream_state_injection_not_conflated_with_producer_cause():
    hyp = SemanticFaultHypothesis(
        hypothesis_id="Hup",
        hypothesis_type=HYP_STATE,
        subject="X",
        related_requirement="X",
        related_behavior="B",
        evidence={
            "consumer": "B",
            "upstream_failure_directed": True,
            "note": "upstream_state_requirement_from_failure_directed_trace",
        },
    )
    plan = HypothesisInterventionPlanner().plan_hypothesis(hyp)
    assert plan.primary_proposal.kind == INT_STATE_INIT_REPAIR
    assert plan.primary_proposal.metadata.get("hypothesis_type") == HYP_STATE
    assert "producer" not in (plan.primary_proposal.metadata or {})


def test_grounded_ordering_replay_confirms_when_reorder_fixes():
    tree = _tree()
    var = SemanticCausalVariable(
        variable_id="Order(A,B)",
        variable_type=VAR_BEHAVIOR_ORDER,
        subject="A",
        producer="A",
        consumer="B",
        actual_value="B_before_A",
        counterfactual_value="A_before_B",
        ac1_supported=True,
    )
    hyp = SemanticFaultHypothesis(
        hypothesis_id="Hord",
        hypothesis_type=HYP_ORDER,
        subject="A",
        related_behavior="A",
        related_requirement="X",
        evidence={"producer": "A", "consumer": "B"},
    )
    ledger = _ledger(_sem_row("Hord", HYP_ORDER, [var]))
    entry = ledger.entries[0]
    entry.metadata = {"hypothesis_type": HYP_ORDER}
    executor = GenericSequenceCounterfactualExecutor(contracts=_contracts())
    analysis = ExecutableReplayAnalyzer(
        executor,
        original_mission_outcome=OUTCOME_FAILURE,
        original_bt=tree,
        initial_state={"X": False},
        hypotheses={"Hord": hyp},
    ).analyze(ledger)
    assert str(analysis.results[0].replay_validation).startswith("CONFIRMS")
    assert executor.last_tree is not None
    order = [c["name"] for c in executor.last_tree["children"]]
    assert order.index("A") < order.index("B")


def test_no_ordering_without_dependency_negative_control():
    from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
    from btrace.shared.execution_state import ExecutionStateView
    from btrace.shared.failure_directed_dependency_trace import FailureDirectedDependencyTracer
    from btrace.shared.requirement_graph import RequirementGraphBuilder
    from btrace.shared.semantic_fault import SemanticHypothesisAnalyzer
    from btrace.shared.behavior_contract import collect_contracts

    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("Q")]))
    smap = {"Root": _fn("Root", "Sequence", None), "A": _fn("A"), "B": _fn("B")}
    records = [
        _rec(0, [("B", "Action", "FAILURE")], {"Q": False, "X": False}),
        _rec(1, [("A", "Action", "SUCCESS")], {"Q": False, "X": True}),
    ]
    gap_analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    dep = FailureDirectedDependencyTracer().trace(
        tick_records=records,
        structure_map=smap,
        contracts=collect_contracts(provider, smap.values()),
        gap_analysis=gap_analysis,
        state_view=ExecutionStateView.from_tick_records(records),
        failure_anchor="B",
    ).to_dict()
    forest = RequirementGraphBuilder(state_view=ExecutionStateView.from_tick_records(records)).build(
        gap_analysis
    )
    active = SemanticHypothesisAnalyzer(
        tick_records=records,
        structure_map=smap,
        contracts=collect_contracts(provider, smap.values()),
        state_view=ExecutionStateView.from_tick_records(records),
    ).generate(gap_analysis, forest, dependency_trace=dep)
    order_a = [
        h
        for h in active.hypotheses
        if h.hypothesis_type == HYP_ORDER
        and (h.related_behavior == "A" or (h.evidence or {}).get("producer") == "A")
    ]
    assert not order_a


def test_reachability_sequence_blocked_gets_plan():
    tree = {
        "name": "Root",
        "type_name": "Sequence",
        "children": [
            {"name": "A", "type_name": "Action", "children": []},
            {"name": "B", "type_name": "Action", "children": []},
            {"name": "C", "type_name": "Action", "children": []},
        ],
    }
    intervention = ReplayIntervention(
        kind=INT_REACHABILITY,
        subject="C",
        metadata={
            "sequence_control_context": {
                "controlling_type": "Sequence",
                "controlling_node": "Root",
                "blocking_child": "B",
            }
        },
    )
    plan = plan_reachability_sequence_intervention(
        intervention,
        tree=tree,
        control_context=intervention.metadata["sequence_control_context"],
    )
    assert plan
    assert plan["move_behavior"] == "C"
    assert plan["before_behavior"] == "B"


def test_reachability_unknown_remains_unsupported():
    intervention = ReplayIntervention(
        kind=INT_REACHABILITY,
        subject="Z",
        limitations=["requires_concrete_structural_control_intervention"],
    )
    executor = GenericSequenceCounterfactualExecutor()
    result = executor.execute(
        CounterfactualReplayRequest(
            cause_id="Hr",
            intervention=intervention,
            original_bt=_tree(),
            initial_state={"X": False},
        )
    )
    assert result.replay_validation == VAL_UNSUPPORTED


def test_failed_intervention_not_confirmed():
    tree = _tree()
    executor = GenericSequenceCounterfactualExecutor(
        contracts={"A": {"requires": ["Q"], "provides": []}, "B": {"requires": ["X"], "provides": []}}
    )
    intervention = ReplayIntervention(kind=INT_ORDER, producer="A", consumer="B")
    result = executor.execute(
        CounterfactualReplayRequest(
            cause_id="Hfail",
            intervention=intervention,
            original_bt=tree,
            initial_state={"X": False, "Q": False},
            metadata={"original_mission_outcome": OUTCOME_FAILURE},
        )
    )
    assert result.replay_validation != VAL_CONFIRMS


def test_off_parity_unchanged():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    smap = {"Root": _fn("Root", "Sequence", None), "A": _fn("A"), "B": _fn("B")}
    records = [_rec(0, [("B", "Action", "FAILURE")], {"X": False})]
    a = BTRACERunner(behavior_contract_provider=provider).run(records, smap, root_node_name="B")
    b = BTRACERunner(behavior_contract_provider=provider).run(records, smap, root_node_name="B")
    assert json.dumps(a.final_causal_diagnosis, sort_keys=True) == json.dumps(
        b.final_causal_diagnosis, sort_keys=True
    )
    assert a.semantic_hypotheses == b.semantic_hypotheses


def test_deterministic_sequence_reorder():
    tree = clone_tree(_tree())
    a = ensure_sequence_child_before(tree, "Root", "A", "B")
    tree2 = clone_tree(_tree())
    b = ensure_sequence_child_before(tree2, "Root", "A", "B")
    assert a == b


def test_symbolic_only_inmemory_order_does_not_prove_execution():
    """InMemory executor returns configured outcome without tree surgery."""
    executor = InMemoryCounterfactualExecutor(outcomes_by_kind={INT_ORDER: OUTCOME_SUCCESS})
    original = _tree()
    executor.execute(
        CounterfactualReplayRequest(
            cause_id="H1",
            intervention=ReplayIntervention(kind=INT_ORDER, producer="A", consumer="B"),
            original_bt=original,
            initial_state={"X": False},
        )
    )
    assert original["children"][0]["name"] == "B"
    assert GenericSequenceCounterfactualExecutor(contracts=_contracts()).last_tree is None
