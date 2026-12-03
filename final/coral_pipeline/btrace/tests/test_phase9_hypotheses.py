"""Phase 9: typed semantic fault hypotheses (generic, no KIOS)."""

from __future__ import annotations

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
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.domain_catalogue import CatalogueEntry, InMemoryDomainBehaviorCatalogue
from btrace.shared.effect_commit import COMMIT_ON_SUCCESS, COMMIT_UNKNOWN
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.requirement_graph import RequirementGraphBuilder
from btrace.shared.semantic_fault import (
    ACTUAL_CAUSE_UNTESTED,
    EVIDENCE_DIRECT,
    EVIDENCE_MULTI,
    HYP_EFFECT,
    HYP_ENV,
    HYP_EXECUTION,
    HYP_MISSING,
    HYP_ORDER,
    HYP_PARAM,
    HYP_REACH,
    HYP_STATE,
    HYP_UNMODELED,
    SemanticHypothesisAnalyzer,
)
from btrace.shared.semantic_types import BehaviorParameter
from btrace.shared.state_model import (
    ROLE_OUTCOME,
    VARIABLE_ENVIRONMENTAL,
    add_effect,
    eq_true,
)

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


def _rec(tick: int, events: list, state: dict, commits=None) -> TickRecord:
    names = [e[0] for e in events]
    failed = next((n for n, _t, st in events if st == "FAILURE"), None)
    return TickRecord(
        tick=tick,
        node_events=[NodeEvent(n, t, st) for n, t, st in events],
        control_flow=[
            ControlFlowEntry("Root", "Sequence", names, "FAILURE" if failed else "SUCCESS", failed)
        ],
        blackboard_state=dict(state),
        effect_commits=list(commits or []),
    )


def _entry(bid: str, **kwargs) -> CatalogueEntry:
    contract = kwargs.pop("contract")
    return CatalogueEntry(behavior_id=bid, contract=contract, **kwargs)


def _analyze(smap, records, provider, cat=None, variable_types=None):
    analysis = CausalGapAnalyzer(
        smap,
        records,
        contract_provider=provider,
        domain_catalogue=cat,
        variable_types=variable_types,
    ).analyze()
    pops = analysis.populations or {}
    forest = RequirementGraphBuilder(
        state_view=ExecutionStateView.from_tick_records(records),
        domain_catalogue=cat,
        absent_state_means="UNAVAILABLE",
        tree_schema_ids=pops.get("tree_schema_ids"),
        executed_schema_ids=pops.get("executed_schema_ids"),
        variable_types=variable_types,
    ).build(analysis)
    contracts = collect_contracts(provider, smap.values())
    hyps = SemanticHypothesisAnalyzer(
        tick_records=records,
        structure_map=smap,
        contracts=contracts,
        state_view=ExecutionStateView.from_tick_records(records),
    ).generate(analysis, forest)
    return analysis, forest, hyps


def _types(hyps):
    return {h.hypothesis_type for h in hyps.hypotheses}


def test_execution_failure_when_requirements_hold() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("B", requires=[eq_true("q1")]))
    smap = {"Root": _fn("Root", "Sequence", None), "B": _fn("B")}
    records = [_rec(0, [("B", "Action", "FAILURE")], {"q1": True})]
    _analysis, _forest, hyps = _analyze(smap, records, provider)
    types = _types(hyps)
    assert HYP_EXECUTION in types
    exec_h = next(h for h in hyps.hypotheses if h.hypothesis_type == HYP_EXECUTION)
    assert exec_h.related_behavior == "B"
    assert exec_h.causal_status == ACTUAL_CAUSE_UNTESTED
    assert exec_h.evidence.get("requirements_satisfied") == "1/1"
    assert hyps.consumed_by_hp is False


def test_effect_failure_with_confirmed_commit() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "B",
            provides=[add_effect("q2"), add_effect("q3")],
            effect_commit_policy=COMMIT_ON_SUCCESS,
        )
    )
    smap = {"Root": _fn("Root", "Sequence", None), "B": _fn("B")}
    records = [
        _rec(0, [("B", "Action", "SUCCESS")], {"q2": False, "q3": False}),
        _rec(1, [("B", "Action", "SUCCESS")], {"q2": False, "q3": False}),
    ]
    _analysis, _forest, hyps = _analyze(smap, records, provider)
    effects = [h for h in hyps.hypotheses if h.hypothesis_type == HYP_EFFECT]
    assert len(effects) == 1
    missing = set(effects[0].evidence.get("missing_effects") or [])
    assert missing == {"q2", "q3"}
    assert effects[0].causal_status == ACTUAL_CAUSE_UNTESTED


def test_unknown_commit_is_not_strong_effect_failure() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "B",
            provides=[add_effect("q2")],
            effect_commit_policy=COMMIT_UNKNOWN,
        )
    )
    smap = {"Root": _fn("Root", "Sequence", None), "B": _fn("B")}
    records = [_rec(0, [("B", "Action", "SUCCESS")], {"q2": False})]
    _analysis, _forest, hyps = _analyze(smap, records, provider)
    assert HYP_EFFECT not in _types(hyps)
    assert any(h.hypothesis_type == HYP_UNMODELED for h in hyps.hypotheses)


