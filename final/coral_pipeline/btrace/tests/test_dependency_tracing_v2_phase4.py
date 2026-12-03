"""V2 Phase 4: failure-directed dependency violation extraction."""

from __future__ import annotations

import json

import pytest

from btrace.runner import BTRACERunner
from btrace.shared.behavior_contract import (
    BehaviorContract,
    InMemoryBehaviorContractProvider,
    collect_contracts,
)
from btrace.shared.causal_gap import (
    GAP_EXPECTED_EFFECT_MISSING,
    GAP_PRODUCER_EXECUTED_NO_EFFECT,
    GAP_UNSATISFIED_REQUIREMENT,
    GAP_UNESTABLISHED_REQUIRED_STATE,
)
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.dependency_violation import (
    VIOLATION_CONTROL_PATH,
    VIOLATION_PRECEDENCE,
    VIOLATION_PRODUCER_DID_NOT_PARTICIPATE,
    VIOLATION_PRODUCER_EFFECT_NOT_REALIZED,
    VIOLATION_REQUIRED_STATE_NOT_ESTABLISHED,
    extract_dependency_violations,
)
from btrace.shared.execution_path_control import REACHABILITY_BLOCKED, REACHABILITY_UNKNOWN
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.failure_directed_dependency_trace import (
    DependencyPath,
    DependencyStep,
    FailureDirectedDependencyTracer,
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


def _violations(trace, vtype=None):
    out = trace.violations
    if vtype:
        out = [v for v in out if v.violation_type == vtype]
    return out


@pytest.fixture(autouse=True)
def _reset_v2_mode(monkeypatch):
    monkeypatch.delenv("BTRACE_DEPENDENCY_TRACING_V2", raising=False)


def test_a_state_never_established_references_existing_gap():
    """Consumer requires X; X absent — violation references causal gap, not re-detected."""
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
    gap_ids = {
        g.gap_id
        for g in gap_analysis.gaps
        if g.gap_type
        in {
            GAP_UNSATISFIED_REQUIREMENT,
            GAP_UNESTABLISHED_REQUIRED_STATE,
        }
    }
    trace = _trace(provider, smap, records, "B")
    state_v = _violations(trace, VIOLATION_REQUIRED_STATE_NOT_ESTABLISHED)
    assert state_v
    ref_ids = set()
    for v in state_v:
        ref_ids.update(v.provenance.get("referenced_gap_ids") or [])
        if v.provenance.get("referenced_gap_id"):
            ref_ids.add(v.provenance["referenced_gap_id"])
    assert ref_ids & gap_ids


def test_b_sequence_blocking_control_path_violation():
    """Producer blocked by Sequence failure on observed path."""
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
    for n in ("A", "B", "C"):
        smap[n].parent_type = "Sequence"
    records = [
        _rec(
            0,
            [("A", "Action", "SUCCESS"), ("B", "Action", "FAILURE")],
            {"Q": False},
            control_flow=[
                ControlFlowEntry("Seq", "Sequence", ["A", "B", "C"], "FAILURE", "B")
            ],
        ),
    ]
    trace = _trace(provider, smap, records, "B")
    ctrl = _violations(trace, VIOLATION_CONTROL_PATH)
    c_v = [v for v in ctrl if "C" in v.involved_behaviors]
    assert c_v
    assert c_v[0].observed_relation.get("reachability") == REACHABILITY_BLOCKED
    assert c_v[0].observed_relation.get("control_context", {}).get("controlling_type") == "Sequence"


def test_c_selector_blocking_control_path_violation():
    """Earlier Selector branch succeeds; required producer branch not visited."""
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
            control_flow=[ControlFlowEntry("Sel", "Selector", ["A", "B"], "SUCCESS", None)],
        ),
        _rec(1, [("C", "Action", "FAILURE")], {"X": False}),
    ]
    trace = _trace(provider, smap, records, "C")
    ctrl = _violations(trace, VIOLATION_CONTROL_PATH)
    b_v = [v for v in ctrl if "B" in v.involved_behaviors]
    assert b_v
    assert b_v[0].observed_relation.get("control_context", {}).get("controlling_type") == "Selector"


def test_d_producer_executes_without_effect_references_gap():
    """Producer executed but state not established — references PRODUCER_EXECUTED_NO_EFFECT gap."""
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    smap = {
        "Root": _fn("Root", "Sequence"),
        "A": _fn("A", "Action", "Root"),
        "B": _fn("B", "Action", "Root"),
    }
    records = [_rec(0, [("A", "Action", "SUCCESS"), ("B", "Action", "FAILURE")], {"X": False})]
    gap_analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    effect_gap_ids = {
        g.gap_id
        for g in gap_analysis.gaps
        if g.gap_type in {GAP_PRODUCER_EXECUTED_NO_EFFECT, GAP_EXPECTED_EFFECT_MISSING}
    }
    trace = _trace(provider, smap, records, "B")
    effect_v = _violations(trace, VIOLATION_PRODUCER_EFFECT_NOT_REALIZED)
    assert effect_v
    refs = set()
    for v in effect_v:
        refs.update(v.provenance.get("referenced_gap_ids") or [])
        if v.provenance.get("referenced_gap_id"):
            refs.add(v.provenance["referenced_gap_id"])
    assert refs & effect_gap_ids


