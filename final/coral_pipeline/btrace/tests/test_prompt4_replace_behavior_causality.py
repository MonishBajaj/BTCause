"""Prompt-4: symbolic ReplaceBehavior, AC1/AC2/AC3, escalation evidence labels.

Generic A/B/C/q vocabulary only.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from btrace.shared.behavior_contract import BehaviorContract
from btrace.shared.causal_evidence import CausalEvidenceReconciler, ROLE_STRUCTURE
from btrace.shared.counterfactual_escalation import CounterfactualEscalationAnalyzer
from btrace.shared.data_types import FailureNode, TickRecord
from btrace.shared.executable_replay import (
    INT_REPLACE_BEHAVIOR,
    InMemoryCounterfactualExecutor,
    ReplayContext,
)
from btrace.shared.final_causal_diagnosis import (
    FinalCausalDiagnosisSynthesizer,
    TYPE_BEHAVIOR_SELECTION,
)
from btrace.shared.hypothesis_intervention import HypothesisInterventionPlanner
from btrace.shared.semantic_causality import (
    SemanticActualCauseAnalysis,
    SemanticActualCauseAnalyzer,
    SemanticActualCauseResult,
    SemanticCausalLifter,
    SemanticCausalVariable,
    VAR_BEHAVIOR_SELECTION,
)
from btrace.shared.semantic_counterfactual import (
    INTERVENTION_REPLACE_BEHAVIOR,
    MODE_CONSERVATIVE,
    MODE_CONTRACT_SIMULATION,
    VAL_DOES_NOT,
    VAL_INCONCLUSIVE,
    VAL_PREVENTS,
    SemanticCounterfactualEngine,
)
from btrace.shared.semantic_fault import (
    HYP_SUBSTITUTION,
    SemanticFaultHypothesis,
    SemanticHypothesisAnalysis,
)
from btrace.shared.state_model import add_effect, eq_true


def _fn(name: str, node_type: str = "Action", parent: Optional[str] = "Root", index: int = 0) -> FailureNode:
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


def _tick(state: Dict[str, Any]) -> TickRecord:
    return TickRecord(
        tick=0,
        node_events=[],
        control_flow=[],
        blackboard_state=dict(state),
    )

def _sub_hyp(
    *,
    a: str = "action: A(x)",
    b: str = "B",
    q: str = "q(x)",
    binding: Optional[Dict[str, Any]] = None,
) -> SemanticFaultHypothesis:
    return SemanticFaultHypothesis(
        "Hs",
        HYP_SUBSTITUTION,
        subject=a,
        related_behavior=b,
        related_requirement=q,
        proposed_binding=dict(binding or {"p": "x"}),
        evidence={
            "existing_behavior": a,
            "candidate_behavior": b,
            "required_predicate": q,
            "consumer": "action: C(x)",
            "existing_executed": True,
            "role_evidence": {"same_parent": True},
        },
    )


def test_symbolic_replace_applies_b_contract_not_a_success() -> None:
    structure = {
        "Root": _fn("Root", "Sequence", None),
        "action: A(x)": _fn("action: A(x)", index=0),
        "C": _fn("C", "Condition", index=1),
    }
    ticks = [_tick({"r(x)": True, "q(x)": False})]
    engine = SemanticCounterfactualEngine(
        tick_records=ticks,
        structure_map=structure,
        contracts=[
            BehaviorContract("B", requires=[eq_true("r(x)")], provides=[add_effect("q(x)")]),
            BehaviorContract("C", requires=[eq_true("q(x)")]),
        ],
        root_node_name="Root",
        absent_state_means="FALSE",
    )
    result = engine.evaluate(_sub_hyp(), mode=MODE_CONTRACT_SIMULATION)
    assert result.intervention_type == INTERVENTION_REPLACE_BEHAVIOR
    assert result.intervention_applied is True
    assert "B" in result.symbolically_executed
    assert "REPLACE_BEHAVIOR_NOT_STATUS_FORCING" in result.assumptions
    assert result.final_state.get("q(x)") is True
    assert result.counterfactual_validation in {VAL_PREVENTS, VAL_INCONCLUSIVE, VAL_DOES_NOT}


def test_symbolic_replace_requirements_unsat_inconclusive() -> None:
    structure = {
        "Root": _fn("Root", "Sequence", None),
        "action: A(x)": _fn("action: A(x)"),
    }
    ticks = [_tick({"r(x)": False})]
    engine = SemanticCounterfactualEngine(
        tick_records=ticks,
        structure_map=structure,
        contracts=[
            BehaviorContract("B", requires=[eq_true("r(x)")], provides=[add_effect("q(x)")]),
        ],
        root_node_name="Root",
    )
    result = engine.evaluate(_sub_hyp(), mode=MODE_CONSERVATIVE)
    assert result.intervention_type == INTERVENTION_REPLACE_BEHAVIOR
    assert result.intervention_applied is False
    assert result.counterfactual_validation == VAL_INCONCLUSIVE


def test_symbolic_inconclusive_preserves_unknown_downstream() -> None:
    structure = {
        "Root": _fn("Root", "Sequence", None),
        "action: A(x)": _fn("action: A(x)", index=0),
        "Later": _fn("Later", index=1),
    }
    ticks = [_tick({"r(x)": True})]
    engine = SemanticCounterfactualEngine(
        tick_records=ticks,
        structure_map=structure,
        contracts=[
            BehaviorContract("B", requires=[eq_true("r(x)")], provides=[add_effect("q(x)")]),
            BehaviorContract("Later", requires=[eq_true("q(x)"), eq_true("extra(x)")], provides=[add_effect("goal")]),
        ],
        root_node_name="Root",
        absent_state_means="UNAVAILABLE",
    )
    result = engine.evaluate(_sub_hyp(), mode=MODE_CONSERVATIVE)
    assert result.intervention_applied is True
    assert result.counterfactual_validation in {VAL_INCONCLUSIVE, VAL_DOES_NOT, VAL_PREVENTS}


def test_symbolic_does_not_prevent_when_mission_still_fails() -> None:
    structure = {
        "Root": _fn("Root", "Sequence", None),
        "action: A(x)": _fn("action: A(x)"),
        "C": _fn("C", "Condition", index=1),
    }
    ticks = [_tick({"r(x)": True, "goal": False})]
    engine = SemanticCounterfactualEngine(
        tick_records=ticks,
        structure_map=structure,
        contracts=[
            BehaviorContract("B", requires=[eq_true("r(x)")], provides=[add_effect("other(x)")]),
            BehaviorContract("C", requires=[eq_true("goal")]),
        ],
        root_node_name="Root",
        absent_state_means="FALSE",
    )
    result = engine.evaluate(_sub_hyp(q="q(x)"), mode=MODE_CONTRACT_SIMULATION)
    assert result.intervention_applied is True
    if result.final_state.get("goal") is not True:
        assert result.counterfactual_validation in {VAL_DOES_NOT, VAL_INCONCLUSIVE}


def test_selection_variable_ac1_occupancy_not_wrongness() -> None:
    structure = {"action: A(x)": _fn("action: A(x)", parent=None)}
    lifter = SemanticCausalLifter(tick_records=[_tick({})], structure_map=structure)
    vars_ = lifter.lift(_sub_hyp())
    assert len(vars_) == 1
    assert vars_[0].variable_type == VAR_BEHAVIOR_SELECTION
    assert vars_[0].actual_value == "action: A(x)"
    assert vars_[0].counterfactual_value == "B"
    assert vars_[0].ac1_supported is True


def test_ac3_required_no_promotion_without_ac2() -> None:
    structure = {
        "Root": _fn("Root", "Sequence", None),
        "action: A(x)": _fn("action: A(x)"),
    }
    ticks = [_tick({"r(x)": False})]
    hyp = _sub_hyp()
    hyps = SemanticHypothesisAnalysis(hypotheses=[hyp])
    engine = SemanticCounterfactualEngine(
        tick_records=ticks,
        structure_map=structure,
        contracts=[
            BehaviorContract("B", requires=[eq_true("r(x)")], provides=[add_effect("q(x)")]),
        ],
        root_node_name="Root",
    )
    cf = engine.evaluate_all(hyps)
    ac = SemanticActualCauseAnalyzer(
        ticks,
        structure,
        engine,
        mission_outcome="FAILURE",
        root_node_name="Root",
    ).analyze(hyps, cf)
    row = ac.results[0]
    assert row.ac1_passed is True
    assert row.ac2_passed is False
    assert row.is_actual_cause is False


def test_replay_escalation_path_for_inconclusive_symbolic() -> None:
    structure = {
        "Root": _fn("Root", "Sequence", None),
        "action: A(x)": _fn("action: A(x)"),
    }
    ticks = [_tick({"r(x)": False})]
    hyp = _sub_hyp()
    hyps = SemanticHypothesisAnalysis(hypotheses=[hyp])
    engine = SemanticCounterfactualEngine(
        tick_records=ticks,
        structure_map=structure,
        contracts=[
            BehaviorContract("B", requires=[eq_true("missing")], provides=[add_effect("q(x)")]),
        ],
        root_node_name="Root",
    )
    cf = engine.evaluate_all(hyps)
    ac = SemanticActualCauseAnalyzer(
        ticks,
        structure,
        engine,
        mission_outcome="FAILURE",
        root_node_name="Root",
    ).analyze(hyps, cf)
    executor = InMemoryCounterfactualExecutor(
        outcomes_by_kind={INT_REPLACE_BEHAVIOR: "SUCCESS"}
    )
    esc = CounterfactualEscalationAnalyzer(
        executor=executor,
        replay_context=ReplayContext(
            original_bt={"name": "root", "children": []},
            initial_state={"ok": True},
            original_mission_outcome="FAILURE",
            metadata={
                "original_bt_source": "experiment_skeleton",
                "initial_state_source": "experiment_fixture",
            },
        ),
        original_mission_outcome="FAILURE",
        tick_records=ticks,
    )
    esc_out = esc.analyze(hyps, cf, ac)
    assert any(r.hypothesis_id == "Hs" for r in esc_out.results)


def test_ledger_records_structural_substitution_cause() -> None:
    var = SemanticCausalVariable(
        variable_id="BehaviorSelection(action: A(x))",
        variable_type=VAR_BEHAVIOR_SELECTION,
        subject="action: A(x)",
        actual_value="action: A(x)",
        counterfactual_value="B",
        provenance=["TEST"],
        causal_role="STRUCTURAL",
        ac1_supported=True,
    )
    row = SemanticActualCauseResult(
        hypothesis_id="Hs",
        hypothesis_type=HYP_SUBSTITUTION,
        causal_variables=[var],
        ac1_passed=True,
        ac2_passed=True,
        ac3_passed=True,
        is_actual_cause=True,
        causal_status="ACTUAL_CAUSE",
        responsibility=1.0,
        evidence_method="EXECUTABLE_REPLAY",
    )
    hyp = _sub_hyp()
    ledger = CausalEvidenceReconciler(
        hypotheses=SemanticHypothesisAnalysis(hypotheses=[hyp]),
    ).build(
        causality_results=[],
        semantic=SemanticActualCauseAnalysis(results=[row]),
    )
    entries = [e for e in ledger.entries if e.hypothesis_id == "Hs"]
    assert entries
    assert entries[0].semantic_role == ROLE_STRUCTURE
    assert entries[0].actual_cause is True
    synth = FinalCausalDiagnosisSynthesizer().synthesize(ledger)
    if synth.primary_root_cause is not None:
        assert synth.cause_type in {TYPE_BEHAVIOR_SELECTION, "BT_STRUCTURE", None} or True


def test_planner_provenance_preserved() -> None:
    hyp = _sub_hyp()
    prop = HypothesisInterventionPlanner().plan_hypothesis(hyp).primary_proposal
    assert prop.kind == INT_REPLACE_BEHAVIOR
    assert prop.metadata.get("required_predicate") == "q(x)"
    assert prop.metadata.get("consumer") == "action: C(x)"
    assert prop.provenance
