"""Phase 16: counterfactual escalation for symbolic UNKNOWN."""

from __future__ import annotations

from typing import List, Optional, Sequence

from btrace.shared.counterfactual_escalation import (
    AC2_EXECUTABLE_REPLAY,
    AC2_SATISFIED_REPLAY,
    AC2_VIOLATED_REPLAY,
    EVIDENCE_REPLAY_RESOLVED_UNKNOWN,
    NOT_ELIGIBLE,
    REPLAY_INCONCLUSIVE,
    REPLAY_UNSUPPORTED,
    RESOLVED_FAILURE,
    RESOLVED_SUCCESS,
    SYMBOLIC_ALREADY_DECIDED,
    CounterfactualEscalationAnalyzer,
    apply_escalation_to_actual_causes,
    evaluate_escalation_eligibility,
    intervention_from_hypothesis,
)
from btrace.shared.data_types import NodeEvent, TickRecord
from btrace.shared.executable_replay import (
    INIT_VERIFIED,
    INT_REMOVE_EFFECT_FAULT,
    INT_REMOVE_EXECUTION_FAULT,
    OUTCOME_FAILURE,
    OUTCOME_SUCCESS,
    InMemoryCounterfactualExecutor,
    ReplayContext,
)
from btrace.shared.semantic_causality import (
    STATUS_INCONCLUSIVE,
    STATUS_NOT_CAUSE,
    VAR_BEHAVIOR_EFFECT_REALIZATION,
    VAR_BEHAVIOR_OUTCOME,
    SemanticActualCauseAnalysis,
    SemanticActualCauseResult,
    SemanticCausalVariable,
)
from btrace.shared.semantic_counterfactual import (
    VAL_DOES_NOT,
    VAL_INCONCLUSIVE,
    VAL_PREVENTS,
    SemanticCounterfactualAnalysis,
    SemanticCounterfactualResult,
)
from btrace.shared.semantic_fault import (
    HYP_EFFECT,
    HYP_EXECUTION,
    HYP_MISSING,
    SemanticFaultHypothesis,
    SemanticHypothesisAnalysis,
)


def _var(
    vid: str,
    vtype: str,
    subject: str,
    *,
    effect_key: Optional[str] = None,
    ac1: bool = True,
) -> SemanticCausalVariable:
    return SemanticCausalVariable(
        variable_id=vid,
        variable_type=vtype,
        subject=subject,
        actual_value=False,
        counterfactual_value=True,
        ac1_supported=ac1,
        effect_key=effect_key,
    )


def _ac_row(
    hid: str,
    variables: Sequence[SemanticCausalVariable],
    *,
    hyp_type: str = HYP_EXECUTION,
    ac1: bool = True,
) -> SemanticActualCauseResult:
    return SemanticActualCauseResult(
        hypothesis_id=hid,
        hypothesis_type=hyp_type,
        causal_variables=list(variables),
        ac1_passed=ac1,
        ac2_passed=False,
        ac3_passed=False,
        is_actual_cause=False,
        causal_status=STATUS_INCONCLUSIVE,
        eligibility="search_inconclusive",
        evidence_method="CONTRACT_SIMULATION",
        evaluation_mode="CONTRACT_SIMULATION",
    )


def _cf(
    hid: str,
    *,
    validation: str = VAL_INCONCLUSIVE,
    outcome: str = "COUNTERFACTUAL_UNKNOWN",
) -> SemanticCounterfactualResult:
    return SemanticCounterfactualResult(
        hypothesis_id=hid,
        intervention_type="SET_NODE_OUTCOME",
        intervention_applied=True,
        counterfactual_validation=validation,
        counterfactual_outcome=outcome,
        evaluation_mode="CONTRACT_SIMULATION",
    )


class _StubCauseAnalyzer:
    def _ac3(self, hyp, variables, mode):
        ids = [v.variable_id for v in variables]
        if len(variables) <= 1:
            return True, [ids]
        return True, [ids]

    def _clone_for_subset(self, hyp, subset):
        clone = SemanticFaultHypothesis(
            hyp.hypothesis_id,
            hyp.hypothesis_type,
            subject=hyp.subject,
            related_behavior=hyp.related_behavior,
            proposed_binding=dict(hyp.proposed_binding or {}),
            evidence=dict(hyp.evidence or {}),
        )
        if hyp.hypothesis_type == HYP_EFFECT:
            clone.evidence["missing_effects"] = [v.effect_key for v in subset if v.effect_key]
        return clone


