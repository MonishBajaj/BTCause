"""Phase 10: symbolic semantic counterfactuals (generic, no KIOS)."""

from __future__ import annotations

import copy
import os
import subprocess
import sys
from pathlib import Path

from btrace.runner import BTRACERunner
from btrace.shared.behavior_contract import (
    BehaviorContract,
    InMemoryBehaviorContractProvider,
    collect_contracts,
)
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
from btrace.shared.counterfactual_state import (
    TAXONOMY_COUNTERFACTUAL_UNKNOWN,
    TAXONOMY_MISSION_SUCCESS,
    TAXONOMY_UNSUPPORTED_INTERVENTION,
)
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.domain_catalogue import CatalogueEntry, InMemoryDomainBehaviorCatalogue
from btrace.shared.effect_commit import COMMIT_ON_SUCCESS
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.requirement_graph import RequirementGraphBuilder
from btrace.shared.semantic_counterfactual import (
    INTERVENTION_STATE_REPAIR,
    MODE_CONSERVATIVE,
    MODE_CONTRACT_SIMULATION,
    VAL_INCONCLUSIVE,
    VAL_PREVENTS,
    VAL_UNSUPPORTED,
    SemanticCounterfactualEngine,
)
from btrace.shared.semantic_fault import (
    ACTUAL_CAUSE_UNTESTED,
    EVIDENCE_DIRECT,
    HYP_EFFECT,
    HYP_EXECUTION,
    HYP_MISSING,
    HYP_PARAM,
    HYP_STATE,
    HYP_UNMODELED,
    SemanticHypothesisAnalyzer,
)
from btrace.shared.semantic_types import BehaviorParameter
from btrace.shared.state_model import add_effect, eq_true

_CORAL = Path(__file__).resolve().parents[2]


def _fn(name: str, node_type: str = "Action", parent: str | None = "Root", index: int = 0) -> FailureNode:
    return FailureNode(
        name,
        -1,
        node_type,
        0 if parent is None else 1,
        index,
        1,
        parent,
        "Sequence",
        [],
        [],
    )


def _rec(tick: int, events: list, state: dict, children=None) -> TickRecord:
    names = children if children is not None else [e[0] for e in events]
    failed = next((n for n, _t, st in events if st == "FAILURE"), None)
    return TickRecord(
        tick=tick,
        node_events=[NodeEvent(n, t, st) for n, t, st in events],
        control_flow=[
            ControlFlowEntry("Root", "Sequence", names, "FAILURE" if failed else "SUCCESS", failed)
        ],
        blackboard_state=dict(state),
    )


def _entry(bid: str, **kwargs) -> CatalogueEntry:
    contract = kwargs.pop("contract")
    return CatalogueEntry(behavior_id=bid, contract=contract, **kwargs)


def _pipeline(smap, records, provider, cat=None):
    analysis = CausalGapAnalyzer(
        smap, records, contract_provider=provider, domain_catalogue=cat
    ).analyze()
    pops = analysis.populations or {}
    forest = RequirementGraphBuilder(
        state_view=ExecutionStateView.from_tick_records(records),
        domain_catalogue=cat,
        tree_schema_ids=pops.get("tree_schema_ids"),
        executed_schema_ids=pops.get("executed_schema_ids"),
    ).build(analysis)
    contracts = collect_contracts(provider, smap.values())
    hyps = SemanticHypothesisAnalyzer(
        tick_records=records,
        structure_map=smap,
        contracts=contracts,
        state_view=ExecutionStateView.from_tick_records(records),
    ).generate(analysis, forest)
    engine = SemanticCounterfactualEngine(
        tick_records=records,
        structure_map=smap,
        contracts=contracts,
        domain_catalogue=cat,
        requirement_graph=forest,
        root_node_name="Root",
    )
    return hyps, engine, records, smap


def test_execution_failure_terminal_prevents_failure() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A"))
    provider.add(BehaviorContract("B", requires=[eq_true("q1")], provides=[add_effect("q2")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "A": _fn("A", index=0),
        "B": _fn("B", index=1),
    }
    records = [
        TickRecord(
            tick=0,
            node_events=[
                NodeEvent("A", "Action", "SUCCESS"),
                NodeEvent("B", "Action", "FAILURE"),
                NodeEvent("Root", "Sequence", "FAILURE"),
            ],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["A", "B"], "FAILURE", "B")],
            blackboard_state={"q1": True, "q2": False},
        )
    ]
    hyps, engine, recs, _smap = _pipeline(smap, records, provider)
    hyp = next(h for h in hyps.hypotheses if h.hypothesis_type == HYP_EXECUTION and h.related_behavior == "B")
    result = engine.evaluate(hyp, mode=MODE_CONSERVATIVE)
    assert result.intervention_applied is True
    assert result.final_state.get("q2") is True
    assert result.counterfactual_root_status == "SUCCESS"
    assert result.counterfactual_outcome == TAXONOMY_MISSION_SUCCESS
    assert result.counterfactual_validation == VAL_PREVENTS
    assert result.causal_status == ACTUAL_CAUSE_UNTESTED
    assert result.is_actual_cause is False
    assert recs[0].blackboard_state["q2"] is False


