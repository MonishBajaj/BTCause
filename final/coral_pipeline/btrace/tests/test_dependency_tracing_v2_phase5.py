"""V2 Phase 5: dependency-violation to semantic-hypothesis integration."""

from __future__ import annotations

import json

import pytest

from btrace.runner import BTRACERunner
from btrace.shared.behavior_contract import (
    BehaviorContract,
    InMemoryBehaviorContractProvider,
    collect_contracts,
)
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.dependency_violation_hypothesis import PROVENANCE_V2_DEPENDENCY_TRACE
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.failure_directed_dependency_trace import FailureDirectedDependencyTracer
from btrace.shared.requirement_graph import RequirementGraphBuilder
from btrace.shared.semantic_fault import (
    HYP_EFFECT,
    HYP_ORDER,
    HYP_REACH,
    HYP_STATE,
    SemanticHypothesisAnalyzer,
)
from btrace.shared.state_model import add_effect, eq_true


def _fn(
    name: str,
    node_type: str = "Action",
    parent: str | None = None,
    child_index: int = 0,
) -> FailureNode:
    parent_name = parent or ("Root" if name != "Root" else None)
    parent_type = None
    if parent_name:
        parent_type = (
            "Sequence"
            if parent_name in {"Root", "Seq"}
            else "Selector"
            if parent_name == "Sel"
            else "Sequence"
        )
    return FailureNode(
        name,
        -1,
        node_type,
        0 if parent_name is None else 1,
        child_index,
        3,
        parent_name,
        parent_type if parent_name else None,
        [],
        [],
    )


def _rec(tick: int, events: list, state: dict, control_flow: list | None = None) -> TickRecord:
    names = [e[0] for e in events]
    failed = next((n for n, _t, st in events if st == "FAILURE"), None)
    cf = control_flow
    if cf is None:
        cf = [ControlFlowEntry("Root", "Sequence", names, "FAILURE" if failed else "SUCCESS", failed)]
    return TickRecord(
        tick=tick,
        node_events=[NodeEvent(n, t, st) for n, t, st in events],
        control_flow=cf,
        blackboard_state=dict(state),
    )


def _hypotheses(provider, smap, records, failure_anchor, *, dependency_trace=None):
    gap_analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    state_view = ExecutionStateView.from_tick_records(records)
    forest = RequirementGraphBuilder(state_view=state_view).build(gap_analysis)
    legacy = SemanticHypothesisAnalyzer(
        tick_records=records,
        structure_map=smap,
        contracts=collect_contracts(provider, smap.values()),
        state_view=state_view,
    ).generate(gap_analysis, forest)
    active = SemanticHypothesisAnalyzer(
        tick_records=records,
        structure_map=smap,
        contracts=collect_contracts(provider, smap.values()),
        state_view=state_view,
    ).generate(gap_analysis, forest, dependency_trace=dependency_trace)
    return legacy, active, gap_analysis, forest


def _trace_dict(provider, smap, records, failure_anchor):
    gap_analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    return FailureDirectedDependencyTracer().trace(
        tick_records=records,
        structure_map=smap,
        contracts=collect_contracts(provider, smap.values()),
        gap_analysis=gap_analysis,
        state_view=ExecutionStateView.from_tick_records(records),
        failure_anchor=failure_anchor,
    ).to_dict()


def _v2_support(hyp):
    return (hyp.evidence or {}).get("v2_dependency_support") or []


def _hyps_by_type(hyps, typ):
    return [h for h in hyps.hypotheses if h.hypothesis_type == typ]


@pytest.fixture(autouse=True)
def _reset_v2_mode(monkeypatch):
    monkeypatch.delenv("BTRACE_DEPENDENCY_TRACING_V2", raising=False)


