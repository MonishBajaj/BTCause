"""V2 Phase 9.4: AC-to-ledger causal state consistency."""

from __future__ import annotations

import copy
from typing import List

import pytest

from btrace.shared.causal_evidence import CausalEvidenceEntry, CausalEvidenceLedger, CausalEvidenceReconciler
from btrace.shared.causal_hypothesis_identity import causal_identity, identities
from btrace.shared.causal_state_consistency import (
    TRANSITION_AC_GATE_AC1,
    TRANSITION_LEDGER_ADMITTED,
    TRANSITION_REPLAY_CONTRADICTION,
    apply_v2_causal_state_provenance,
    audit_ac_ledger_transitions,
    build_identity_index,
    infer_ledger_transition_reason,
)
from btrace.shared.semantic_causality import (
    SemanticActualCauseAnalysis,
    SemanticActualCauseResult,
    SemanticCausalVariable,
    STATUS_ACTUAL_CAUSE,
    STATUS_NOT_CAUSE,
)
from btrace.shared.semantic_fault import (
    HYP_EFFECT,
    HYP_EXECUTION,
    HYP_STATE,
    SemanticFaultHypothesis,
    SemanticHypothesisAnalysis,
)
from btrace.shared.synthesis_eligibility import CONFIDENCE_GROUNDED, build_hypothesis_relations


def _ac_row(
    hid: str,
    htype: str,
    *,
    ac1: bool,
    ac2: bool,
    ac3: bool,
    actual: bool,
    variables: List[SemanticCausalVariable] | None = None,
) -> SemanticActualCauseResult:
    return SemanticActualCauseResult(
        hypothesis_id=hid,
        hypothesis_type=htype,
        causal_variables=list(variables or []),
        ac1_passed=ac1,
        ac2_passed=ac2,
        ac3_passed=ac3,
        is_actual_cause=actual,
        causal_status=STATUS_ACTUAL_CAUSE if actual else STATUS_NOT_CAUSE,
    )


def _hyp(hid: str, htype: str, *, subject: str, evidence: dict | None = None) -> SemanticFaultHypothesis:
    return SemanticFaultHypothesis(
        hypothesis_id=hid,
        hypothesis_type=htype,
        subject=subject,
        related_requirement=subject,
        related_behavior=subject,
        evidence=dict(evidence or {}),
    )


@pytest.fixture(autouse=True)
def _reset_v2_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BTRACE_DEPENDENCY_TRACING_V2", raising=False)


def test_bt08_type_effect_ac2_without_silent_demotion() -> None:
    """ac2 true but ac1 false: semantic and ledger agree; provenance explains gate."""
    row = _ac_row("H7:BEHAVIOR_EFFECT_FAILURE", HYP_EFFECT, ac1=False, ac2=True, ac3=False, actual=False)
    hyp = _hyp(
        "H7:BEHAVIOR_EFFECT_FAILURE",
        HYP_EFFECT,
        subject="action:B",
        evidence={"missing_effects": [], "effect_commit_ambiguous": True},
    )
    analysis = SemanticActualCauseAnalysis(results=[row])
    reconciler = CausalEvidenceReconciler(hypotheses=SemanticHypothesisAnalysis(hypotheses=[hyp]))
    ledger = reconciler.build([], analysis)
    assert len(ledger.entries) == 0
    assert len(ledger.inconclusive) == 1
    assert ledger.inconclusive[0]["actual_cause"] is False
    assert infer_ledger_transition_reason(row) == TRANSITION_AC_GATE_AC1
    apply_v2_causal_state_provenance(ledger, analysis, SemanticHypothesisAnalysis(hypotheses=[hyp]))
    v2 = ledger.inconclusive[0]["v2_causal_state"]
    assert v2["semantic_ac_actual_cause"] is False
    assert v2["ledger_actual_cause"] is False
    assert v2["transition_reason"] == TRANSITION_AC_GATE_AC1


def test_actual_cause_true_preserved_in_ledger() -> None:
    var = SemanticCausalVariable(
        variable_id="State(q)",
        variable_type="STATE_VALUE",
        subject="q",
        actual_value=False,
        counterfactual_value=True,
        ac1_supported=True,
    )
    row = _ac_row(
        "H1:STATE_REQUIREMENT_FAILURE",
        HYP_STATE,
        ac1=True,
        ac2=True,
        ac3=True,
        actual=True,
        variables=[var],
    )
    hyp = _hyp("H1:STATE_REQUIREMENT_FAILURE", HYP_STATE, subject="q")
    analysis = SemanticActualCauseAnalysis(results=[row])
    reconciler = CausalEvidenceReconciler(hypotheses=SemanticHypothesisAnalysis(hypotheses=[hyp]))
    ledger = reconciler.build([], analysis)
    assert len(ledger.entries) == 1
    assert ledger.entries[0].actual_cause is True
    records = audit_ac_ledger_transitions(analysis, ledger, SemanticHypothesisAnalysis(hypotheses=[hyp]))
    assert records[0].prior_actual_cause is True
    assert records[0].new_actual_cause is True
    assert records[0].transition_reason == TRANSITION_LEDGER_ADMITTED
    apply_v2_causal_state_provenance(ledger, analysis, SemanticHypothesisAnalysis(hypotheses=[hyp]))
    assert ledger.entries[0].metadata["v2_causal_state"]["semantic_ac_actual_cause"] is True


def test_hypothesis_supplementation_identity_attachment() -> None:
    legacy = _hyp("H2:BEHAVIOR_EFFECT_FAILURE", HYP_EFFECT, subject="action:B")
    supplemented = [
        legacy,
        _hyp("H3:UNMODELED_CAUSE", "UNMODELED_CAUSE", subject="action:B"),
        _hyp("H4:BEHAVIOR_EFFECT_FAILURE", HYP_EFFECT, subject="action:B", evidence={"missing_effects": ["x"]}),
    ]
    key = repr(causal_identity(legacy))
    idx = build_identity_index(supplemented)
    assert key in idx
    assert idx[key].hypothesis_id.startswith("H2")


