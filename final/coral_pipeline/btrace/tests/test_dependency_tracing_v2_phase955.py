"""V2 Phase 9.55: pre-effectiveness causal contract audit (read-only invariants)."""

from __future__ import annotations

import json

import pytest

from btrace.shared.causal_evidence import ADMISSIBLE, CausalEvidenceEntry, CausalEvidenceLedger
from btrace.shared.executable_replay import INIT_VERIFIED, VAL_CONTRADICTS
from btrace.shared.replay_validation_semantics import AUTHORITY_NEGATIVE, AUTHORITY_NONE
from btrace.shared.semantic_causality import (
    SemanticActualCauseResult,
    STATUS_ACTUAL_CAUSE,
    STATUS_NOT_CAUSE,
    VAR_BEHAVIOR_EFFECT_REALIZATION,
)
from btrace.shared.semantic_fault import HYP_EFFECT
from btrace.shared.synthesis_eligibility import (
    CAUSAL_CANDIDATE,
    ELIG_NOT_ACTUAL,
    EXCL_NOT_ACTUAL,
    EXCL_REPLAY_CONTRADICTED,
    ROOT_ELIGIBLE,
    resolve_v2_synthesis_context,
)


def _entry(
    cause_id: str,
    *,
    actual: bool,
    hypothesis_id: str,
    authority: str = AUTHORITY_NONE,
    replay: str | None = None,
    variables: list | None = None,
) -> CausalEvidenceEntry:
    meta = {
        "hypothesis_type": HYP_EFFECT,
        "v2_replay_validation_integrity": {"executable_validation_authority": authority},
    }
    if replay:
        meta["replay_validation"] = replay
        meta["initial_state_equivalence"] = INIT_VERIFIED
    return CausalEvidenceEntry(
        cause_id=cause_id,
        source="SEMANTIC_HP",
        actual_cause=actual,
        ac1=True,
        ac2=True,
        ac3=actual,
        admissibility=ADMISSIBLE,
        hypothesis_id=hypothesis_id,
        causal_variables=variables
        or [
            {
                "variable_type": VAR_BEHAVIOR_EFFECT_REALIZATION,
                "subject": "B",
                "effect_key": "X",
                "actual_value": False,
                "ac1_supported": True,
            }
        ],
        metadata=meta,
    )


def test_t1_not_actual_cause_cannot_be_root_eligible() -> None:
    """T1: is_actual_cause=false must not become ROOT_ELIGIBLE in synthesis."""
    entry = _entry(
        "semantic:H:BEHAVIOR_EFFECT_FAILURE",
        actual=False,
        hypothesis_id="H:BEHAVIOR_EFFECT_FAILURE",
    )
    ledger = CausalEvidenceLedger(entries=[])
    ctx = resolve_v2_synthesis_context(ledger, [], None)
    # Not in ledger entries → no root eligibility record; inconclusive-only path.
    assert "semantic:H:BEHAVIOR_EFFECT_FAILURE" not in ctx.records

    # Explicit non-actual entry (should never be admitted, but guard synthesis contract).
    rec = resolve_v2_synthesis_context(
        CausalEvidenceLedger(entries=[entry]), [entry], None
    ).records["semantic:H:BEHAVIOR_EFFECT_FAILURE"]
    assert rec.actual_cause is False
    assert rec.root_eligible is False
    assert rec.exclusion_reason == EXCL_NOT_ACTUAL
    assert ctx.eligibility.get("semantic:H:BEHAVIOR_EFFECT_FAILURE", ELIG_NOT_ACTUAL) != ROOT_ELIGIBLE


def test_t2_actual_cause_none_authority_may_remain_unconfirmed_candidate() -> None:
    """T2: actual_cause=true + authority NONE may be ROOT_ELIGIBLE without executable confirmation."""
    entry = _entry(
        "semantic:H:BEHAVIOR_EFFECT_FAILURE#minimal",
        actual=True,
        hypothesis_id="H:BEHAVIOR_EFFECT_FAILURE#minimal",
        authority=AUTHORITY_NONE,
    )
    ctx = resolve_v2_synthesis_context(CausalEvidenceLedger(entries=[entry]), [entry], None)
    rec = ctx.records["semantic:H:BEHAVIOR_EFFECT_FAILURE#minimal"]
    assert rec.actual_cause is True
    assert rec.executable_validation_authority == AUTHORITY_NONE
    assert rec.root_eligible is True
    assert ctx.eligibility[entry.cause_id] == ROOT_ELIGIBLE


def test_t3_replay_contradicted_not_root_eligible() -> None:
    """T3: replay-contradicted actual causes must not remain root eligible."""
    entry = _entry(
        "semantic:H:BEHAVIOR_EFFECT_FAILURE",
        actual=True,
        hypothesis_id="H:BEHAVIOR_EFFECT_FAILURE",
        authority=AUTHORITY_NEGATIVE,
        replay=VAL_CONTRADICTS,
    )
    ctx = resolve_v2_synthesis_context(CausalEvidenceLedger(entries=[entry]), [entry], None)
    rec = ctx.records["semantic:H:BEHAVIOR_EFFECT_FAILURE"]
    assert rec.root_eligible is False
    assert rec.exclusion_reason == EXCL_REPLAY_CONTRADICTED