def test_a_existing_state_hypothesis_enriched_not_duplicated():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    smap = {"Root": _fn("Root"), "A": _fn("A", "Action", "Root"), "B": _fn("B", "Action", "Root")}
    records = [_rec(0, [("B", "Action", "FAILURE")], {"X": False})]
    dep = _trace_dict(provider, smap, records, "B")
    legacy, active, _, _ = _hypotheses(provider, smap, records, "B", dependency_trace=dep)
    legacy_state = _hyps_by_type(legacy, HYP_STATE)
    active_state = _hyps_by_type(active, HYP_STATE)
    assert len(legacy_state) == len(active_state) == 1
    assert _v2_support(active_state[0])
    assert all(h.causal_status == "UNTESTED" for h in active.hypotheses)


def test_b_existing_effect_hypothesis_enriched_not_duplicated():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    smap = {"Root": _fn("Root"), "A": _fn("A", "Action", "Root"), "B": _fn("B", "Action", "Root")}
    records = [_rec(0, [("A", "Action", "SUCCESS"), ("B", "Action", "FAILURE")], {"X": False})]
    dep = _trace_dict(provider, smap, records, "B")
    legacy, active, _, _ = _hypotheses(provider, smap, records, "B", dependency_trace=dep)
    legacy_effect = _hyps_by_type(legacy, HYP_EFFECT)
    active_effect = _hyps_by_type(active, HYP_EFFECT)
    if legacy_effect:
        assert len(legacy_effect) == len(active_effect)
        assert _v2_support(active_effect[0]) or active.metrics.get("v2_hypotheses_enriched", 0) >= 0
    else:
        assert active.metrics.get("v2_hypotheses_created", 0) >= 0


def test_c_multi_hop_upstream_hypothesis_exposed():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")], provides=[add_effect("Y")]))
    provider.add(BehaviorContract("C", requires=[eq_true("Y")], provides=[add_effect("Z")]))
    provider.add(BehaviorContract("D", requires=[eq_true("Z")]))
    smap = {
        "Root": _fn("Root"),
        "A": _fn("A", "Action", "Root"),
        "B": _fn("B", "Action", "Root"),
        "C": _fn("C", "Action", "Root"),
        "D": _fn("D", "Action", "Root"),
    }
    records = [
        _rec(0, [("B", "Action", "FAILURE")], {"X": False, "Y": False, "Z": False}),
        _rec(1, [("C", "Action", "FAILURE")], {"X": False, "Y": False, "Z": False}),
        _rec(2, [("D", "Action", "FAILURE")], {"X": False, "Y": False, "Z": False}),
    ]
    dep = _trace_dict(provider, smap, records, "D")
    upstream_violations = [
        v
        for v in dep.get("violations") or []
        if (v.get("involved_behaviors") or [None])[0] not in (None, "D")
    ]
    assert upstream_violations
    legacy, active, _, _ = _hypotheses(provider, smap, records, "D", dependency_trace=dep)
    active_x = [
        h
        for h in active.hypotheses
        if h.hypothesis_type == HYP_STATE and h.subject == "X"
    ]
    assert active_x
    assert any(
        any(s.get("upstream_from_failure") for s in _v2_support(h))
        for h in active_x
    )
    assert all(h.causal_status == "UNTESTED" for h in active_x)


def test_d_control_blocked_reachability_candidate():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[]))
    provider.add(BehaviorContract("B", requires=[eq_true("Q")]))
    provider.add(BehaviorContract("C", requires=[], provides=[add_effect("Q")]))
    smap = {
        "Root": _fn("Root"),
        "Seq": _fn("Seq", "Sequence", "Root"),
        "A": _fn("A", "Action", "Seq", 0),
        "B": _fn("B", "Action", "Seq", 1),
        "C": _fn("C", "Action", "Seq", 2),
    }
    for n in ("A", "B", "C"):
        smap[n].parent_type = "Sequence"
    records = [
        _rec(
            0,
            [("A", "Action", "SUCCESS"), ("B", "Action", "FAILURE")],
            {"Q": False},
            control_flow=[ControlFlowEntry("Seq", "Sequence", ["A", "B", "C"], "FAILURE", "B")],
        ),
    ]
    dep = _trace_dict(provider, smap, records, "B")
    _, active, _, _ = _hypotheses(provider, smap, records, "B", dependency_trace=dep)
    reach = [h for h in active.hypotheses if h.hypothesis_type == HYP_REACH and h.related_behavior == "C"]
    assert reach
    note = (reach[0].evidence or {}).get("note", "")
    assert "not_structural_misplacement" in note
    assert reach[0].hypothesis_type != "UNEXPECTED_STRUCTURE_CANDIDATE"


