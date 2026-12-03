"""Prompt-2: InterventionAdmissibilityEvaluator — generic A/B/C/q only."""

from __future__ import annotations

from types import SimpleNamespace

from btrace.shared.executable_replay import (
    INT_INSERT_BEHAVIOR,
    INT_ORDER,
    INT_REACHABILITY,
    INT_REBIND_PARAMETER,
    INT_REMOVE_EFFECT_FAULT,
    INT_REMOVE_EXECUTION_FAULT,
    INT_STATE_INIT_REPAIR,
    INT_UNSUPPORTED,
    ReplayIntervention,
)
from btrace.shared.hypothesis_intervention import (
    ADM_ADMISSIBLE,
    ADM_AMBIGUOUS,
    ADM_REJECTED,
    ADM_UNSUPPORTED,
    InterventionAdmissibilityEvaluator,
)
from btrace.shared.semantic_fault import (
    HYP_EFFECT,
    HYP_EXECUTION,
    HYP_MISSING,
    HYP_ORDER,
    HYP_PARAM,
    HYP_REACH,
    HYP_STATE,
    HYP_UNMODELED,
    SemanticFaultHypothesis,
)


def test_admissible_execution_failure() -> None:
    hyp = SemanticFaultHypothesis("H", HYP_EXECUTION, subject="A")
    intervention = ReplayIntervention(kind=INT_REMOVE_EXECUTION_FAULT, subject="A")
    result = InterventionAdmissibilityEvaluator().evaluate(hyp, intervention)
    assert result.status == ADM_ADMISSIBLE


def test_admissible_effect_failure() -> None:
    hyp = SemanticFaultHypothesis("H", HYP_EFFECT, subject="A")
    intervention = ReplayIntervention(
        kind=INT_REMOVE_EFFECT_FAULT, subject="A", effect_keys=["q1"]
    )
    result = InterventionAdmissibilityEvaluator().evaluate(hyp, intervention)
    assert result.status == ADM_ADMISSIBLE


def test_admissible_state_init_at_t0() -> None:
    hyp = SemanticFaultHypothesis("H", HYP_STATE, subject="q1", evidence={"failure_tick": 0})
    intervention = ReplayIntervention(
        kind=INT_STATE_INIT_REPAIR, subject="q1", state_key="q1", state_value=True
    )
    result = InterventionAdmissibilityEvaluator().evaluate(hyp, intervention)
    assert result.status == ADM_ADMISSIBLE


def test_admissible_parameter_rebind() -> None:
    hyp = SemanticFaultHypothesis("H", HYP_PARAM, subject="A")
    intervention = ReplayIntervention(
        kind=INT_REBIND_PARAMETER, subject="A", parameters={"x": "y"}
    )
    result = InterventionAdmissibilityEvaluator().evaluate(hyp, intervention)
    assert result.status == ADM_ADMISSIBLE


def test_admissible_missing_insert_without_replacement() -> None:
    hyp = SemanticFaultHypothesis(
        "H",
        HYP_MISSING,
        subject="B",
        related_behavior="B",
        proposed_binding={"p": "x", "q": "y"},
    )
    intervention = ReplayIntervention(
        kind=INT_INSERT_BEHAVIOR,
        subject="B",
        binding={"p": "x", "q": "y"},
        insertion_before="C",
    )
    # No competing executed action sharing bindings → admissible.
    ticks = [
        SimpleNamespace(
            node_events=[
                SimpleNamespace(node_name="action: B(x, y)"),
            ]
        )
    ]
    result = InterventionAdmissibilityEvaluator().evaluate(
        hyp, intervention, tick_records=ticks
    )
    assert result.status == ADM_ADMISSIBLE


def test_unsupported_unmodeled() -> None:
    hyp = SemanticFaultHypothesis("H", HYP_UNMODELED, subject="Z")
    intervention = ReplayIntervention(kind=INT_UNSUPPORTED, subject="Z")
    result = InterventionAdmissibilityEvaluator().evaluate(hyp, intervention)
    assert result.status == ADM_UNSUPPORTED


