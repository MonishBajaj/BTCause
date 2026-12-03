"""Phase 2: causal intervention disambiguation tests."""

from __future__ import annotations

import json
from pathlib import Path

from btrace.shared.causal_evidence import ADMISSIBLE, POS_PROXIMATE, SOURCE_SEMANTIC, CausalEvidenceEntry
from btrace.shared.causal_intervention_disambiguation import (
    COMPENSATORY_INTERVENTION,
    DISAMBIGUATION_NOT_APPLICABLE,
    ROOT_CAUSAL_INTERVENTION,
    UNRELATED_INTERVENTION,
    assess_entries,
    classify_intervention,
    is_disambiguation_applicable,
    select_root_candidates_after_disambiguation,
)
from btrace.shared.executable_replay import INIT_VERIFIED, VAL_CONFIRMS, VAL_CONTRADICTS
from btrace.shared.final_causal_diagnosis import FinalCausalDiagnosisSynthesizer
from btrace.shared.causal_evidence import CausalEvidenceLedger
from btrace.shared.semantic_causality import VAR_BEHAVIOR_PARAMETER, VAR_STATE_VALUE
from btrace.shared.semantic_fault import (
    HYP_PARAM,
    HYP_STATE,
    HYP_UNEXPECTED_STRUCTURE,
    SemanticFaultHypothesis,
    SemanticHypothesisAnalysis,
)

_CORAL = Path(__file__).resolve().parents[2]
_LEGACY = (
    _CORAL
    / "btrace_outputs"
    / "baselines"
    / "best_legacy_restoration"
    / "runs"
    / "legacy_off"
    / "LAMP"
    / "wrong_gripper_param"
)


def _hyp_from_row(row: dict) -> SemanticFaultHypothesis:
    keys = {
        "hypothesis_id",
        "hypothesis_type",
        "subject",
        "related_requirement",
        "related_behavior",
        "proposed_binding",
        "evidence",
        "confidence_class",
        "source_gap_ids",
        "source_requirement_graph_nodes",
        "alternatives",
        "evidence_class",
        "provenance",
        "objective",
    }
    payload = {k: row[k] for k in keys if k in row}
    return SemanticFaultHypothesis(**payload)


def _load_hypotheses() -> SemanticHypothesisAnalysis:
    data = json.loads((_LEGACY / "step11_semantic_hypotheses.json").read_text(encoding="utf-8"))
    hyps = [_hyp_from_row(row) for row in data.get("hypotheses") or []]
    return SemanticHypothesisAnalysis(hypotheses=hyps, analysis_available=True)


def _ledger_entry_from_step13(hid: str, replay: str) -> CausalEvidenceEntry:
    data = json.loads((_LEGACY / "step13_semantic_actual_causes.json").read_text(encoding="utf-8"))
    row = next(r for r in data.get("results") or [] if r.get("hypothesis_id") == hid)
    variables = [v if isinstance(v, dict) else v.to_dict() for v in row.get("causal_variables") or []]
    return CausalEvidenceEntry(
        cause_id=f"semantic:{hid}",
        source=SOURCE_SEMANTIC,
        actual_cause=True,
        ac1=True,
        ac2=True,
        ac3=True,
        admissibility=ADMISSIBLE,
        causal_position=POS_PROXIMATE,
        evidence_method="EXECUTABLE_REPLAY",
        hypothesis_id=hid,
        subject=row.get("subject"),
        causal_variables=variables,
        replay_validation=replay,
        initial_state_equivalence=INIT_VERIFIED,
    )


def test_h8_classified_root_causal() -> None:
    hyps = _load_hypotheses()
    hyp_map = {h.hypothesis_id: h for h in hyps.hypotheses}
    h8 = hyp_map["H8:PARAMETER_GROUNDING_MISMATCH"]
    entry = _ledger_entry_from_step13("H8:PARAMETER_GROUNDING_MISMATCH", VAL_CONFIRMS)
    assess = classify_intervention(entry, h8, hyp_map, replay_confirms=True)
    assert assess.intervention_class == ROOT_CAUSAL_INTERVENTION
    assert assess.root_authority == "ROOT"
    assert assess.self_abnormality_removed is True
    assert assess.stronger_peer_persists is False


def test_h7_classified_compensatory() -> None:
    hyps = _load_hypotheses()
    hyp_map = {h.hypothesis_id: h for h in hyps.hypotheses}
    h7 = hyp_map["H7:PARAMETER_GROUNDING_MISMATCH"]
    entry = _ledger_entry_from_step13("H7:PARAMETER_GROUNDING_MISMATCH", VAL_CONFIRMS)
    assess = classify_intervention(entry, h7, hyp_map, replay_confirms=True)
    assert assess.intervention_class == COMPENSATORY_INTERVENTION
    assert assess.root_authority == "REPAIR_ONLY"
    assert assess.stronger_peer_persists is True
    assert assess.peer_abnormality_persists is True