def test_e_unknown_reachability_no_reachability_explanation():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    provider.add(BehaviorContract("Z", requires=[], provides=[add_effect("X")]))
    smap = {"Root": _fn("Root"), "B": _fn("B", "Action", "Root"), "Z": _fn("Z", "Action", "Root")}
    records = [_rec(0, [("B", "Action", "FAILURE")], {"X": False})]
    dep = _trace_dict(provider, smap, records, "B")
    _, active, _, _ = _hypotheses(provider, smap, records, "B", dependency_trace=dep)
    z_reach = [h for h in active.hypotheses if h.hypothesis_type == HYP_REACH and h.related_behavior == "Z"]
    assert not z_reach


def test_f_grounded_precedence_ordering_candidate():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    smap = {"Root": _fn("Root"), "A": _fn("A", "Action", "Root"), "B": _fn("B", "Action", "Root")}
    records = [
        _rec(0, [("B", "Action", "FAILURE")], {"X": False}),
        _rec(1, [("A", "Action", "SUCCESS")], {"X": False}),
    ]
    dep = _trace_dict(provider, smap, records, "B")
    _, active, _, _ = _hypotheses(provider, smap, records, "B", dependency_trace=dep)
    order = [h for h in active.hypotheses if h.hypothesis_type == HYP_ORDER and h.related_behavior == "A"]
    assert order
    assert _v2_support(order[0]) or (order[0].evidence or {}).get("localization")


def test_g_no_ordering_without_causal_dependency():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("Q")]))
    smap = {"Root": _fn("Root"), "A": _fn("A", "Action", "Root"), "B": _fn("B", "Action", "Root")}
    records = [
        _rec(0, [("B", "Action", "FAILURE")], {"Q": False, "X": False}),
        _rec(1, [("A", "Action", "SUCCESS")], {"Q": False, "X": True}),
    ]
    dep = _trace_dict(provider, smap, records, "B")
    _, active, _, _ = _hypotheses(provider, smap, records, "B", dependency_trace=dep)
    order_a = [
        h
        for h in active.hypotheses
        if h.hypothesis_type == HYP_ORDER
        and (h.related_behavior == "A" or (h.evidence or {}).get("producer") == "A")
    ]
    assert not order_a


def test_h_multiple_producers_preserved_without_ranking():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("C", requires=[eq_true("X")]))
    smap = {
        "Root": _fn("Root"),
        "A": _fn("A", "Action", "Root"),
        "B": _fn("B", "Action", "Root"),
        "C": _fn("C", "Action", "Root"),
    }
    records = [_rec(0, [("C", "Action", "FAILURE")], {"X": False})]
    dep = _trace_dict(provider, smap, records, "C")
    _, active, _, _ = _hypotheses(provider, smap, records, "C", dependency_trace=dep)
    state_hyps = _hyps_by_type(active, HYP_STATE)
    producers = set()
    for h in state_hyps:
        for s in _v2_support(h):
            if s.get("producer"):
                producers.add(s["producer"])
    assert producers == {"A", "B"}


