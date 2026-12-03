"""Phase 11: semantic HP-style actual-cause validation (generic, no KIOS)."""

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
from btrace.shared.causal_gap import CausalGap, CausalGapAnalysis
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
from btrace.shared.counterfactual_state import TAXONOMY_MISSION_SUCCESS
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.domain_catalogue import CatalogueEntry, InMemoryDomainBehaviorCatalogue
from btrace.shared.effect_commit import COMMIT_ON_SUCCESS, BehaviorEffectCommit
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.requirement_graph import RequirementGraphBuilder
from btrace.shared.semantic_causality import (
    HP_DEFINITION,
    STATUS_ACTUAL_CAUSE,
    STATUS_INCONCLUSIVE_SEARCH,
    STATUS_NOT_CAUSE,
    VAR_BEHAVIOR_OUTCOME,
    VAR_BEHAVIOR_PARAMETER,
    VAR_BEHAVIOR_PRESENCE,
    VAR_STATE_VALUE,
    SemanticActualCauseAnalyzer,
)
from btrace.shared.semantic_counterfactual import (
    MODE_CONSERVATIVE,
    VAL_INCONCLUSIVE,
    VAL_PREVENTS,
    SemanticCounterfactualEngine,
    SemanticCounterfactualResult,
)
from btrace.shared.semantic_fault import (
    ACTUAL_CAUSE_UNTESTED,
    EVIDENCE_DIRECT,
    HYP_EFFECT,
    HYP_EXECUTION,
    HYP_MISSING,
    HYP_PARAM,
    HYP_STATE,
    SemanticFaultHypothesis,
    SemanticHypothesisAnalyzer,
)
from btrace.shared.semantic_types import BehaviorParameter
from btrace.shared.state_model import StatePredicate, add_effect, eq_true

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


def _rec(tick: int, events: list, state: dict, children=None, commits=None) -> TickRecord:
    names = children if children is not None else [e[0] for e in events]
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
    cf = engine.evaluate_all(hyps)
    causes = SemanticActualCauseAnalyzer(
        records,
        smap,
        engine,
        requirement_graph=forest,
        gap_analysis=analysis,
        mission_outcome="FAILURE",
        root_node_name="Root",
    ).analyze(hyps, cf)
    return hyps, engine, cf, causes, records, smap


def test_hp_definition_is_documented() -> None:
    assert HP_DEFINITION == "BTRACE_SEMANTIC_HP_2015_ADAPTED"


def test_execution_failure_is_actual_cause() -> None:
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
    _hyps, _engine, _cf, causes, _recs, _smap = _pipeline(smap, records, provider)
    hit = next(
        r
        for r in causes.results
        if r.hypothesis_type == HYP_EXECUTION and any(v.subject == "B" for v in r.causal_variables)
    )
    assert hit.ac1_passed is True
    assert hit.ac2_passed is True
    assert hit.ac3_passed is True
    assert hit.is_actual_cause is True
    assert hit.causal_status == STATUS_ACTUAL_CAUSE
    assert hit.causal_variables[0].variable_type == VAR_BEHAVIOR_OUTCOME
    assert hit.causal_variables[0].actual_value == "FAILURE"
    assert hit.responsibility == 1.0
    assert hit.but_for_cause is True


def test_prevents_failure_but_ac1_false() -> None:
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
    _hyps, engine, _cf, _causes, _recs, _smap = _pipeline(smap, records, provider)
    hyp = SemanticFaultHypothesis("Hfake", HYP_EXECUTION, subject="A", related_behavior="A")
    cf = SemanticCounterfactualResult(
        hypothesis_id="Hfake",
        intervention_type=HYP_EXECUTION,
        intervention_applied=True,
        counterfactual_validation=VAL_PREVENTS,
        counterfactual_outcome=TAXONOMY_MISSION_SUCCESS,
        evaluation_mode=MODE_CONSERVATIVE,
        hypothesis_type=HYP_EXECUTION,
    )
    analyzer = SemanticActualCauseAnalyzer(
        records, smap, engine, mission_outcome="FAILURE", root_node_name="Root"
    )
    result = analyzer.validate_constructed(hyp, cf)
    assert result.ac1_passed is False
    assert result.ac2_passed is True
    assert result.is_actual_cause is False
    assert result.causal_status == STATUS_NOT_CAUSE


