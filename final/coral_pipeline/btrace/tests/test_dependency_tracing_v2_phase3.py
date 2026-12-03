"""V2 Phase 3: execution-path control and reachability enrichment."""

from __future__ import annotations

import pytest

from btrace.runner import BTRACERunner
from btrace.shared.behavior_contract import (
    BehaviorContract,
    InMemoryBehaviorContractProvider,
    collect_contracts,
)
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.execution_path_control import (
    PARTICIPATION_EXECUTED,
    PARTICIPATION_NOT_EXECUTED,
    PRECEDENCE_PRODUCER_FIRST,
    REACHABILITY_BLOCKED,
    REACHABILITY_REACHABLE,
    REACHABILITY_UNKNOWN,
)
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.failure_directed_dependency_trace import FailureDirectedDependencyTracer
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
        parent_type = "Sequence" if parent_name == "Seq" else "Selector" if parent_name == "Sel" else "Sequence"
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
        cf = [ControlFlowEntry("Seq", "Sequence", names, "FAILURE" if failed else "SUCCESS", failed)]
    return TickRecord(
        tick=tick,
        node_events=[NodeEvent(n, t, st) for n, t, st in events],
        control_flow=cf,
        blackboard_state=dict(state),
    )


def _trace(provider, smap, records, failure_anchor):
    gap_analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    return FailureDirectedDependencyTracer().trace(
        tick_records=records,
        structure_map=smap,
        contracts=collect_contracts(provider, smap.values()),
        gap_analysis=gap_analysis,
        state_view=ExecutionStateView.from_tick_records(records),
        failure_anchor=failure_anchor,
    )


def _behavior_steps(trace, behavior_id):
    out = []
    for path in trace.paths:
        for step in path.steps:
            if step.behavior_id == behavior_id and step.step_kind in {"CONSUMER", "PRODUCER"}:
                out.append(step)
    return out


@pytest.fixture(autouse=True)
def _reset_v2_mode(monkeypatch):
    monkeypatch.delenv("BTRACE_DEPENDENCY_TRACING_V2", raising=False)


def test_a_executed_producer():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    smap = {
        "Root": _fn("Root", "Sequence"),
        "A": _fn("A", "Action", "Root"),
        "B": _fn("B", "Action", "Root"),
    }
    records = [
        _rec(0, [("A", "Action", "SUCCESS"), ("B", "Action", "FAILURE")], {"X": False}),
    ]
    trace = _trace(provider, smap, records, "B")
    steps = _behavior_steps(trace, "A")
    assert steps
    assert all(s.participation == PARTICIPATION_EXECUTED for s in steps)
    assert all(s.reachability == REACHABILITY_REACHABLE for s in steps)


def test_b_sequence_blocking():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[]))
    provider.add(BehaviorContract("B", requires=[eq_true("Q")]))
    provider.add(BehaviorContract("C", requires=[], provides=[add_effect("Q")]))
    smap = {
        "Root": _fn("Root", "Sequence"),
        "Seq": _fn("Seq", "Sequence", "Root"),
        "A": _fn("A", "Action", "Seq", 0),
        "B": _fn("B", "Action", "Seq", 1),
        "C": _fn("C", "Action", "Seq", 2),
    }
    smap["A"].parent_type = "Sequence"
    smap["B"].parent_type = "Sequence"
    smap["C"].parent_type = "Sequence"
    records = [
        _rec(
            0,
            [("A", "Action", "SUCCESS"), ("B", "Action", "FAILURE")],
            {"Q": False},
            control_flow=[
                ControlFlowEntry(
                    "Seq",
                    "Sequence",
                    ["A", "B", "C"],
                    "FAILURE",
                    "B",
                )
            ],
        ),
    ]
    trace = _trace(provider, smap, records, "B")
    c_steps = _behavior_steps(trace, "C")
    assert c_steps
    assert c_steps[0].participation == PARTICIPATION_NOT_EXECUTED
    assert c_steps[0].reachability == REACHABILITY_BLOCKED
    assert c_steps[0].control_context.get("controlling_type") == "Sequence"
    assert c_steps[0].control_context.get("blocking_child") == "B"
    assert c_steps[0].control_context.get("provenance", {}).get("source") == "control_flow_entry"


def test_c_selector_short_circuit():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("C", requires=[eq_true("X")]))
    smap = {
        "Root": _fn("Root", "Sequence"),
        "Sel": _fn("Sel", "Selector", "Root"),
        "A": _fn("A", "Action", "Sel", 0),
        "B": _fn("B", "Action", "Sel", 1),
        "C": _fn("C", "Action", "Root"),
    }
    smap["A"].parent_type = "Selector"
    smap["B"].parent_type = "Selector"
    records = [
        _rec(
            0,
            [("A", "Action", "SUCCESS")],
            {"X": False},
            control_flow=[
                ControlFlowEntry("Sel", "Selector", ["A", "B"], "SUCCESS", None),
            ],
        ),
        _rec(1, [("C", "Action", "FAILURE")], {"X": False}),
    ]
    trace = _trace(provider, smap, records, "C")
    b_steps = _behavior_steps(trace, "B")
    assert b_steps
    assert b_steps[0].participation == PARTICIPATION_NOT_EXECUTED
    assert b_steps[0].reachability == REACHABILITY_BLOCKED
    assert b_steps[0].control_context.get("controlling_type") == "Selector"