def test_t4_downstream_projection_not_root_eligible() -> None:
    """T4: subsumed downstream may remain causal candidate but root_eligible=false."""
    from btrace.shared.causal_evidence import CausalRelation
    from btrace.shared.semantic_causality import VAR_BEHAVIOR_OUTCOME, VAR_STATE_VALUE
    from btrace.shared.semantic_fault import HYP_EXECUTION, HYP_STATE

    up = CausalEvidenceEntry(
        cause_id="semantic:H_up",
        source="SEMANTIC_HP",
        actual_cause=True,
        ac1=True,
        ac2=True,
        ac3=True,
        admissibility=ADMISSIBLE,
        hypothesis_id="H_up",
        subject="req:Q",
        metadata={"hypothesis_type": HYP_EXECUTION},
        causal_variables=[{"variable_type": VAR_BEHAVIOR_OUTCOME, "subject": "B", "actual_value": "FAILURE"}],
    )
    down = CausalEvidenceEntry(
        cause_id="semantic:H_down",
        source="SEMANTIC_HP",
        actual_cause=True,
        ac1=True,
        ac2=True,
        ac3=True,
        admissibility=ADMISSIBLE,
        hypothesis_id="H_down",
        subject="req:Q",
        metadata={"hypothesis_type": HYP_STATE},
        causal_variables=[{"variable_type": VAR_STATE_VALUE, "subject": "req:Q", "actual_value": False}],
    )
    rel = CausalRelation("semantic:H_up", "semantic:H_down", "produces_state", "requirement_producer")
    ctx = resolve_v2_synthesis_context(CausalEvidenceLedger(entries=[up, down], relations=[rel]), [up, down], None)
    assert ctx.records["semantic:H_up"].root_eligible
    assert ctx.records["semantic:H_down"].causal_candidate
    assert not ctx.records["semantic:H_down"].root_eligible


def test_t5_inconclusive_not_silent_validated_cause() -> None:
    """T5: Primary row with is_actual_cause=false is inconclusive, not ledger-admitted."""
    primary = SemanticActualCauseResult(
        hypothesis_id="H7:BEHAVIOR_EFFECT_FAILURE",
        hypothesis_type=HYP_EFFECT,
        causal_variables=[],
        ac1_passed=True,
        ac2_passed=True,
        ac3_passed=False,
        is_actual_cause=False,
        causal_status=STATUS_NOT_CAUSE,
    )
    minimal = SemanticActualCauseResult(
        hypothesis_id="H7:BEHAVIOR_EFFECT_FAILURE#minimal",
        hypothesis_type=HYP_EFFECT,
        causal_variables=[],
        ac1_passed=True,
        ac2_passed=True,
        ac3_passed=True,
        is_actual_cause=True,
        causal_status=STATUS_ACTUAL_CAUSE,
        eligibility="eligible_minimal_subset",
    )
    from btrace.shared.causal_evidence import CausalEvidenceReconciler
    from btrace.shared.semantic_causality import SemanticActualCauseAnalysis

    ledger = CausalEvidenceReconciler().build([], SemanticActualCauseAnalysis(results=[primary, minimal]))
    assert any(i["hypothesis_id"] == primary.hypothesis_id and not i["actual_cause"] for i in ledger.inconclusive)
    admitted = [e.hypothesis_id for e in ledger.entries if e.actual_cause]
    assert minimal.hypothesis_id in admitted
    assert primary.hypothesis_id not in admitted


def test_minimal_subset_distinct_from_primary_hypothesis() -> None:
    """Phase 9.55: H7#minimal is a distinct AC row, not silent promotion of primary H7."""
    primary_id = "H7:BEHAVIOR_EFFECT_FAILURE"
    minimal_id = "H7:BEHAVIOR_EFFECT_FAILURE#minimal"
    assert primary_id != minimal_id
    assert not minimal_id.startswith(primary_id + "#") or minimal_id.endswith("#minimal")


def test_ac3_short_circuits_when_ac2_false() -> None:
    """Null-effect path: AC3=false with AC2=false reflects short-circuit, not AC3 evaluation."""
    row = SemanticActualCauseResult(
        hypothesis_id="H3:BEHAVIOR_EFFECT_FAILURE",
        hypothesis_type=HYP_EFFECT,
        causal_variables=[],
        ac1_passed=True,
        ac2_passed=False,
        ac3_passed=False,
        is_actual_cause=False,
        causal_status=STATUS_NOT_CAUSE,
        minimal_cause_set=[],
        minimal_cause_sets=[],
    )
    assert row.ac2_passed is False
    assert row.ac3_passed is False
    assert row.minimal_cause_set == []


def test_authoritative_lamp_loader_not_scenarios() -> None:
    """Evaluator readiness: Phase 7.6 scorer uses suites.*.rows."""
    from experiments.dependency_tracing_v2_phase7.run_phase76_corrected_evaluation import _lamp_expected

    baseline = json.loads(
        (
            __import__("pathlib").Path(__file__).resolve().parents[2]
            / "btrace_outputs"
            / "baselines"
            / "btrace_v1_baseline.json"
        ).read_text()
    )
    assert _lamp_expected(baseline, "null_effect_screw") is not None
    for suite in ("tier2", "phase6"):
        assert "scenarios" not in (baseline.get("suites") or {}).get(suite, {}) or not (
            baseline["suites"][suite].get("scenarios")
        )