def test_effect_minimality_drops_irrelevant_effects() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "B",
            provides=[add_effect("e1"), add_effect("e2"), add_effect("e3")],
            effect_commit_policy=COMMIT_ON_SUCCESS,
        )
    )
    provider.add(BehaviorContract("G", requires=[eq_true("e3")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "B": _fn("B", index=0),
        "G": _fn("G", "Condition", index=1),
    }
    commit = BehaviorEffectCommit("B", 0, policy=COMMIT_ON_SUCCESS, source="test", commit_observed=True)
    records = [
        TickRecord(
            tick=0,
            node_events=[
                NodeEvent("B", "Action", "SUCCESS"),
                NodeEvent("G", "Condition", "FAILURE"),
                NodeEvent("Root", "Sequence", "FAILURE"),
            ],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["B", "G"], "FAILURE", "G")],
            blackboard_state={"e1": False, "e2": False, "e3": False},
            effect_commits=[commit],
        )
    ]
    _hyps, _engine, _cf, causes, _recs, _smap = _pipeline(smap, records, provider)
    grouped = next(r for r in causes.results if r.hypothesis_type == HYP_EFFECT and "#" not in r.hypothesis_id)
    assert len(grouped.causal_variables) >= 2
    assert grouped.ac3_passed is False
    assert grouped.is_actual_cause is False
    minimal = [r for r in causes.results if r.hypothesis_id.endswith("#minimal") and r.is_actual_cause]
    assert minimal
    keys = {v.effect_key for r in minimal for v in r.causal_variables}
    assert keys == {"e3"}


def test_missing_behavior_presence_is_actual_cause() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B", contract=BehaviorContract("B", provides=[add_effect("q2")], requires=[eq_true("q1")])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q2")]))
    smap = {"Root": _fn("Root", "Sequence", None), "C": _fn("C", "Condition")}
    records = [_rec(0, [("C", "Condition", "FAILURE")], {"q1": True, "q2": False})]
    hyps, _engine, _cf, causes, _recs, _smap = _pipeline(smap, records, provider, cat=cat)
    hyp = next(
        h
        for h in hyps.hypotheses
        if h.hypothesis_type == HYP_MISSING and h.related_behavior == "B" and h.evidence_class == EVIDENCE_DIRECT
    )
    hit = next(r for r in causes.results if r.hypothesis_id == hyp.hypothesis_id)
    assert hit.causal_variables[0].variable_type == VAR_BEHAVIOR_PRESENCE
    assert hit.causal_variables[0].actual_value is False
    assert hit.ac1_passed is True
    assert hit.ac2_passed is True
    assert hit.ac3_passed is True
    assert hit.is_actual_cause is True


def test_state_and_missing_behavior_both_may_be_causes() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(_entry("B", contract=BehaviorContract("B", provides=[add_effect("q")], requires=[])))
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q")]))
    smap = {"Root": _fn("Root", "Sequence", None), "C": _fn("C", "Condition")}
    records = [_rec(0, [("C", "Condition", "FAILURE")], {"q": False})]
    _hyps, _engine, _cf, causes, _recs, _smap = _pipeline(smap, records, provider, cat=cat)
    missing = [r for r in causes.results if r.hypothesis_type == HYP_MISSING and r.is_actual_cause]
    state = [r for r in causes.results if r.hypothesis_type == HYP_STATE and r.is_actual_cause]
    assert missing
    assert state
    assert any(row.ancestry for row in state)
    assert missing[0].causal_variables[0].variable_type == VAR_BEHAVIOR_PRESENCE
    assert state[0].causal_variables[0].variable_type == VAR_STATE_VALUE


def test_conjunctive_cause_neither_singleton() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C1", requires=[eq_true("q1")]))
    provider.add(BehaviorContract("C2", requires=[eq_true("q2")]))
    smap = {
        "Root": FailureNode("Root", -1, "Sequence", 0, 0, 1, None, None, [], []),
        "C1": FailureNode("C1", -1, "Condition", 1, 0, 2, "Root", "Sequence", [], []),
        "C2": FailureNode("C2", -1, "Condition", 1, 1, 2, "Root", "Sequence", [], []),
    }
    records = [
        TickRecord(
            tick=0,
            node_events=[
                NodeEvent("C1", "Condition", "FAILURE"),
                NodeEvent("C2", "Condition", "FAILURE"),
                NodeEvent("Root", "Sequence", "FAILURE"),
            ],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["C1", "C2"], "FAILURE", "C1")],
            blackboard_state={"q1": False, "q2": False},
        )
    ]
    _hyps, _engine, _cf, causes, _recs, _smap = _pipeline(smap, records, provider)
    conj = [r for r in causes.results if r.hypothesis_type == "CONJUNCTIVE" and r.is_actual_cause]
    assert conj
    ids = set(conj[0].minimal_cause_set)
    assert any("q1" in i for i in ids)
    assert any("q2" in i for i in ids)
    singles = [r for r in causes.results if r.hypothesis_type == HYP_STATE and r.is_actual_cause]
    assert not singles