def test_execution_failure_unknown_downstream() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A"))
    provider.add(BehaviorContract("B", requires=[eq_true("q1")], provides=[add_effect("q2")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "A": _fn("A", index=0),
        "B": _fn("B", index=1),
        "C": _fn("C", index=2),
    }
    records = [
        TickRecord(
            tick=0,
            node_events=[
                NodeEvent("A", "Action", "SUCCESS"),
                NodeEvent("B", "Action", "FAILURE"),
                NodeEvent("Root", "Sequence", "FAILURE"),
            ],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["A", "B", "C"], "FAILURE", "B")],
            blackboard_state={"q1": True, "q2": False},
        )
    ]
    hyps, engine, _recs, _smap = _pipeline(smap, records, provider)
    hyp = next(h for h in hyps.hypotheses if h.hypothesis_type == HYP_EXECUTION)
    result = engine.evaluate(hyp, mode=MODE_CONSERVATIVE)
    assert "C" in result.unknown_nodes
    assert result.counterfactual_outcome == TAXONOMY_COUNTERFACTUAL_UNKNOWN
    assert result.counterfactual_validation == VAL_INCONCLUSIVE
    assert result.causal_status == ACTUAL_CAUSE_UNTESTED


def test_effect_failure_restores_declared_effect() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "B",
            provides=[add_effect("q2")],
            effect_commit_policy=COMMIT_ON_SUCCESS,
        )
    )
    provider.add(BehaviorContract("G", requires=[eq_true("q2")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "B": _fn("B", index=0),
        "G": _fn("G", "Condition", index=1),
    }
    records = [
        TickRecord(
            tick=0,
            node_events=[
                NodeEvent("B", "Action", "SUCCESS"),
                NodeEvent("G", "Condition", "FAILURE"),
                NodeEvent("Root", "Sequence", "FAILURE"),
            ],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["B", "G"], "FAILURE", "G")],
            blackboard_state={"q2": False},
        ),
        TickRecord(
            tick=1,
            node_events=[
                NodeEvent("B", "Action", "SUCCESS"),
                NodeEvent("G", "Condition", "FAILURE"),
                NodeEvent("Root", "Sequence", "FAILURE"),
            ],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["B", "G"], "FAILURE", "G")],
            blackboard_state={"q2": False},
        ),
    ]
    hyps, engine, _recs, _smap = _pipeline(smap, records, provider)
    hyp = next(h for h in hyps.hypotheses if h.hypothesis_type == HYP_EFFECT)
    result = engine.evaluate(hyp, mode=MODE_CONSERVATIVE)
    assert result.intervention_applied is True
    assert result.final_state.get("q2") is True
    assert result.counterfactual_validation == VAL_PREVENTS


def test_state_repair_labeled() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q")]))
    smap = {"Root": _fn("Root", "Sequence", None), "C": _fn("C", "Condition")}
    records = [_rec(0, [("C", "Condition", "FAILURE")], {"q": False})]
    hyps, engine, _recs, _smap = _pipeline(smap, records, provider)
    hyp = next(h for h in hyps.hypotheses if h.hypothesis_type == HYP_STATE)
    result = engine.evaluate(hyp, mode=MODE_CONSERVATIVE)
    assert result.intervention_type == INTERVENTION_STATE_REPAIR
    assert result.final_state.get("q") is True
    assert result.counterfactual_validation == VAL_PREVENTS
    assert "state_repair_does_not_identify_producer" in result.limitations


def test_direct_missing_behavior_establishes_effect() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B", contract=BehaviorContract("B", provides=[add_effect("q2")], requires=[eq_true("q1")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q2")]))
    smap = {"Root": _fn("Root", "Sequence", None), "C": _fn("C", "Condition")}
    records = [_rec(0, [("C", "Condition", "FAILURE")], {"q1": True, "q2": False})]
    hyps, engine, _recs, _smap = _pipeline(smap, records, provider, cat=cat)
    hyp = next(
        h
        for h in hyps.hypotheses
        if h.hypothesis_type == HYP_MISSING and h.related_behavior == "B" and h.evidence_class == EVIDENCE_DIRECT
    )
    result = engine.evaluate(hyp, mode=MODE_CONSERVATIVE)
    assert result.intervention_applied is True
    assert result.final_state.get("q2") is True
    assert result.insertion_before == "C"
    assert result.required_effect == "q2"


