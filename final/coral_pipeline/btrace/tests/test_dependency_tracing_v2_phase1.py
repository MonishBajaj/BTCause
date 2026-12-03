"""V2 Phase 1: compatibility shell and failure-directed trace skeleton."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from btrace.integrations.generic_runtime_pipeline import export_btrace_step_artifacts
from btrace.runner import BTRACERunner
from btrace.shared.behavior_contract import (
    BehaviorContract,
    InMemoryBehaviorContractProvider,
    collect_contracts,
)
from btrace.shared.causal_gap import GAP_UNSATISFIED_REQUIREMENT
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.dependency_tracing_mode import (
    DependencyTracingV2Mode,
    get_dependency_tracing_v2_mode,
    is_dependency_tracing_v2_active,
)
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.failure_directed_dependency_trace import (
    FailureDirectedDependencyTracer,
    PROVENANCE_GAP,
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


def _scenario():
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[], provides=[add_effect("q1")], writes=["q1"]))
    provider.add(BehaviorContract("B", requires=[eq_true("q1")], provides=[add_effect("q2")]))
    smap = {
        "Root": _fn("Root", "Sequence"),
        "A": _fn("A", "Action", "Root"),
        "B": _fn("B", "Action", "Root"),
    }
    records = [_rec(0, [("B", "Action", "FAILURE")], {"q1": False})]
    return provider, smap, records


@pytest.fixture(autouse=True)
def _reset_v2_mode(monkeypatch):
    monkeypatch.delenv("BTRACE_DEPENDENCY_TRACING_V2", raising=False)


def test_default_mode_is_off():
    assert get_dependency_tracing_v2_mode() == DependencyTracingV2Mode.OFF
    assert is_dependency_tracing_v2_active() is False


def test_invalid_mode_raises(monkeypatch):
    monkeypatch.setenv("BTRACE_DEPENDENCY_TRACING_V2", "BOGUS")
    with pytest.raises(ValueError, match="BTRACE_DEPENDENCY_TRACING_V2"):
        get_dependency_tracing_v2_mode()


def test_tracer_references_existing_gaps_with_provenance():
    provider, smap, records = _scenario()
    gap_analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    assert any(g.gap_type == GAP_UNSATISFIED_REQUIREMENT for g in gap_analysis.gaps)

    trace = FailureDirectedDependencyTracer().trace(
        tick_records=records,
        structure_map=smap,
        contracts=collect_contracts(provider, smap.values()),
        gap_analysis=gap_analysis,
        state_view=ExecutionStateView.from_tick_records(records),
        failure_anchor="B",
    )
    assert trace.failure_anchor == "B"
    assert trace.failure_tick == 0
    assert "B" in trace.execution_path
    assert trace.referenced_gaps
    assert all(g.provenance.get("source") == PROVENANCE_GAP for g in trace.referenced_gaps)
    assert trace.referenced_relations
    assert all(r.provenance for r in trace.referenced_relations)
    assert trace.metrics["referenced_gap_count"] == len(trace.referenced_gaps)


def test_runner_off_no_trace_field():
    provider, smap, records = _scenario()
    result = BTRACERunner(behavior_contract_provider=provider).run(
        records, smap, root_node_name="B"
    )
    assert result.failure_directed_dependency_trace is None
    assert result.final_causal_diagnosis is not None


def test_runner_active_produces_trace_without_changing_diagnosis(monkeypatch):
    provider, smap, records = _scenario()
    off = BTRACERunner(behavior_contract_provider=provider).run(
        records, smap, root_node_name="B"
    )
    monkeypatch.setenv("BTRACE_DEPENDENCY_TRACING_V2", "ACTIVE")
    on = BTRACERunner(behavior_contract_provider=provider).run(
        records, smap, root_node_name="B"
    )
    assert on.failure_directed_dependency_trace is not None
    assert on.failure_directed_dependency_trace["failure_anchor"] == "B"
    assert on.failure_directed_dependency_trace["referenced_gaps"]
    assert off.causal_gap_analysis == on.causal_gap_analysis
    assert off.requirement_graph == on.requirement_graph


def test_export_step9b_only_when_active(tmp_path, monkeypatch):
    provider, smap, records = _scenario()
    result_off = BTRACERunner(behavior_contract_provider=provider).run(
        records, smap, root_node_name="B"
    )
    (tmp_path / "off").mkdir(parents=True)
    paths_off = export_btrace_step_artifacts(
        out_dir=tmp_path / "off",
        tick_records=records,
        structure_map=smap,
        btrace_result=result_off,
        metadata={},
    )
    assert "step9b_failure_directed_dependency_trace" not in paths_off
    assert not (tmp_path / "off" / "step9b_failure_directed_dependency_trace.json").exists()

    monkeypatch.setenv("BTRACE_DEPENDENCY_TRACING_V2", "ACTIVE")
    result_on = BTRACERunner(behavior_contract_provider=provider).run(
        records, smap, root_node_name="B"
    )
    (tmp_path / "on").mkdir(parents=True)
    paths_on = export_btrace_step_artifacts(
        out_dir=tmp_path / "on",
        tick_records=records,
        structure_map=smap,
        btrace_result=result_on,
        metadata={},
    )
    step9b = paths_on["step9b_failure_directed_dependency_trace"]
    assert step9b.is_file()
    payload = json.loads(step9b.read_text(encoding="utf-8"))
    assert payload["phase"] == "V2_PHASE4"
    assert payload["referenced_gaps"]


def test_trace_deterministic():
    provider, smap, records = _scenario()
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