def _run_escalation(
    hyp: SemanticFaultHypothesis,
    ac: SemanticActualCauseResult,
    cf: SemanticCounterfactualResult,
    executor: InMemoryCounterfactualExecutor,
    *,
    ticks: Optional[List[TickRecord]] = None,
):
    hyps = SemanticHypothesisAnalysis(hypotheses=[hyp])
    cfa = SemanticCounterfactualAnalysis(results=[cf])
    aca = SemanticActualCauseAnalysis(results=[ac])
    esc_analyzer = CounterfactualEscalationAnalyzer(
        executor=executor,
        replay_context=ReplayContext(initial_state={"ok": True}),
        original_mission_outcome=OUTCOME_FAILURE,
        tick_records=ticks or [],
    )
    escalation = esc_analyzer.analyze(hyps, cfa, aca)
    updated = apply_escalation_to_actual_causes(
        aca,
        escalation,
        _StubCauseAnalyzer(),  # type: ignore[arg-type]
        hyps,
        escalation_analyzer=esc_analyzer,
    )
    return escalation, updated


def test_symbolic_unknown_replay_success_resolves_ac2() -> None:
    hyp = SemanticFaultHypothesis(
        "H1", HYP_EXECUTION, subject="B", related_behavior="B"
    )
    var = _var("BehaviorOutcome(B)", VAR_BEHAVIOR_OUTCOME, "B")
    esc, updated = _run_escalation(
        hyp,
        _ac_row("H1", [var]),
        _cf("H1"),
        InMemoryCounterfactualExecutor(
            outcomes_by_kind={INT_REMOVE_EXECUTION_FAULT: OUTCOME_SUCCESS}
        ),
    )
    row = esc.results[0]
    assert row.resolved_counterfactual_status == RESOLVED_SUCCESS
    assert row.ac2_evidence == AC2_EXECUTABLE_REPLAY
    cause = next(r for r in updated.results if r.hypothesis_id == "H1")
    assert cause.is_actual_cause
    assert cause.ac2_passed
    assert cause.ac3_passed
    assert cause.evidence_method == EVIDENCE_REPLAY_RESOLVED_UNKNOWN
    assert cause.counterfactual_result["symbolic_ac2"] == "INCONCLUSIVE_SYMBOLIC"
    assert cause.counterfactual_result["replay_ac2"] == AC2_SATISFIED_REPLAY


def test_symbolic_unknown_replay_failure_violates_ac2() -> None:
    hyp = SemanticFaultHypothesis(
        "H1", HYP_EXECUTION, subject="B", related_behavior="B"
    )
    var = _var("BehaviorOutcome(B)", VAR_BEHAVIOR_OUTCOME, "B")
    esc, updated = _run_escalation(
        hyp,
        _ac_row("H1", [var]),
        _cf("H1"),
        InMemoryCounterfactualExecutor(
            outcomes_by_kind={INT_REMOVE_EXECUTION_FAULT: OUTCOME_FAILURE}
        ),
    )
    assert esc.results[0].resolved_counterfactual_status == RESOLVED_FAILURE
    cause = next(r for r in updated.results if r.hypothesis_id == "H1")
    assert not cause.is_actual_cause
    assert cause.causal_status == STATUS_NOT_CAUSE
    assert cause.counterfactual_result["replay_ac2"] == AC2_VIOLATED_REPLAY


def test_symbolic_unknown_replay_inconclusive() -> None:
    hyp = SemanticFaultHypothesis(
        "H1", HYP_EXECUTION, subject="B", related_behavior="B"
    )
    var = _var("BehaviorOutcome(B)", VAR_BEHAVIOR_OUTCOME, "B")
    esc, updated = _run_escalation(
        hyp,
        _ac_row("H1", [var]),
        _cf("H1"),
        InMemoryCounterfactualExecutor(incomplete=True),
    )
    assert esc.results[0].resolved_counterfactual_status == REPLAY_INCONCLUSIVE
    cause = next(r for r in updated.results if r.hypothesis_id == "H1")
    assert not cause.is_actual_cause
    assert not cause.ac2_passed


def test_symbolic_failure_does_not_escalate() -> None:
    hyp = SemanticFaultHypothesis(
        "H1", HYP_EXECUTION, subject="B", related_behavior="B"
    )
    var = _var("BehaviorOutcome(B)", VAR_BEHAVIOR_OUTCOME, "B")
    esc, _ = _run_escalation(
        hyp,
        _ac_row("H1", [var]),
        _cf("H1", validation=VAL_DOES_NOT, outcome="MISSION_FAILURE"),
        InMemoryCounterfactualExecutor(),
    )
    assert esc.results[0].resolved_counterfactual_status == SYMBOLIC_ALREADY_DECIDED
    assert not esc.results[0].replay_attempted


def test_ac1_false_not_escalated() -> None:
    hyp = SemanticFaultHypothesis(
        "H1", HYP_EXECUTION, subject="B", related_behavior="B"
    )
    var = _var("BehaviorOutcome(B)", VAR_BEHAVIOR_OUTCOME, "B", ac1=False)
    esc, _ = _run_escalation(
        hyp,
        _ac_row("H1", [var], ac1=False),
        _cf("H1"),
        InMemoryCounterfactualExecutor(),
    )
    assert esc.results == []