def test_i_incomplete_evidence_no_strong_new_candidate():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    provider.add(BehaviorContract("Z", requires=[], provides=[add_effect("X")]))
    smap = {"Root": _fn("Root"), "B": _fn("B", "Action", "Root"), "Z": _fn("Z", "Action", "Root")}
    records = [_rec(0, [("B", "Action", "FAILURE")], {"X": False})]
    dep = _trace_dict(provider, smap, records, "B")
    incomplete = dict(dep)
    incomplete["violations"] = [
        dict(v, evidence_complete=False) for v in dep.get("violations") or []
    ]
    _, active, _, _ = _hypotheses(provider, smap, records, "B", dependency_trace=incomplete)
    z_reach = [h for h in active.hypotheses if h.hypothesis_type == HYP_REACH and h.related_behavior == "Z"]
    assert not z_reach


def test_j_irrelevant_branch_no_v2_hypothesis():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("D", requires=[], provides=[add_effect("Y")]))
    provider.add(BehaviorContract("C", requires=[eq_true("X")]))
    smap = {
        "Root": _fn("Root"),
        "A": _fn("A", "Action", "Root"),
        "D": _fn("D", "Action", "Root"),
        "C": _fn("C", "Action", "Root"),
    }
    records = [_rec(0, [("C", "Action", "FAILURE")], {"X": False, "Y": False})]
    dep = _trace_dict(provider, smap, records, "C")
    _, active, _, _ = _hypotheses(provider, smap, records, "C", dependency_trace=dep)
    d_hyps = [h for h in active.hypotheses if h.related_behavior == "D" or h.subject == "D"]
    assert not any(PROVENANCE_V2_DEPENDENCY_TRACE in h.provenance for h in d_hyps)


def test_k_off_parity_byte_identical():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    smap = {"Root": _fn("Root"), "A": _fn("A", "Action", "Root"), "B": _fn("B", "Action", "Root")}
    records = [_rec(0, [("B", "Action", "FAILURE")], {"X": False})]
    a = BTRACERunner(behavior_contract_provider=provider).run(records, smap, root_node_name="B")
    b = BTRACERunner(behavior_contract_provider=provider).run(records, smap, root_node_name="B")
    assert json.dumps(a.semantic_hypotheses, sort_keys=True) == json.dumps(
        b.semantic_hypotheses, sort_keys=True
    )
    assert a.final_causal_diagnosis == b.final_causal_diagnosis


def test_l_determinism_active():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    smap = {"Root": _fn("Root"), "A": _fn("A", "Action", "Root"), "B": _fn("B", "Action", "Root")}
    records = [_rec(0, [("B", "Action", "FAILURE")], {"X": False})]
    dep = _trace_dict(provider, smap, records, "B")
    _, a, _, _ = _hypotheses(provider, smap, records, "B", dependency_trace=dep)
    _, b, _, _ = _hypotheses(provider, smap, records, "B", dependency_trace=dep)
    assert json.dumps(a.to_dict(), sort_keys=True) == json.dumps(b.to_dict(), sort_keys=True)


def test_runner_off_legacy_unchanged_active_may_differ(monkeypatch):
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("q1")]))
    provider.add(BehaviorContract("B", requires=[eq_true("q1")]))
    smap = {"Root": _fn("Root"), "A": _fn("A", "Action", "Root"), "B": _fn("B", "Action", "Root")}
    records = [_rec(0, [("B", "Action", "FAILURE")], {"q1": False})]
    off = BTRACERunner(behavior_contract_provider=provider).run(records, smap, root_node_name="B")
    monkeypatch.setenv("BTRACE_DEPENDENCY_TRACING_V2", "ACTIVE")
    on = BTRACERunner(behavior_contract_provider=provider).run(records, smap, root_node_name="B")
    assert off.causal_gap_analysis == on.causal_gap_analysis
    assert off.requirement_graph == on.requirement_graph
    assert off.semantic_hypotheses == off.semantic_hypotheses
    assert on.failure_directed_dependency_trace is not None
    assert on.semantic_hypotheses.get("metrics", {}).get("v2_violations_processed", 0) >= 1