def test_synthesis_prefers_h8_over_h7() -> None:
    hyps = _load_hypotheses()
    h7 = _ledger_entry_from_step13("H7:PARAMETER_GROUNDING_MISMATCH", VAL_CONFIRMS)
    h8 = _ledger_entry_from_step13("H8:PARAMETER_GROUNDING_MISMATCH", VAL_CONFIRMS)
    ledger = CausalEvidenceLedger(entries=[h7, h8])
    diag = FinalCausalDiagnosisSynthesizer().synthesize(ledger, hypotheses=hyps)
    assert diag.primary_root_cause_v2 == "semantic:H8:PARAMETER_GROUNDING_MISMATCH"
    alt_ids = {c["cause_id"] for c in diag.alternative_actual_causes}
    assert "semantic:H7:PARAMETER_GROUNDING_MISMATCH" in alt_ids


def test_control_direct_intervention_fails_not_root() -> None:
    hyps = _load_hypotheses()
    hyp_map = {h.hypothesis_id: h for h in hyps.hypotheses}
    h8 = hyp_map["H8:PARAMETER_GROUNDING_MISMATCH"]
    entry = _ledger_entry_from_step13("H8:PARAMETER_GROUNDING_MISMATCH", VAL_CONTRADICTS)
    assess = classify_intervention(entry, h8, hyp_map, replay_confirms=False)
    assert assess.intervention_class == DISAMBIGUATION_NOT_APPLICABLE
    assert assess.root_authority == "NONE"
    assert not is_disambiguation_applicable(assess)


def test_multiple_independent_roots_preserved() -> None:
    """Control B: two independent replay-confirmed causes remain MULTIPLE."""
    e1 = CausalEvidenceEntry(
        cause_id="semantic:H1:ORDERING_CANDIDATE",
        source=SOURCE_SEMANTIC,
        actual_cause=True,
        ac1=True,
        ac2=True,
        ac3=True,
        admissibility=ADMISSIBLE,
        hypothesis_id="H1:ORDERING_CANDIDATE",
        replay_validation=VAL_CONFIRMS,
        initial_state_equivalence=INIT_VERIFIED,
        causal_variables=[
            {
                "variable_type": "BEHAVIOR_ORDER",
                "subject": "sequence: screw(...)",
                "actual_value": "wrong",
                "counterfactual_value": "reordered",
            }
        ],
    )
    e2 = CausalEvidenceEntry(
        cause_id="semantic:H2:STATE_REQUIREMENT_FAILURE",
        source=SOURCE_SEMANTIC,
        actual_cause=True,
        ac1=True,
        ac2=True,
        ac3=True,
        admissibility=ADMISSIBLE,
        hypothesis_id="H2:STATE_REQUIREMENT_FAILURE",
        replay_validation=VAL_CONFIRMS,
        initial_state_equivalence=INIT_VERIFIED,
        causal_variables=[
            {
                "variable_type": "STATE_VALUE",
                "subject": "is_empty(defaultgripper)",
                "actual_value": False,
                "counterfactual_value": True,
            }
        ],
    )
    hyps = SemanticHypothesisAnalysis(
        hypotheses=[
            SemanticFaultHypothesis(
                hypothesis_id="H1:ORDERING_CANDIDATE",
                hypothesis_type="ORDERING_CANDIDATE",
                subject="sequence: screw(...)",
                evidence={"ordering_violation": True, "behavior_instance": "put_down"},
            ),
            SemanticFaultHypothesis(
                hypothesis_id="H2:STATE_REQUIREMENT_FAILURE",
                hypothesis_type="STATE_REQUIREMENT_FAILURE",
                subject="is_empty(defaultgripper)",
                source_gap_ids=["gap:state"],
            ),
        ],
        analysis_available=True,
    )
    diag = FinalCausalDiagnosisSynthesizer().synthesize(
        CausalEvidenceLedger(entries=[e1, e2]),
        hypotheses=hyps,
    )
    assert diag.primary_root_cause_v2 == "MULTIPLE"


def test_select_root_candidates_demotes_compensatory_only() -> None:
    hyps = _load_hypotheses()
    h7 = _ledger_entry_from_step13("H7:PARAMETER_GROUNDING_MISMATCH", VAL_CONFIRMS)
    h8 = _ledger_entry_from_step13("H8:PARAMETER_GROUNDING_MISMATCH", VAL_CONFIRMS)
    assessments = assess_entries([h7, h8], hyps)
    retained, demoted, _ = select_root_candidates_after_disambiguation(
        [h7.cause_id, h8.cause_id],
        assessments,
    )
    assert h8.cause_id in retained
    assert h7.cause_id in demoted