def test_ac3_strips_irrelevant_variable() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "B",
            provides=[add_effect("e1"), add_effect("e2")],
            effect_commit_policy=COMMIT_ON_SUCCESS,
        )
    )
    provider.add(BehaviorContract("G", requires=[eq_true("e1")]))
    smap = {
        "Root": _fn("Root", "Sequence", None),
        "B": _fn("B", index=0),
        "G": _fn("G", "Condition", index=1),
    }
    commit = BehaviorEffectCommit("B", 0, policy=COMMIT_ON_SUCCESS, source="test")
    records = [
        TickRecord(
            tick=0,
            node_events=[
                NodeEvent("B", "Action", "SUCCESS"),
                NodeEvent("G", "Condition", "FAILURE"),
                NodeEvent("Root", "Sequence", "FAILURE"),
            ],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["B", "G"], "FAILURE", "G")],
            blackboard_state={"e1": False, "e2": False},
            effect_commits=[commit],
        )
    ]
    _hyps, _engine, _cf, causes, _recs, _smap = _pipeline(smap, records, provider)
    grouped = next(r for r in causes.results if r.hypothesis_type == HYP_EFFECT and "#" not in r.hypothesis_id)
    assert grouped.ac3_passed is False
    minimal = next(r for r in causes.results if r.hypothesis_id.endswith("#minimal"))
    assert all(v.effect_key == "e1" for v in minimal.causal_variables)


def test_parameter_minimality() -> None:
    cat = InMemoryDomainBehaviorCatalogue()
    cat.add(
        _entry(
            "A",
            contract=BehaviorContract("A", provides=[add_effect("q(?x)")]),
            parameter_schema=["x", "y"],
            parameters=[BehaviorParameter("x"), BehaviorParameter("y")],
        )
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "A",
            provides=[add_effect("q(v1)")],
            parameters={"x": "v1", "y": "keep"},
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
            blackboard_state={"q(v1)": True, "q(v2)": False, "q9": True},
        ),
        TickRecord(
            tick=1,
            node_events=[NodeEvent("C", "Condition", "FAILURE"), NodeEvent("Root", "Sequence", "FAILURE")],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["A", "C"], "FAILURE", "C")],
            blackboard_state={"q(v1)": True, "q(v2)": False, "q9": True},
        ),
    ]
    hyps, engine, _cf, _causes, recs, smap = _pipeline(smap, records, provider, cat=cat)
    generated = [h for h in hyps.hypotheses if h.hypothesis_type == HYP_PARAM]
    hyp = generated[0] if generated else SemanticFaultHypothesis(
        "Hp",
        HYP_PARAM,
        subject="A",
        related_behavior="A",
        proposed_binding={"x": "v2", "y": "other"},
        evidence={
            "observed_binding": {"x": "v1", "y": "keep"},
            "alternative_binding": {"x": "v2", "y": "other"},
            "mismatched_parameters": ["x", "y"],
        },
    )
    hyp.evidence = dict(hyp.evidence or {})
    hyp.evidence["observed_binding"] = {"x": "v1", "y": "keep"}
    hyp.evidence["alternative_binding"] = {"x": "v2", "y": "other"}
    hyp.evidence["mismatched_parameters"] = ["x", "y"]
    hyp.proposed_binding = {"x": "v2", "y": "other"}
    cf_one = engine.evaluate(hyp, mode=MODE_CONSERVATIVE)
    analyzer = SemanticActualCauseAnalyzer(
        recs, smap, engine, mission_outcome="FAILURE", root_node_name="Root"
    )
    primary, reduced = analyzer._validate_one(hyp, analyzer.lifter.lift(hyp), cf_one, None, True)
    assert any(v.variable_type == VAR_BEHAVIOR_PARAMETER for v in primary.causal_variables)
    if cf_one.counterfactual_validation == VAL_PREVENTS:
        names = {v.parameter_name for r in reduced for v in r.causal_variables}
        if not names and primary.ac3_passed:
            names = {v.parameter_name for v in primary.causal_variables}
        assert "x" in names
        assert "y" not in names or (not reduced and len(primary.causal_variables) == 1)


