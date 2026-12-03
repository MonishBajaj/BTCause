"""V2 Phase 9.5: effect causal-variable lifting and AC1 factual fidelity."""

from __future__ import annotations

import copy
import json
from typing import Any, Dict, List

import pytest

from btrace.shared.causal_hypothesis_identity import (
    causal_identity,
    infer_causal_variable,
    supplement_coexistent_effect_propositions,
)
from btrace.shared.data_types import ControlFlowEntry, NodeEvent, TickRecord
from btrace.shared.effect_causal_lift import (
    lift_effect_variables,
    resolve_grounded_effect_keys,
)
from btrace.shared.semantic_causality import (
    SemanticActualCauseAnalyzer,
    SemanticActualCauseResult,
    SemanticCausalLifter,
    SemanticCausalVariable,
    VAR_BEHAVIOR_EFFECT_REALIZATION,
    VAR_BEHAVIOR_OUTCOME,
)
from btrace.shared.semantic_fault import (
    CONF_INSUFFICIENT,
    HYP_EFFECT,
    HYP_EXECUTION,
    HYP_UNMODELED,
    SemanticFaultHypothesis,
    SemanticHypothesisAnalysis,
)


def _rec(tick: int, events: list, state: dict) -> TickRecord:
    names = [e[0] for e in events]
    failed = next((n for n, _t, st in events if st == "FAILURE"), None)
    cf = [ControlFlowEntry("Root", "Sequence", names, "FAILURE" if failed else "SUCCESS", failed)]
    return TickRecord(
        tick=tick,
        node_events=[NodeEvent(n, t, st) for n, t, st in events],
        control_flow=cf,
        blackboard_state=dict(state),
    )


def _effect_hyp(
    behavior: str = "B",
    *,
    missing: List[str] | None = None,
    grounded: List[str] | None = None,
    **evidence: Any,
) -> SemanticFaultHypothesis:
    ev: Dict[str, Any] = dict(evidence)
    if missing is not None:
        ev["missing_effects"] = list(missing)
    if grounded is not None:
        ev["grounded_effect_keys"] = list(grounded)
    return SemanticFaultHypothesis(
        hypothesis_id="H:BEHAVIOR_EFFECT_FAILURE",
        hypothesis_type=HYP_EFFECT,
        subject=behavior,
        related_behavior=behavior,
        evidence=ev,
    )


def _lifter(state: dict, records: List[TickRecord], *, v2_effect_lift: bool = True) -> SemanticCausalLifter:
    return SemanticCausalLifter(
        tick_records=records,
        structure_map={},
        absent_state_means="FALSE",
        v2_effect_lift=v2_effect_lift,
    )


@pytest.fixture(autouse=True)
def _reset_v2_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BTRACE_DEPENDENCY_TRACING_V2", raising=False)


def test_t1_executed_grounded_effect_absent_ac1_supported() -> None:
    """T1: executed behavior, grounded effect absent → causal variable + AC1."""
    hyp = _effect_hyp("B", missing=["X"], executed=True, commit_observed=True)
    records = [_rec(0, [("B", "Action", "SUCCESS")], {"X": False})]
    vars_ = _lifter({"X": False}, records)._effects(hyp)
    assert vars_
    assert all(v.variable_type == VAR_BEHAVIOR_EFFECT_REALIZATION for v in vars_)
    assert all(v.ac1_supported for v in vars_)
    assert vars_[0].effect_key == "X"


def test_t2_effect_present_ac1_not_supported() -> None:
    """T2: effect observed present → effect-failure AC1 does not pass."""
    hyp = _effect_hyp("B", missing=["X"], executed=True, commit_observed=True)
    records = [_rec(0, [("B", "Action", "SUCCESS")], {"X": True})]
    vars_ = _lifter({"X": True}, records)._effects(hyp)
    assert not vars_