def test_gating_a_replay_confirmed_root_and_compensation_active() -> None:
    """A: replay-confirmed root + compensatory → disambiguation ACTIVE."""
    hyps = _load_hypotheses()
    h7 = _ledger_entry_from_step13("H7:PARAMETER_GROUNDING_MISMATCH", VAL_CONFIRMS)
    h8 = _ledger_entry_from_step13("H8:PARAMETER_GROUNDING_MISMATCH", VAL_CONFIRMS)
    assessments = assess_entries([h7, h8], hyps)
    assert is_disambiguation_applicable(assessments[h7.cause_id])
    assert is_disambiguation_applicable(assessments[h8.cause_id])
    retained, demoted, _ = select_root_candidates_after_disambiguation(
        [h7.cause_id, h8.cause_id], assessments
    )
    assert demoted == [h7.cause_id]
    assert h8.cause_id in retained


def test_gating_b_symbolic_only_competing_hypotheses_not_applicable() -> None:
    """B: symbolic-only chains → disambiguation NOT APPLICABLE; no demotion."""
    up = CausalEvidenceEntry(
        cause_id="semantic:H_up",
        source=SOURCE_SEMANTIC,
        actual_cause=True,
        ac1=True,
        ac2=True,
        ac3=True,
        admissibility=ADMISSIBLE,
        hypothesis_id="H_up",
        subject="req:Q",
        causal_variables=[{"variable_type": "NODE_PRESENCE", "subject": "blocker", "actual_value": False}],
    )
    down = CausalEvidenceEntry(
        cause_id="semantic:H_down",
        source=SOURCE_SEMANTIC,
        actual_cause=True,
        ac1=True,
        ac2=True,
        ac3=True,
        admissibility=ADMISSIBLE,
        hypothesis_id="H_down",
        subject="req:Q",
        causal_variables=[
            {"variable_type": VAR_STATE_VALUE, "subject": "req:Q", "actual_value": False, "counterfactual_value": True}
        ],
    )
    hyps = SemanticHypothesisAnalysis(
        hypotheses=[
            SemanticFaultHypothesis(
                hypothesis_id="H_up",
                hypothesis_type=HYP_UNEXPECTED_STRUCTURE,
                subject="blocker",
                related_requirement="req:Q",
                evidence={
                    "checked_predicate": "req:Q",
                    "blocker_node": "blocker",
                    "blocked_path": "action:blocked",
                    "blocker_status": "FAILURE",
                },
            ),
            SemanticFaultHypothesis(
                hypothesis_id="H_down",
                hypothesis_type=HYP_STATE,
                subject="req:Q",
                related_requirement="req:Q",
            ),
        ],
        analysis_available=True,
    )
    assessments = assess_entries([up, down], hyps)
    assert assessments[up.cause_id].intervention_class == DISAMBIGUATION_NOT_APPLICABLE
    assert assessments[down.cause_id].intervention_class == DISAMBIGUATION_NOT_APPLICABLE
    retained, demoted, _ = select_root_candidates_after_disambiguation(
        [up.cause_id, down.cause_id], assessments
    )
    assert demoted == []
    assert set(retained) == {up.cause_id, down.cause_id}
    diag = FinalCausalDiagnosisSynthesizer().synthesize(
        CausalEvidenceLedger(entries=[up, down]), hypotheses=hyps, v2_active=True
    )
    assert diag.primary_root_cause_v2 == "semantic:H_up"


def test_gating_c_replay_inconclusive_not_compensatory() -> None:
    """C: replay-inconclusive → not labeled compensatory success."""
    hyps = _load_hypotheses()
    hyp_map = {h.hypothesis_id: h for h in hyps.hypotheses}
    entry = _ledger_entry_from_step13("H7:PARAMETER_GROUNDING_MISMATCH", None)
    entry.replay_validation = None
    assess = classify_intervention(
        entry, hyp_map["H7:PARAMETER_GROUNDING_MISMATCH"], hyp_map, replay_confirms=False
    )
    assert assess.intervention_class == DISAMBIGUATION_NOT_APPLICABLE
    assert assess.intervention_class != COMPENSATORY_INTERVENTION


def test_gating_e_replay_confirmed_with_symbolic_peer_no_unsupported_demotion() -> None:
    """E: replay-confirmed candidate + symbolic-only peer → peer not demoted as compensatory."""
    hyps = _load_hypotheses()
    h8 = _ledger_entry_from_step13("H8:PARAMETER_GROUNDING_MISMATCH", VAL_CONFIRMS)
    h7 = _ledger_entry_from_step13("H7:PARAMETER_GROUNDING_MISMATCH", None)
    h7.replay_validation = None
    assessments = assess_entries([h7, h8], hyps)
    assert assessments[h7.cause_id].intervention_class == DISAMBIGUATION_NOT_APPLICABLE
    retained, demoted, _ = select_root_candidates_after_disambiguation(
        [h7.cause_id, h8.cause_id], assessments
    )
    assert h7.cause_id not in demoted
    assert h8.cause_id in retained