def test_e_precedence_violation_with_contract_grounding():
    """Producer executes after consumer when contract expects producer first."""
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    smap = {
        "Root": _fn("Root", "Sequence"),
        "A": _fn("A", "Action", "Root"),
        "B": _fn("B", "Action", "Root"),
    }
    records = [
        _rec(0, [("B", "Action", "FAILURE")], {"X": False}),
        _rec(1, [("A", "Action", "SUCCESS")], {"X": False}),
    ]
    trace = _trace(provider, smap, records, "B")
    prec = _violations(trace, VIOLATION_PRECEDENCE)
    assert prec
    assert prec[0].expected_relation.get("consumer_requires")
    assert prec[0].expected_relation.get("producer_provides")
    assert prec[0].observed_relation.get("observed_precedence") == "CONSUMER_BEFORE_PRODUCER"


def test_f_ambiguous_producers_both_retained():
    """Two plausible producers — both violations retained without ranking."""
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
    prod_v = _violations(trace, VIOLATION_PRODUCER_DID_NOT_PARTICIPATE)
    producers = {v.involved_behaviors[1] for v in prod_v if len(v.involved_behaviors) > 1}
    assert producers == {"A", "B"}


def test_g_insufficient_evidence_no_control_path_violation():
    """REACHABILITY_UNKNOWN — no definite control-path violation."""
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
    z_steps = [
        s
        for p in trace.paths
        for s in p.steps
        if s.behavior_id == "Z" and s.step_kind == "PRODUCER"
    ]
    assert z_steps
    assert z_steps[0].reachability == REACHABILITY_UNKNOWN
    ctrl = [v for v in trace.violations if v.violation_type == VIOLATION_CONTROL_PATH]
    z_ctrl = [v for v in ctrl if "Z" in v.involved_behaviors]
    assert not z_ctrl


def test_h_duplicate_paths_merged_with_multiple_provenance():
    """Same semantic violation from two paths — one record, multiple supporting paths."""
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("B", requires=[eq_true("X")]))
    contracts = collect_contracts(provider, [_fn("A"), _fn("B")])
    gap_analysis = CausalGapAnalyzer(
        {"Root": _fn("Root"), "A": _fn("A"), "B": _fn("B")},
        [_rec(0, [("B", "Action", "FAILURE")], {"X": False})],
        contract_provider=provider,
    ).analyze()
    gap = next(g for g in gap_analysis.gaps if g.gap_type == GAP_UNSATISFIED_REQUIREMENT)
    step_consumer = DependencyStep(
        step_kind="CONSUMER",
        behavior_id="B",
        predicate_key="X",
        gap_id=gap.gap_id,
        tick=0,
    )
    step_producer = DependencyStep(
        step_kind="PRODUCER",
        behavior_id="A",
        predicate_key="X",
        gap_id=gap.gap_id,
        tick=0,
        participation="NOT_EXECUTED",
        reachability="UNKNOWN",
    )
    path_a = DependencyPath(path_id="path-1", steps=[step_consumer, step_producer])
    path_b = DependencyPath(path_id="path-2", steps=[step_consumer, step_producer])
    violations, metrics = extract_dependency_violations(
        paths=[path_a, path_b],
        failure_anchor="B",
        gap_analysis=gap_analysis,
        contracts=contracts,
    )
    state_v = [v for v in violations if v.violation_type == VIOLATION_REQUIRED_STATE_NOT_ESTABLISHED]
    assert len(state_v) == 1
    assert len(state_v[0].provenance.get("supporting_path_ids") or []) == 2
    assert metrics["total_violations"] >= 1


def test_i_irrelevant_behavior_excluded():
    """Behavior outside failure-directed trace does not produce violations."""
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("X")]))
    provider.add(BehaviorContract("D", requires=[], provides=[add_effect("Y")]))
    provider.add(BehaviorContract("C", requires=[eq_true("X")]))
    smap = {
        "Root": _fn("Root", "Sequence"),
        "A": _fn("A", "Action", "Root"),
        "D": _fn("D", "Action", "Root"),
        "C": _fn("C", "Action", "Root"),
    }
    records = [_rec(0, [("C", "Action", "FAILURE")], {"X": False, "Y": False})]
    trace = _trace(provider, smap, records, "C")
    involved = {b for v in trace.violations for b in v.involved_behaviors}
    assert "D" not in involved


def test_j_determinism():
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
    a = json.dumps(FailureDirectedDependencyTracer().trace(**kwargs).to_dict(), sort_keys=True)
    b = json.dumps(FailureDirectedDependencyTracer().trace(**kwargs).to_dict(), sort_keys=True)
    assert a == b


def test_sidecar_contains_violations_and_metrics():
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
    payload = trace.to_dict()
    assert payload["phase"] == "V2_PHASE4"
    assert "violations" in payload
    assert payload["metrics"]["total_violations"] == len(payload["violations"])
    assert "violations_by_type" in payload["metrics"]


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
    assert "violations" in on.failure_directed_dependency_trace
    assert on.failure_directed_dependency_trace["metrics"]["total_violations"] >= 1