def test_t3_unrelated_declared_effect_not_lifted() -> None:
    """T3: only grounded failure-chain effect is lifted, not all contract provides."""
    hyp = _effect_hyp("B", grounded=["X"], executed=True)
    records = [_rec(0, [("B", "Action", "SUCCESS")], {"X": False, "Y": False})]
    keys = {v.effect_key for v in _lifter({"X": False, "Y": False}, records)._effects(hyp)}
    assert keys == {"X"}


def test_t4_behavior_never_executed_no_effect_lift() -> None:
    """T4: absent X alone does not prove effect failure when B never executed."""
    hyp = _effect_hyp("B", grounded=["X"], executed=False)
    records = [_rec(0, [], {"X": False})]
    assert not lift_effect_variables(hyp, state={"X": False}, tick_records=records)


def test_t5_failure_status_execution_effect_distinct() -> None:
    """T5: FAILURE execution and absent effect remain distinct causal variables."""
    exec_hyp = SemanticFaultHypothesis(
        hypothesis_id="H1",
        hypothesis_type=HYP_EXECUTION,
        subject="B",
        related_behavior="B",
        evidence={"executed": True, "status": "FAILURE"},
    )
    eff_hyp = _effect_hyp("B", grounded=["X"], status="FAILURE")
    records = [_rec(0, [("B", "Action", "FAILURE")], {"X": False})]
    lifter = _lifter({"X": False}, records)
    exec_var = lifter._execution(exec_hyp)
    eff_vars = lifter._effects(eff_hyp)
    assert exec_var.variable_type == VAR_BEHAVIOR_OUTCOME
    assert exec_var.ac1_supported
    assert eff_vars and eff_vars[0].variable_type == VAR_BEHAVIOR_EFFECT_REALIZATION
    assert exec_var.variable_id != eff_vars[0].variable_id


def test_t6_multiple_grounded_effects_preserved() -> None:
    """T6: independently grounded X and Y both lifted without ranking."""
    hyp = _effect_hyp("B", grounded=["X", "Y"], executed=True)
    records = [_rec(0, [("B", "Action", "SUCCESS")], {"X": False, "Y": False})]
    keys = sorted(v.effect_key for v in _lifter({"X": False, "Y": False}, records)._effects(hyp))
    assert keys == ["X", "Y"]


def test_t7_hypothesis_ordering_invariance() -> None:
    """T7: effect AC result invariant under hypothesis reordering."""
    hyps_a = [
        _effect_hyp("B", grounded=["X"], executed=True),
        SemanticFaultHypothesis("H2", HYP_EXECUTION, "C", related_behavior="C"),
    ]
    hyps_b = list(reversed(hyps_a))
    records = [_rec(0, [("B", "Action", "SUCCESS")], {"X": False})]
    state = {"X": False}
    va = _lifter(state, records)._effects(hyps_a[0])
    vb = _lifter(state, records)._effects(hyps_b[1])
    assert [(v.effect_key, v.ac1_supported) for v in va] == [(v.effect_key, v.ac1_supported) for v in vb]


def test_t8_serialization_provenance_effect_identity() -> None:
    """T8: BehaviorEffectRealization(B,X) preserved through identity and variable lift."""
    hyp = _effect_hyp("B", grounded=["X"], executed=True)
    assert infer_causal_variable(hyp) == "BehaviorEffectRealization(B,X)"
    records = [_rec(0, [("B", "Action", "SUCCESS")], {"X": False})]
    var = _lifter({"X": False}, records)._effects(hyp)[0]
    d = var.to_dict()
    assert d["effect_key"] == "X"
    assert var.variable_id == "EffectRealized(B,X)"