def test_missing_behavior_unsatisfied_requirement_not_forced() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B", contract=BehaviorContract("B", provides=[add_effect("q2")], requires=[eq_true("q1")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q2")]))
    smap = {"Root": _fn("Root", "Sequence", None), "C": _fn("C", "Condition")}
    records = [_rec(0, [("C", "Condition", "FAILURE")], {"q1": False, "q2": False})]
    hyps, engine, _recs, _smap = _pipeline(smap, records, provider, cat=cat)
    missing = [h for h in hyps.hypotheses if h.hypothesis_type == HYP_MISSING and h.related_behavior == "B"]
    if not missing:
        return
    result = engine.evaluate(missing[0], mode=MODE_CONSERVATIVE)
    assert result.intervention_applied is False
    assert result.counterfactual_validation == VAL_INCONCLUSIVE


def test_parameter_mismatch_uses_alternative_binding() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "A",
            contract=BehaviorContract("A", provides=[add_effect("q(?x)")]),
            parameter_schema=["x"],
            parameters=[BehaviorParameter("x")],
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "A",
            provides=[add_effect("q(v1)")],
            parameters={"x": "v1"},
            metadata={"schema_id": "A", "predicate": "A"},
        )
    )
    provider.add(BehaviorContract("C", requires=[eq_true("q(v2)")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "A": _fn("A", index=0),
        "C": _fn("C", "Condition", index=1),
    }
    records = [
        TickRecord(
            tick=0,
            node_events=[NodeEvent("A", "Action", "SUCCESS")],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["A", "C"], "RUNNING", None)],
            blackboard_state={"q(v1)": True, "q(v2)": False, "q9": True},
        ),
        TickRecord(
            tick=1,
            node_events=[NodeEvent("C", "Condition", "FAILURE"), NodeEvent("Root", "Sequence", "FAILURE")],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["A", "C"], "FAILURE", "C")],
            blackboard_state={"q(v1)": True, "q(v2)": False, "q9": True},
        ),
    ]
    before = copy.deepcopy(records[1].blackboard_state)
    hyps, engine, recs, _smap = _pipeline(smap, records, provider, cat=cat)
    hyp = next(h for h in hyps.hypotheses if h.hypothesis_type == HYP_PARAM)
    result = engine.evaluate(hyp, mode=MODE_CONSERVATIVE)
    assert result.intervention_applied is True
    assert result.observed_binding.get("x") == "v1"
    assert result.counterfactual_binding.get("x") == "v2"
    assert result.final_state.get("q(v2)") is True
    assert result.final_state.get("q9") is True
    assert recs[1].blackboard_state == before


def test_unrelated_state_untouched() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("B", requires=[eq_true("q1")], provides=[add_effect("q2")]))
    smap = {"Root": _fn("Root", "Sequence", None), "B": _fn("B")}
    records = [_rec(0, [("B", "Action", "FAILURE")], {"q1": True, "q2": False, "q9": "keep"})]
    hyps, engine, recs, _smap = _pipeline(smap, records, provider)
    hyp = next(h for h in hyps.hypotheses if h.hypothesis_type == HYP_EXECUTION)
    snapshot = copy.deepcopy([dict(r.blackboard_state) for r in recs])
    events = copy.deepcopy([[(e.node_name, e.status) for e in r.node_events] for r in recs])
    result = engine.evaluate(hyp, mode=MODE_CONSERVATIVE)
    assert result.final_state.get("q9") == "keep"
    assert [dict(r.blackboard_state) for r in recs] == snapshot
    assert [[(e.node_name, e.status) for e in r.node_events] for r in recs] == events


def test_unmodeled_is_unsupported() -> None:
    hyp_like = type("H", (), {})()
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("B", requires=[eq_true("q1")]))
    smap = {"Root": _fn("Root", "Sequence", None), "B": _fn("B")}
    records = [_rec(0, [("B", "Action", "FAILURE")], {})]
    hyps, engine, _recs, _smap = _pipeline(smap, records, provider)
    unmodeled = [h for h in hyps.hypotheses if h.hypothesis_type == HYP_UNMODELED]
    assert unmodeled
    result = engine.evaluate(unmodeled[0], mode=MODE_CONSERVATIVE)
    assert result.counterfactual_outcome == TAXONOMY_UNSUPPORTED_INTERVENTION
    assert result.counterfactual_validation == VAL_UNSUPPORTED
    assert result.intervention_applied is False
    _ = hyp_like