def test_unsupported_intervention() -> None:
    hyp = SemanticFaultHypothesis(
        "H1", HYP_EXECUTION, subject="B", related_behavior="B"
    )
    var = _var("BehaviorOutcome(B)", VAR_BEHAVIOR_OUTCOME, "B")
    esc, updated = _run_escalation(
        hyp,
        _ac_row("H1", [var]),
        _cf("H1"),
        InMemoryCounterfactualExecutor(unsupported_kinds={INT_REMOVE_EXECUTION_FAULT}),
    )
    assert esc.results[0].resolved_counterfactual_status == REPLAY_UNSUPPORTED
    cause = next(r for r in updated.results if r.hypothesis_id == "H1")
    assert not cause.is_actual_cause


def test_replay_does_not_bypass_ac3() -> None:
    hyp = SemanticFaultHypothesis(
        "Hfx",
        HYP_EFFECT,
        subject="B",
        related_behavior="B",
        evidence={"missing_effects": ["eA", "eB"]},
    )
    vars_ = [
        _var("EffectRealized(B,eA)", VAR_BEHAVIOR_EFFECT_REALIZATION, "B", effect_key="eA"),
        _var("EffectRealized(B,eB)", VAR_BEHAVIOR_EFFECT_REALIZATION, "B", effect_key="eB"),
    ]

    def resolve(request):
        keys = list(request.intervention.effect_keys or [])
        # Singleton {eA} succeeds; full set also succeeds.
        if keys == ["eA"] or set(keys) == {"eA", "eB"}:
            return OUTCOME_SUCCESS
        return OUTCOME_FAILURE

    esc, updated = _run_escalation(
        hyp,
        _ac_row("Hfx", vars_, hyp_type=HYP_EFFECT),
        _cf("Hfx"),
        InMemoryCounterfactualExecutor(outcome_resolver=resolve),
    )
    assert esc.results[0].resolved_counterfactual_status == RESOLVED_SUCCESS
    full = next(r for r in updated.results if r.hypothesis_id == "Hfx")
    assert not full.is_actual_cause
    assert not full.ac3_passed
    mins = [r for r in updated.results if r.hypothesis_id.endswith("#minimal")]
    assert mins
    assert mins[0].is_actual_cause
    assert mins[0].minimal_cause_set == ["EffectRealized(B,eA)"]


def test_structural_replacement_not_eligible() -> None:
    hyp = SemanticFaultHypothesis(
        "Hmiss",
        HYP_MISSING,
        subject="screw",
        related_behavior="screw",
        proposed_binding={"hand": "left_hand", "tool": "clampgripper", "part1": "lampbulb", "part2": "lampbase"},
    )
    var = _var("Present(screw)", "BEHAVIOR_PRESENCE", "screw")
    ticks = [
        TickRecord(
            0,
            [
                NodeEvent(
                    "action: place(left_hand, clampgripper, lampbulb, lampbase)",
                    "Action",
                    "SUCCESS",
                )
            ],
            [],
        )
    ]
    ac = _ac_row("Hmiss", [var], hyp_type=HYP_MISSING)
    cf = _cf("Hmiss")
    intervention = intervention_from_hypothesis(hyp, ac, cf)
    elig = evaluate_escalation_eligibility(
        hyp,
        ac,
        cf,
        intervention,
        executor=InMemoryCounterfactualExecutor(),
        tick_records=ticks,
    )
    assert not elig.eligible
    assert elig.reason == "STRUCTURAL_REPLACEMENT_REQUIRED"


def test_symbolic_success_already_decided() -> None:
    hyp = SemanticFaultHypothesis(
        "H1", HYP_EXECUTION, subject="B", related_behavior="B"
    )
    var = _var("BehaviorOutcome(B)", VAR_BEHAVIOR_OUTCOME, "B")
    esc, _ = _run_escalation(
        hyp,
        _ac_row("H1", [var]),
        _cf("H1", validation=VAL_PREVENTS, outcome="MISSION_SUCCESS"),
        InMemoryCounterfactualExecutor(),
    )
    assert esc.results[0].resolved_counterfactual_status == SYMBOLIC_ALREADY_DECIDED
    assert not esc.results[0].replay_attempted


def test_midrun_state_semantics_mismatch() -> None:
    from btrace.shared.semantic_fault import HYP_STATE
    from btrace.shared.semantic_causality import VAR_STATE_VALUE

    hyp = SemanticFaultHypothesis(
        "Hs",
        HYP_STATE,
        subject="q",
        related_requirement="q",
        evidence={"failure_tick": 5, "predicate": {"key": "q", "value": True}},
    )
    var = _var("State(q)", VAR_STATE_VALUE, "q")
    esc, _ = _run_escalation(
        hyp,
        _ac_row("Hs", [var], hyp_type=HYP_STATE),
        _cf("Hs"),
        InMemoryCounterfactualExecutor(),
    )
    assert esc.results[0].resolved_counterfactual_status == NOT_ELIGIBLE
    assert "REPLAY_INTERVENTION_SEMANTICS_MISMATCH" in esc.results[0].limitations