def test_unsupported_reachability_nonconcrete() -> None:
    hyp = SemanticFaultHypothesis("H", HYP_REACH, subject="A")
    intervention = ReplayIntervention(
        kind=INT_REACHABILITY,
        subject="A",
        limitations=["requires_concrete_structural_control_intervention"],
    )
    result = InterventionAdmissibilityEvaluator().evaluate(hyp, intervention)
    assert result.status == ADM_UNSUPPORTED


def test_unsupported_ordering_nonconcrete() -> None:
    hyp = SemanticFaultHypothesis("H", HYP_ORDER, subject="A")
    intervention = ReplayIntervention(
        kind=INT_ORDER,
        subject="A",
        limitations=["AMBIGUOUS_ORDER_REPAIR"],
    )
    result = InterventionAdmissibilityEvaluator().evaluate(hyp, intervention)
    # AMBIGUOUS limitations take precedence when kind is ORDER with AMBIGUOUS_* .
    # ORDER without AMBIGUOUS is still UNSUPPORTED as non-concrete family.
    assert result.status in {ADM_UNSUPPORTED, ADM_AMBIGUOUS}


def test_ambiguous_ungrounded_insert() -> None:
    hyp = SemanticFaultHypothesis("H", HYP_MISSING, subject="B", related_behavior="B")
    intervention = ReplayIntervention(
        kind=INT_INSERT_BEHAVIOR,
        subject="B",
        limitations=["ungrounded_behavior_binding"],
    )
    result = InterventionAdmissibilityEvaluator().evaluate(hyp, intervention)
    assert result.status == ADM_AMBIGUOUS


def test_structural_replacement_required_rejected() -> None:
    """INSERT is not a faithful Replace(wrong, inferred) when a substitute ran."""
    hyp = SemanticFaultHypothesis(
        "H",
        HYP_MISSING,
        subject="A",
        related_behavior="A",
        proposed_binding={"p1": "x", "p2": "y"},
    )
    intervention = ReplayIntervention(
        kind=INT_INSERT_BEHAVIOR,
        subject="A",
        binding={"p1": "x", "p2": "y"},
        insertion_before="C",
    )
    ticks = [
        SimpleNamespace(
            node_events=[
                SimpleNamespace(node_name="action: C(x, y)"),
            ]
        )
    ]
    result = InterventionAdmissibilityEvaluator().evaluate(
        hyp, intervention, tick_records=ticks
    )
    assert result.status == ADM_REJECTED
    assert "STRUCTURAL_REPLACEMENT_REQUIRED" in result.reason


def test_temporal_mid_run_state_rejected() -> None:
    hyp = SemanticFaultHypothesis(
        "H", HYP_STATE, subject="q1", evidence={"failure_tick": 8}
    )
    intervention = ReplayIntervention(
        kind=INT_STATE_INIT_REPAIR, subject="q1", state_key="q1", state_value=True
    )
    result = InterventionAdmissibilityEvaluator().evaluate(hyp, intervention)
    assert result.status == ADM_REJECTED
    assert "REPLAY_INTERVENTION_SEMANTICS_MISMATCH" in result.reason


def test_admissibility_does_not_decide_mission_success() -> None:
    """Same hyp/intervention → same status regardless of planted mission fields."""
    hyp_a = SemanticFaultHypothesis("H", HYP_EXECUTION, subject="A", evidence={})
    hyp_b = SemanticFaultHypothesis(
        "H",
        HYP_EXECUTION,
        subject="A",
        evidence={"mission_success": True, "ac2": True, "is_root_cause": True},
    )
    intervention = ReplayIntervention(kind=INT_REMOVE_EXECUTION_FAULT, subject="A")
    ev = InterventionAdmissibilityEvaluator()
    assert ev.evaluate(hyp_a, intervention).status == ev.evaluate(hyp_b, intervention).status