def test_hp_unchanged_by_semantic_counterfactuals() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[eq_true("q1")]))
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("P", contract=BehaviorContract("P", provides=[add_effect("q1")])))
    smap = {
        "Root": FailureNode("Root", -1, "Sequence", 0, 0, 1, None, None, [], []),
        "A": FailureNode("A", -1, "Action", 1, 0, 1, "Root", "Sequence", [], []),
    }
    records = [
        TickRecord(
            tick=0,
            node_events=[NodeEvent("A", "Action", "FAILURE"), NodeEvent("Root", "Sequence", "FAILURE")],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["A"], "FAILURE", "A")],
            blackboard_state={"q1": False},
        )
    ]
    without = BTRACERunner().run(records, smap, root_node_name="Root", behavior_contract_provider=provider)
    with_cf = BTRACERunner().run(
        records,
        smap,
        root_node_name="Root",
        behavior_contract_provider=provider,
        domain_catalogue=cat,
    )
    assert [(r.ac1_passed, r.ac2_passed, r.responsibility, r.is_actual_cause) for r in without.causality_results] == [
        (r.ac1_passed, r.ac2_passed, r.responsibility, r.is_actual_cause) for r in with_cf.causality_results
    ]
    assert without.explanation.root_cause == with_cf.explanation.root_cause
    blob = with_cf.semantic_counterfactuals or {}
    assert blob.get("consumed_by_hp") is False
    for row in blob.get("results") or []:
        assert row.get("causal_status") == ACTUAL_CAUSE_UNTESTED
        assert row.get("is_actual_cause") is False


def test_contract_simulation_can_execute_downstream_with_contract() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("B", requires=[eq_true("q1")], provides=[add_effect("q2")]))
    provider.add(BehaviorContract("C", requires=[eq_true("q2")], provides=[add_effect("q3")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "B": _fn("B", index=0),
        "C": _fn("C", index=1),
    }
    records = [
        TickRecord(
            tick=0,
            node_events=[NodeEvent("B", "Action", "FAILURE"), NodeEvent("Root", "Sequence", "FAILURE")],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["B", "C"], "FAILURE", "B")],
            blackboard_state={"q1": True, "q2": False, "q3": False},
        )
    ]
    hyps, engine, _recs, _smap = _pipeline(smap, records, provider)
    hyp = next(h for h in hyps.hypotheses if h.hypothesis_type == HYP_EXECUTION)
    conservative = engine.evaluate(hyp, mode=MODE_CONSERVATIVE)
    simulated = engine.evaluate(hyp, mode=MODE_CONTRACT_SIMULATION)
    assert conservative.counterfactual_validation == VAL_INCONCLUSIVE
    assert "C" in conservative.unknown_nodes
    assert simulated.final_state.get("q3") is True
    assert "C" in simulated.symbolically_executed
    assert "SUCCESSFUL_CONTRACT_EXECUTION" in simulated.assumptions
    assert simulated.counterfactual_validation == VAL_PREVENTS


def test_engine_runs_with_kios_blocked() -> None:
    script = r"""
import sys
class _BlockKios:
    def find_spec(self, name, path=None, target=None):
        if name == "kios" or (isinstance(name, str) and name.startswith("kios.")):
            raise ImportError("blocked")
        return None
sys.meta_path.insert(0, _BlockKios())
from btrace.shared.behavior_contract import BehaviorContract, InMemoryBehaviorContractProvider, collect_contracts
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.semantic_counterfactual import SemanticCounterfactualEngine, MODE_CONSERVATIVE, VAL_PREVENTS
from btrace.shared.semantic_fault import SemanticFaultHypothesis, HYP_EXECUTION
from btrace.shared.state_model import add_effect, eq_true
provider = InMemoryBehaviorContractProvider()
provider.add(BehaviorContract("B", requires=[eq_true("q1")], provides=[add_effect("q2")]))
smap = {
    "Root": FailureNode("Root", -1, "Sequence", 0, 0, 1, None, None, [], []),
    "B": FailureNode("B", -1, "Action", 1, 0, 1, "Root", "Sequence", [], []),
}
records = [TickRecord(
    tick=0,
    node_events=[NodeEvent("B", "Action", "FAILURE"), NodeEvent("Root", "Sequence", "FAILURE")],
    control_flow=[ControlFlowEntry("Root", "Sequence", ["B"], "FAILURE", "B")],
    blackboard_state={"q1": True, "q2": False},
)]
engine = SemanticCounterfactualEngine(
    tick_records=records,
    structure_map=smap,
    contracts=collect_contracts(provider, smap.values()),
    root_node_name="Root",
)
hyp = SemanticFaultHypothesis("H1", HYP_EXECUTION, subject="B", related_behavior="B")
result = engine.evaluate(hyp, mode=MODE_CONSERVATIVE)
assert result.counterfactual_validation == VAL_PREVENTS
print("OK")
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(_CORAL) + (
        os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
    )
    proc = subprocess.run(
        [sys.executable, "-c", script], cwd=str(_CORAL), env=env, capture_output=True, text=True
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "OK" in proc.stdout