def test_d_not_executed_insufficient_evidence():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    provider.add(BehaviorContract("Z", requires=[], provides=[add_effect("X")]))
    smap = {
        "Root": _fn("Root", "Sequence"),
        "B": _fn("B", "Action", "Root"),
        "Z": _fn("Z", "Action", "Root"),
    }
    records = [_rec(0, [("B", "Action", "FAILURE")], {"X": False})]
    trace = _trace(provider, smap, records, "B")
    z_steps = _behavior_steps(trace, "Z")
    assert z_steps
    assert z_steps[0].participation == PARTICIPATION_NOT_EXECUTED
    assert z_steps[0].reachability == REACHABILITY_UNKNOWN


def test_e_multiple_branches_enriched_independently():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("C", requires=[eq_true("X")]))
    smap = {
        "Root": _fn("Root", "Sequence"),
        "A": _fn("A", "Action", "Root"),
        "B": _fn("B", "Action", "Root"),
        "C": _fn("C", "Action", "Root"),
    }
    records = [_rec(0, [("C", "Action", "FAILURE")], {"X": False})]
    trace = _trace(provider, smap, records, "C")
    a_steps = _behavior_steps(trace, "A")
    b_steps = _behavior_steps(trace, "B")
    assert a_steps and b_steps
    assert a_steps[0].participation == PARTICIPATION_NOT_EXECUTED
    assert b_steps[0].participation == PARTICIPATION_NOT_EXECUTED


def test_f_multi_hop_upstream_control():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")], provides=[add_effect("Y")]))
    provider.add(BehaviorContract("C", requires=[eq_true("Y")]))
    smap = {
        "Root": _fn("Root", "Sequence"),
        "A": _fn("A", "Action", "Root"),
        "B": _fn("B", "Action", "Root"),
        "C": _fn("C", "Action", "Root"),
    }
    records = [
        _rec(0, [("A", "Action", "SUCCESS")], {}),
        _rec(1, [("B", "Action", "FAILURE")], {"X": False}),
        _rec(2, [("C", "Action", "FAILURE")], {"X": False, "Y": False}),
    ]
    trace = _trace(provider, smap, records, "C")
    a_steps = _behavior_steps(trace, "A")
    assert a_steps
    assert a_steps[0].participation == PARTICIPATION_EXECUTED
    assert a_steps[0].reachability == REACHABILITY_REACHABLE


def test_g_ordering_precedence_from_execution_map():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    smap = {
        "Root": _fn("Root", "Sequence"),
        "A": _fn("A", "Action", "Root"),
        "B": _fn("B", "Action", "Root"),
    }
    records = [
        _rec(0, [("A", "Action", "SUCCESS")], {}),
        _rec(1, [("B", "Action", "FAILURE")], {"X": False}),
    ]
    trace = _trace(provider, smap, records, "B")
    producer_steps = [
        s
        for p in trace.paths
        for s in p.steps
        if s.step_kind == "PRODUCER" and s.behavior_id == "A"
    ]
    assert producer_steps
    assert producer_steps[0].temporal_context.get("observed_precedence") == PRECEDENCE_PRODUCER_FIRST
    assert producer_steps[0].temporal_context.get("provenance", {}).get("source") == "execution_map"


def test_h_determinism():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    smap = {
        "Root": _fn("Root", "Sequence"),
        "A": _fn("A", "Action", "Root"),
        "B": _fn("B", "Action", "Root"),
    }
    records = [_rec(0, [("B", "Action", "FAILURE")], {"X": False})]
    gap_analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    kwargs = dict(
        tick_records=records,
        structure_map=smap,
        contracts=collect_contracts(provider, smap.values()),
        gap_analysis=gap_analysis,
        state_view=ExecutionStateView.from_tick_records(records),
        failure_anchor="B",
    )
    a = FailureDirectedDependencyTracer().trace(**kwargs).to_dict()
    b = FailureDirectedDependencyTracer().trace(**kwargs).to_dict()
    assert a == b


def test_runner_off_active_diagnosis_unchanged(monkeypatch):
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("q1")]))
    provider.add(BehaviorContract("B", requires=[eq_true("q1")]))
    smap = {
        "Root": _fn("Root", "Sequence"),
        "A": _fn("A", "Action", "Root"),
        "B": _fn("B", "Action", "Root"),
    }
    records = [_rec(0, [("B", "Action", "FAILURE")], {"q1": False})]
    off = BTRACERunner(behavior_contract_provider=provider).run(
        records, smap, root_node_name="B"
    )
    monkeypatch.setenv("BTRACE_DEPENDENCY_TRACING_V2", "ACTIVE")
    on = BTRACERunner(behavior_contract_provider=provider).run(
        records, smap, root_node_name="B"
    )
    assert off.causal_gap_analysis == on.causal_gap_analysis
    assert off.requirement_graph == on.requirement_graph
    assert on.failure_directed_dependency_trace["phase"] == "V2_PHASE4"
    assert on.failure_directed_dependency_trace["metrics"]["control_enriched_steps"] >= 1