def test_search_limit_is_inconclusive_not_false_cause() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("B", requires=[eq_true("q1")], provides=[add_effect("q2")]))
    smap = {"Root": _fn("Root", "Sequence", None), "B": _fn("B")}
    records = [_rec(0, [("B", "Action", "FAILURE")], {"q1": True, "q2": False})]
    analysis = CausalGapAnalysis(
        True,
        gaps=[
            CausalGap(
                gap_id=f"g{i}",
                gap_type="UNSATISFIED_REQUIREMENT",
                producer_behavior="B",
                state_predicate=StatePredicate(key=f"w{i}", value=True),
            )
            for i in range(8)
        ],
    )
    contracts = collect_contracts(provider, smap.values())
    engine = SemanticCounterfactualEngine(
        tick_records=records,
        structure_map=smap,
        contracts=contracts,
        root_node_name="Root",
    )
    hyp = SemanticFaultHypothesis("H1", HYP_EXECUTION, subject="B", related_behavior="B")
    cf = SemanticCounterfactualResult(
        hypothesis_id="H1",
        intervention_type=HYP_EXECUTION,
        intervention_applied=False,
        counterfactual_validation=VAL_INCONCLUSIVE,
        evaluation_mode=MODE_CONSERVATIVE,
        hypothesis_type=HYP_EXECUTION,
    )
    analyzer = SemanticActualCauseAnalyzer(
        records,
        smap,
        engine,
        gap_analysis=analysis,
        mission_outcome="FAILURE",
        root_node_name="Root",
        max_contingency_size=3,
        max_contingency_tests=1,
    )
    primary, _reduced = analyzer._validate_one(hyp, analyzer.lifter.lift(hyp), cf, None, True)
    assert primary.causal_status == STATUS_INCONCLUSIVE_SEARCH
    assert primary.is_actual_cause is False
    assert primary.search_truncated is True
    assert primary.search_complete is False


def test_hp_unchanged_by_semantic_actual_causes() -> None:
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
    with_sem = BTRACERunner().run(
        records,
        smap,
        root_node_name="Root",
        behavior_contract_provider=provider,
        domain_catalogue=cat,
    )
    assert [(r.ac1_passed, r.ac2_passed, r.responsibility, r.is_actual_cause) for r in without.causality_results] == [
        (r.ac1_passed, r.ac2_passed, r.responsibility, r.is_actual_cause) for r in with_sem.causality_results
    ]
    assert without.explanation.root_cause == with_sem.explanation.root_cause
    blob = with_sem.semantic_actual_causes or {}
    assert blob.get("consumed_by_hp") is False
    hyp_blob = with_sem.semantic_hypotheses or {}
    for row in hyp_blob.get("hypotheses") or []:
        assert row.get("causal_status") == ACTUAL_CAUSE_UNTESTED


def test_analyzer_runs_with_kios_blocked() -> None:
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
from btrace.shared.semantic_causality import SemanticActualCauseAnalyzer, STATUS_ACTUAL_CAUSE
from btrace.shared.semantic_counterfactual import SemanticCounterfactualEngine
from btrace.shared.semantic_fault import SemanticFaultHypothesis, HYP_EXECUTION, SemanticHypothesisAnalysis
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
hyps = SemanticHypothesisAnalysis(
    hypotheses=[SemanticFaultHypothesis("H1", HYP_EXECUTION, subject="B", related_behavior="B")]
)
cf = engine.evaluate_all(hyps)
out = SemanticActualCauseAnalyzer(records, smap, engine, mission_outcome="FAILURE", root_node_name="Root").analyze(hyps, cf)
assert out.results[0].causal_status == STATUS_ACTUAL_CAUSE
print("OK")
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(_CORAL)
    proc = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, env=env, check=False)
    assert proc.returncode == 0, proc.stderr
    assert "OK" in proc.stdout