def test_direct_missing_behavior_candidate() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("A", contract=BehaviorContract("A", provides=[add_effect("q2")], requires=[eq_true("q1")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q2")]))
    smap = {"Root": _fn("Root", "Sequence", None), "C": _fn("C")}
    records = [_rec(0, [("C", "Action", "FAILURE")], {"q1": True, "q2": False})]
    _analysis, _forest, hyps = _analyze(smap, records, provider, cat=cat)
    missing = [h for h in hyps.hypotheses if h.hypothesis_type == HYP_MISSING]
    assert any(h.related_behavior == "A" and h.evidence_class == EVIDENCE_DIRECT for h in missing)
    assert all(h.causal_status == ACTUAL_CAUSE_UNTESTED for h in missing)


def test_alternative_missing_behaviors_no_winner() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("A", contract=BehaviorContract("A", provides=[add_effect("q2")])))
    cat.add(_entry("B", contract=BehaviorContract("B", provides=[add_effect("q2")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q2")]))
    smap = {"Root": _fn("Root", "Sequence", None), "C": _fn("C")}
    records = [_rec(0, [("C", "Action", "FAILURE")], {"q2": False})]
    _analysis, _forest, hyps = _analyze(smap, records, provider, cat=cat)
    missing = [h for h in hyps.hypotheses if h.hypothesis_type == HYP_MISSING]
    schemas = {h.related_behavior for h in missing}
    assert schemas == {"A", "B"}
    assert all(h.alternatives for h in missing)
    assert all(s.to_dict().get("winner") is None for s in hyps.sets)


def test_multi_step_missing_requires_additional_behavior() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B", contract=BehaviorContract("B", provides=[add_effect("q3")], requires=[eq_true("q2")])))
    cat.add(_entry("A", contract=BehaviorContract("A", provides=[add_effect("q2")], requires=[eq_true("q1")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q3")]))
    smap = {"Root": _fn("Root", "Sequence", None), "C": _fn("C")}
    records = [_rec(0, [("C", "Action", "FAILURE")], {"q1": True, "q2": False, "q3": False})]
    _analysis, _forest, hyps = _analyze(smap, records, provider, cat=cat)
    b_hyps = [h for h in hyps.hypotheses if h.hypothesis_type == HYP_MISSING and h.related_behavior == "B"]
    assert b_hyps
    assert b_hyps[0].evidence_class == EVIDENCE_MULTI


def test_parameter_grounding_mismatch() -> None:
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
        "C": _fn("C", index=1),
    }
    records = [
        TickRecord(
            tick=0,
            node_events=[NodeEvent("A", "Action", "SUCCESS")],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["A", "C"], "RUNNING", None)],
            blackboard_state={"q(v1)": True, "q(v2)": False},
        ),
        TickRecord(
            tick=1,
            node_events=[NodeEvent("C", "Action", "FAILURE"), NodeEvent("Root", "Sequence", "FAILURE")],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["A", "C"], "FAILURE", "C")],
            blackboard_state={"q(v1)": True, "q(v2)": False},
        ),
    ]
    _analysis, _forest, hyps = _analyze(smap, records, provider, cat=cat)
    params = [h for h in hyps.hypotheses if h.hypothesis_type == HYP_PARAM]
    assert params
    ev = params[0].evidence
    assert ev.get("observed_binding", {}).get("x") == "v1"
    assert ev.get("required_binding", {}).get("x") == "v2"
    assert params[0].causal_status == ACTUAL_CAUSE_UNTESTED


def test_reachability_not_missing_when_in_tree() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("A", contract=BehaviorContract("A", provides=[add_effect("q")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", provides=[add_effect("q")]))
    provider.add(BehaviorContract("C", requires=[eq_true("q")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "A": _fn("A", index=0),
        "C": _fn("C", index=1),
    }
    records = [_rec(0, [("C", "Action", "FAILURE")], {"q": False})]
    _analysis, _forest, hyps = _analyze(smap, records, provider, cat=cat)
    types = _types(hyps)
    assert HYP_REACH in types
    assert not any(h.hypothesis_type == HYP_MISSING and h.related_behavior == "A" for h in hyps.hypotheses)
    reach = next(h for h in hyps.hypotheses if h.hypothesis_type == HYP_REACH)
    assert reach.evidence.get("in_current_tree") is True
    assert reach.evidence.get("executed") is False


def test_ordering_when_producer_executes_after_consumer() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("A", contract=BehaviorContract("A", provides=[add_effect("q")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q")]))
    provider.add(BehaviorContract("A", provides=[add_effect("q")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "C": _fn("C", index=0),
        "A": _fn("A", index=1),
    }
    records = [
        _rec(0, [("C", "Action", "FAILURE")], {"q": False}),
        TickRecord(
            tick=1,
            node_events=[NodeEvent("A", "Action", "SUCCESS")],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["C", "A"], "SUCCESS", None)],
            blackboard_state={"q": True},
        ),
    ]
    _analysis, _forest, hyps = _analyze(smap, records, provider, cat=cat)
    assert any(h.hypothesis_type == HYP_ORDER for h in hyps.hypotheses)
    assert not any(h.hypothesis_type == HYP_MISSING and h.related_behavior == "A" for h in hyps.hypotheses)


def test_environmental_state_not_missing_producer() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("B", requires=[eq_true("q")]))
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("P", contract=BehaviorContract("P", provides=[add_effect("q")])))
    smap = {"Root": _fn("Root", "Sequence", None), "B": _fn("B")}
    records = [_rec(0, [("B", "Action", "FAILURE")], {"q": False})]
    _analysis, _forest, hyps = _analyze(
        smap, records, provider, cat=cat, variable_types={"q": VARIABLE_ENVIRONMENTAL}
    )
    types = _types(hyps)
    assert HYP_ENV in types
    assert HYP_MISSING not in types


def test_outcome_is_diagnostic_not_state_requirement_failure() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "Goal",
            requires=[eq_true("q")],
            metadata={"semantic_role": ROLE_OUTCOME},
        )
    )
    smap = {"Root": _fn("Root", "Sequence", None), "Goal": _fn("Goal", "Condition")}
    records = [_rec(0, [("Goal", "Condition", "FAILURE")], {"q": False})]
    _analysis, _forest, hyps = _analyze(smap, records, provider)
    assert not any(
        h.hypothesis_type == HYP_STATE and h.related_requirement == "q" for h in hyps.hypotheses
    )
    assert any(d.get("predicate") == "q" for d in hyps.diagnostic_objectives)


def test_unknown_requirement_is_unmodeled_not_confident_execution() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("B", requires=[eq_true("q1")]))
    smap = {"Root": _fn("Root", "Sequence", None), "B": _fn("B")}
    records = [_rec(0, [("B", "Action", "FAILURE")], {})]
    _analysis, _forest, hyps = _analyze(smap, records, provider)
    types = _types(hyps)
    assert HYP_EXECUTION not in types or any(
        h.hypothesis_type == HYP_EXECUTION and h.confidence_class == "INSUFFICIENT_EVIDENCE"
        for h in hyps.hypotheses
    )
    assert HYP_UNMODELED in types


def test_hypotheses_not_fed_to_hp() -> None:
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
    with_h = BTRACERunner().run(
        records,
        smap,
        root_node_name="Root",
        behavior_contract_provider=provider,
        domain_catalogue=cat,
    )
    assert [(r.ac1_passed, r.ac2_passed, r.responsibility, r.is_actual_cause) for r in without.causality_results] == [
        (r.ac1_passed, r.ac2_passed, r.responsibility, r.is_actual_cause) for r in with_h.causality_results
    ]
    assert without.explanation.root_cause == with_h.explanation.root_cause
    blob = with_h.semantic_hypotheses or {}
    assert blob.get("consumed_by_hp") is False
    assert all(h.get("causal_status") == ACTUAL_CAUSE_UNTESTED for h in blob.get("hypotheses") or [])
    assert all(h.get("is_actual_cause") is False for h in blob.get("hypotheses") or [])


def test_analyzer_runs_with_kios_blocked() -> None:
    script = r"""
import sys
class _BlockKios:
    def find_spec(self, name, path=None, target=None):
        if name == "kios" or (isinstance(name, str) and name.startswith("kios.")):
            raise ImportError("blocked")
        return None
sys.meta_path.insert(0, _BlockKios())
from btrace.shared.behavior_contract import BehaviorContract, InMemoryBehaviorContractProvider
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.requirement_graph import RequirementGraphBuilder
from btrace.shared.semantic_fault import SemanticHypothesisAnalyzer, HYP_EXECUTION
from btrace.shared.state_model import eq_true
provider = InMemoryBehaviorContractProvider()
provider.add(BehaviorContract("B", requires=[eq_true("q1")]))
smap = {
    "Root": FailureNode("Root", -1, "Sequence", 0, 0, 1, None, None, [], []),
    "B": FailureNode("B", -1, "Action", 1, 0, 1, "Root", "Sequence", [], []),
}
records = [TickRecord(
    tick=0,
    node_events=[NodeEvent("B", "Action", "FAILURE")],
    control_flow=[ControlFlowEntry("Root", "Sequence", ["B"], "FAILURE", "B")],
    blackboard_state={"q1": True},
)]
analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
forest = RequirementGraphBuilder(state_view=ExecutionStateView.from_tick_records(records)).build(analysis)
hyps = SemanticHypothesisAnalyzer(
    tick_records=records,
    structure_map=smap,
    contracts=[provider.get_contract("B")],
).generate(analysis, forest)
assert any(h.hypothesis_type == HYP_EXECUTION for h in hyps.hypotheses)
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