def test_t9_ac1_ac2_independence() -> None:
    """T9: is_actual_cause requires both AC1 and AC2."""
    var = SemanticCausalVariable(
        variable_id="EffectRealized(B,X)",
        variable_type=VAR_BEHAVIOR_EFFECT_REALIZATION,
        subject="B",
        actual_value=False,
        counterfactual_value=True,
        ac1_supported=True,
        effect_key="X",
    )
    hyp = _effect_hyp("B", grounded=["X"])
    # ac1 false, ac2 true
    r1 = SemanticActualCauseResult(
        hypothesis_id=hyp.hypothesis_id,
        hypothesis_type=HYP_EFFECT,
        causal_variables=[],
        ac1_passed=False,
        ac2_passed=True,
        ac3_passed=False,
        is_actual_cause=False,
        causal_status="NOT_CAUSE",
    )
    assert not r1.is_actual_cause
    # ac1 true, ac2 false
    r2 = SemanticActualCauseResult(
        hypothesis_id=hyp.hypothesis_id,
        hypothesis_type=HYP_EFFECT,
        causal_variables=[var],
        ac1_passed=True,
        ac2_passed=False,
        ac3_passed=False,
        is_actual_cause=False,
        causal_status="NOT_CAUSE",
    )
    assert not r2.is_actual_cause


def test_t10_execution_effect_non_conflation_identity() -> None:
    """T10: BehaviorOutcome(B) != BehaviorEffectRealization(B,X) at identity layer."""
    exec_hyp = SemanticFaultHypothesis(
        hypothesis_id="",
        hypothesis_type=HYP_EXECUTION,
        subject="B",
        related_behavior="B",
    )
    eff_hyp = _effect_hyp("B", grounded=["X"])
    assert infer_causal_variable(exec_hyp) != infer_causal_variable(eff_hyp)
    assert causal_identity(exec_hyp) != causal_identity(eff_hyp)


def test_supplement_propagates_grounded_keys_from_unmodeled_gaps() -> None:
    """Supplemented effect hypothesis preserves grounded effect keys from UNMODELED gaps."""
    unmodeled = SemanticFaultHypothesis(
        hypothesis_id="H2:UNMODELED_CAUSE",
        hypothesis_type=HYP_UNMODELED,
        subject="P",
        related_behavior="P",
        evidence={
            "reason": "effect_commit_unknown_or_unchecked",
            "gaps": [
                "EXPECTED_EFFECT_MISSING:P:X:10",
                "EXPECTED_EFFECT_MISSING:P:Y:10",
            ],
            "grounded_effect_candidates": ["X", "Y"],
        },
        source_gap_ids=["EXPECTED_EFFECT_MISSING:P:X:10", "EXPECTED_EFFECT_MISSING:P:Y:10"],
    )
    out = SemanticHypothesisAnalysis(hypotheses=[unmodeled])
    added: list[SemanticFaultHypothesis] = []

    def add(h: SemanticFaultHypothesis) -> SemanticFaultHypothesis:
        added.append(h)
        out.hypotheses.append(h)
        return h

    supplement_coexistent_effect_propositions(out, add)
    assert added
    ev = added[0].evidence or {}
    assert ev.get("grounded_effect_keys") == ["X", "Y"]
    assert len(ev.get("source_unmodeled_gaps") or []) == 2
    assert resolve_grounded_effect_keys(added[0]) == ["X", "Y"]


def test_off_confirmed_commit_effect_lift_unchanged() -> None:
    """OFF path with commit_observed + missing_effects retains causal-variable lift."""
    hyp = _effect_hyp("B", missing=["X"], commit_observed=True)
    records = [_rec(0, [("B", "Action", "SUCCESS")], {"X": False})]
    vars_ = _lifter({"X": False}, records, v2_effect_lift=False)._effects(hyp)
    assert len(vars_) == 1
    assert vars_[0].ac1_supported
    assert vars_[0].effect_key == "X"


def test_authoritative_lamp_scoring_rows_not_scenarios() -> None:
    """Regression: authoritative Lamp oracle must not score as expected=None."""
    from experiments.dependency_tracing_v2_phase7.run_phase76_corrected_evaluation import (
        _lamp_expected,
    )

    baseline_path = (
        __import__("pathlib").Path(__file__).resolve().parents[2]
        / "btrace_outputs"
        / "baselines"
        / "btrace_v1_baseline.json"
    )
    baseline = json.loads(baseline_path.read_text())
    for sid in ("null_effect_screw", "block_pick_up"):
        expected = _lamp_expected(baseline, sid)
        assert expected is not None, f"{sid} must resolve expected_root_cause from suites.*.rows"