def test_reordering_invariance() -> None:
    h1 = _hyp("H1:BEHAVIOR_EXECUTION_FAILURE", HYP_EXECUTION, subject="action:B")
    h2 = _hyp("H2:BEHAVIOR_EFFECT_FAILURE", HYP_EFFECT, subject="action:B", evidence={"missing_effects": ["x"]})
    assert identities([h1, h2]) == identities([h2, h1])


def test_serialization_preserves_identity() -> None:
    hyp = _hyp("H2:BEHAVIOR_EFFECT_FAILURE", HYP_EFFECT, subject="action:B")
    restored = SemanticFaultHypothesis(
        hypothesis_id=hyp.hypothesis_id,
        hypothesis_type=hyp.hypothesis_type,
        subject=hyp.subject,
        related_requirement=hyp.related_requirement,
        related_behavior=hyp.related_behavior,
        evidence=dict(hyp.evidence or {}),
    )
    assert causal_identity(restored) == causal_identity(hyp)


def test_inconclusive_replay_preserves_semantic_ac() -> None:
    var = SemanticCausalVariable(
        variable_id="State(q)",
        variable_type="STATE_VALUE",
        subject="q",
        actual_value=False,
        counterfactual_value=True,
        ac1_supported=True,
    )
    row = _ac_row("H1:STATE", HYP_STATE, ac1=True, ac2=True, ac3=True, actual=True, variables=[var])
    hyp = _hyp("H1:STATE", HYP_STATE, subject="q")
    analysis = SemanticActualCauseAnalysis(results=[row])
    reconciler = CausalEvidenceReconciler(hypotheses=SemanticHypothesisAnalysis(hypotheses=[hyp]))
    ledger = reconciler.build([], analysis)
    entry = ledger.entries[0]
    meta = dict(entry.metadata or {})
    meta["v2_replay_validation_integrity"] = {
        "executable_validation_authority": "NONE",
        "validation_semantics": "EXECUTION_ERROR",
    }
    entry.metadata = meta
    apply_v2_causal_state_provenance(ledger, analysis, SemanticHypothesisAnalysis(hypotheses=[hyp]))
    assert entry.actual_cause is True
    assert entry.metadata["v2_causal_state"]["semantic_ac_actual_cause"] is True


def test_replay_contradiction_transition_reason() -> None:
    var = SemanticCausalVariable(
        variable_id="State(q)",
        variable_type="STATE_VALUE",
        subject="q",
        actual_value=False,
        counterfactual_value=True,
        ac1_supported=True,
    )
    row = _ac_row("H1:STATE", HYP_STATE, ac1=True, ac2=False, ac3=False, actual=False, variables=[var])
    row.counterfactual_result = {
        "phase16_escalation": {"resolved_counterfactual_status": "RESOLVED_FAILURE"},
    }
    assert infer_ledger_transition_reason(row) == TRANSITION_REPLAY_CONTRADICTION


def test_insufficient_relation_not_grounded() -> None:
    up = CausalEvidenceEntry(
        cause_id="semantic:H3",
        source="SEMANTIC_HP",
        actual_cause=True,
        admissibility="ADMISSIBLE",
        hypothesis_id="H3:UNEXPECTED_STRUCTURE_CANDIDATE",
        metadata={"hypothesis_type": "UNEXPECTED_STRUCTURE_CANDIDATE"},
    )
    down = CausalEvidenceEntry(
        cause_id="semantic:H1",
        source="SEMANTIC_HP",
        actual_cause=True,
        admissibility="ADMISSIBLE",
        hypothesis_id="H1:STATE_REQUIREMENT_FAILURE",
        metadata={"hypothesis_type": "STATE_REQUIREMENT_FAILURE"},
        subject="req:Q",
    )
    hyps = SemanticHypothesisAnalysis(
        hypotheses=[
            _hyp("H3:UNEXPECTED_STRUCTURE_CANDIDATE", "UNEXPECTED_STRUCTURE_CANDIDATE", subject="req:Q"),
            _hyp("H1:STATE_REQUIREMENT_FAILURE", HYP_STATE, subject="req:Q"),
        ]
    )
    rels = build_hypothesis_relations(CausalEvidenceLedger(entries=[up, down]), [up, down], hyps)
    upstream = [r for r in rels if r.relation == "UPSTREAM_OF" and r.source_id == "semantic:H3"]
    assert not upstream or all(r.confidence_class != CONFIDENCE_GROUNDED for r in upstream)


def test_off_byte_parity_unchanged() -> None:
    var = SemanticCausalVariable(
        variable_id="State(q)",
        variable_type="STATE_VALUE",
        subject="q",
        actual_value=False,
        counterfactual_value=True,
        ac1_supported=True,
    )
    row = _ac_row("H1:STATE", HYP_STATE, ac1=True, ac2=True, ac3=True, actual=True, variables=[var])
    hyp = _hyp("H1:STATE", HYP_STATE, subject="q")
    analysis = SemanticActualCauseAnalysis(results=[row])
    reconciler = CausalEvidenceReconciler(hypotheses=SemanticHypothesisAnalysis(hypotheses=[hyp]))
    ledger_a = reconciler.build([], copy.deepcopy(analysis))
    ledger_b = reconciler.build([], copy.deepcopy(analysis))
    assert ledger_a.to_dict() == ledger_b.to_dict()
    assert "v2_causal_state" not in (ledger_a.entries[0].metadata or {})
