"""V2 Phase 2: failure-directed multi-hop dependency tracing."""

from __future__ import annotations

import json

import pytest

from btrace.runner import BTRACERunner
from btrace.shared.behavior_contract import (
    BehaviorContract,
    InMemoryBehaviorContractProvider,
    collect_contracts,
)
from btrace.shared.causal_gap import GAP_UNSATISFIED_REQUIREMENT
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.failure_directed_dependency_trace import (
    TERMINATION_CYCLE,
    TERMINATION_NO_UPSTREAM,
    TERMINATION_UNRESOLVED_PRODUCER,
    FailureDirectedDependencyTracer,
)
from btrace.shared.state_model import add_effect, eq_true


def _fn(name: str, node_type: str = "Action", parent: str | None = None) -> FailureNode:
    parent_name = parent or ("Root" if name != "Root" else None)
    parent_type = "Sequence" if parent_name else None
    return FailureNode(
        name,
        -1,
        node_type,
        0 if parent_name is None else 1,
        0,
        1,
        parent_name,
        parent_type,
        [],
        [],
    )


def _rec(tick: int, events: list, state: dict) -> TickRecord:
    names = [e[0] for e in events]
    failed = next((n for n, _t, st in events if st == "FAILURE"), None)
    return TickRecord(
        tick=tick,
        node_events=[NodeEvent(n, t, st) for n, t, st in events],
        control_flow=[
            ControlFlowEntry("Root", "Sequence", names, "FAILURE" if failed else "SUCCESS", failed)
        ],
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


def _behavior_chain(path) -> tuple[str, ...]:
    return path.behavior_chain()


def _all_chains(trace) -> list[tuple[str, ...]]:
    return [_behavior_chain(p) for p in trace.paths]


@pytest.fixture(autouse=True)
def _reset_v2_mode(monkeypatch):
    monkeypatch.delenv("BTRACE_DEPENDENCY_TRACING_V2", raising=False)


def test_a_one_hop():
    """B requires X, A produces X → B ← X ← A."""
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    smap = {
        "Root": _fn("Root", "Sequence"),
        "A": _fn("A", "Action", "Root"),
        "B": _fn("B", "Action", "Root"),
    }
    records = [_rec(0, [("B", "Action", "FAILURE")], {"X": False})]
    trace = _trace(provider, smap, records, "B")
    chains = _all_chains(trace)
    assert any(chain[0] == "B" and "A" in chain for chain in chains)
    assert any(p.termination_reason == TERMINATION_NO_UPSTREAM for p in trace.paths)


def test_b_multi_hop():
    """C requires Y, B produces Y & requires X, A produces X."""
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(
        BehaviorContract("B", requires=[eq_true("X")], provides=[add_effect("Y")])
    )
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
    chains = _all_chains(trace)
    assert any(
        len(chain) >= 3 and chain[0] == "C" and "B" in chain and "A" in chain for chain in chains
    )


def test_c_branching_producers():
    """C requires X; A and B both produce X — both paths retained."""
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
    producer_endings = []
    for path in trace.paths:
        producers = [s.behavior_id for s in path.steps if s.step_kind == "PRODUCER"]
        if producers:
            producer_endings.append(producers[0])
    assert "A" in producer_endings
    assert "B" in producer_endings
    assert len(producer_endings) >= 2


def test_d_producer_multiple_requirements():
    """Producer with two requirements yields separate upstream branches."""
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[], provides=[add_effect("Y")]))
    provider.add(
        BehaviorContract("C", requires=[eq_true("X"), eq_true("Y")], provides=[add_effect("Z")])
    )
    provider.add(BehaviorContract("D", requires=[eq_true("Z")]))
    smap = {
        "Root": _fn("Root", "Sequence"),
        "A": _fn("A", "Action", "Root"),
        "B": _fn("B", "Action", "Root"),
        "C": _fn("C", "Action", "Root"),
        "D": _fn("D", "Action", "Root"),
    }
    records = [
        _rec(0, [("C", "Action", "FAILURE")], {"X": False, "Y": False}),
        _rec(1, [("D", "Action", "FAILURE")], {"X": False, "Y": False, "Z": False}),
    ]
    trace = _trace(provider, smap, records, "D")
    pred_keys = set()
    for path in trace.paths:
        for step in path.steps:
            if step.predicate_key:
                pred_keys.add(step.predicate_key)
    assert "Z" in pred_keys
    assert len(trace.paths) >= 2


def test_e_missing_producer():
    """No producer candidate → explicit unresolved termination."""
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("Z")]))
    smap = {"Root": _fn("Root", "Sequence"), "C": _fn("C", "Action", "Root")}
    records = [_rec(0, [("C", "Action", "FAILURE")], {"Z": False})]
    trace = _trace(provider, smap, records, "C")
    assert any(p.termination_reason == TERMINATION_UNRESOLVED_PRODUCER for p in trace.paths)


def test_f_cycle():
    """A↔B cyclic requirements terminate safely."""
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract("A", requires=[eq_true("Y")], provides=[add_effect("X")])
    )
    provider.add(
        BehaviorContract("B", requires=[eq_true("X")], provides=[add_effect("Y")])
    )
    smap = {
        "Root": _fn("Root", "Sequence"),
        "A": _fn("A", "Action", "Root"),
        "B": _fn("B", "Action", "Root"),
    }
    records = [
        _rec(0, [("B", "Action", "FAILURE")], {"X": False}),
        _rec(1, [("A", "Action", "FAILURE")], {"X": False, "Y": False}),
    ]
    trace = _trace(provider, smap, records, "A")
    assert any(p.termination_reason == TERMINATION_CYCLE for p in trace.paths)


def test_g_unrelated_behavior_excluded():
    """Unrelated behavior U must not appear in failure-directed paths."""
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    provider.add(BehaviorContract("U", requires=[eq_true("Q")]))
    smap = {
        "Root": _fn("Root", "Sequence"),
        "A": _fn("A", "Action", "Root"),
        "B": _fn("B", "Action", "Root"),
        "U": _fn("U", "Action", "Root"),
    }
    records = [
        _rec(0, [("U", "Action", "FAILURE")], {"Q": False}),
        _rec(1, [("B", "Action", "FAILURE")], {"X": False}),
    ]
    trace = _trace(provider, smap, records, "B")
    all_behaviors = set()
    for path in trace.paths:
        all_behaviors.update(path.behavior_chain())
    assert "U" not in all_behaviors
    assert "B" in all_behaviors or trace.failure_anchor == "B"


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


def test_runner_off_active_steps_unchanged(monkeypatch):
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
    assert on.failure_directed_dependency_trace is not None
    assert on.failure_directed_dependency_trace["phase"] == "V2_PHASE4"
    assert on.failure_directed_dependency_trace["paths"]


def test_every_step_has_provenance():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    smap = {
        "Root": _fn("Root", "Sequence"),
        "A": _fn("A", "Action", "Root"),
        "B": _fn("B", "Action", "Root"),
    }
    records = [_rec(0, [("B", "Action", "FAILURE")], {"X": False})]
    trace = _trace(provider, smap, records, "B")
    for path in trace.paths:
        assert path.provenance or path.steps
        for step in path.steps:
            assert step.provenance.get("source")
