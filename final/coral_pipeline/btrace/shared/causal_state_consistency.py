"""AC-to-ledger causal state consistency and transition provenance (Phase 9.4).

General causal-state propagation — no benchmark-specific logic.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from btrace.shared.causal_evidence import CausalEvidenceEntry, CausalEvidenceLedger
from btrace.shared.causal_hypothesis_identity import causal_identity
from btrace.shared.replay_validation_semantics import AUTHORITY_NEGATIVE
from btrace.shared.semantic_causality import SemanticActualCauseAnalysis, SemanticActualCauseResult
from btrace.shared.semantic_fault import SemanticFaultHypothesis, SemanticHypothesisAnalysis

# Transition reasons (non-oracle).
TRANSITION_NONE = "NONE"
TRANSITION_LEDGER_ADMITTED = "LEDGER_ADMITTED"
TRANSITION_AC_GATE_NOT_ACTUAL = "AC_NOT_ACTUAL_CAUSE"
TRANSITION_AC_GATE_AC1 = "AC1_NOT_SUPPORTED"
TRANSITION_AC_GATE_AC2 = "AC2_NOT_SATISFIED"
TRANSITION_AC_GATE_AC3 = "AC3_NOT_MINIMAL"
TRANSITION_REPLAY_CONTRADICTION = "REPLAY_CONTRADICTION"
TRANSITION_ESCALATION_DEMOTION = "ESCALATION_REPLAY_DEMOTION"
TRANSITION_INCONCLUSIVE_REPLAY_PRESERVED = "INCONCLUSIVE_REPLAY_PRESERVED"

CONFIDENCE_GROUNDED = "GROUNDED"
CONFIDENCE_INSUFFICIENT = "INSUFFICIENT"


@dataclass(frozen=True)
class CausalStateTransitionRecord:
    hypothesis_id: str
    causal_identity_key: str
    prior_actual_cause: bool
    new_actual_cause: bool
    transition_reason: str
    evidence_source: str
    semantic_ac_actual_cause: bool
    ac1: bool
    ac2: bool
    ac3: bool
    ledger_actual_cause: Optional[bool]
    admissibility: Optional[str] = None
    replay_authority: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "hypothesis_id": self.hypothesis_id,
            "causal_identity_key": self.causal_identity_key,
            "prior_actual_cause": self.prior_actual_cause,
            "new_actual_cause": self.new_actual_cause,
            "transition_reason": self.transition_reason,
            "evidence_source": self.evidence_source,
            "semantic_ac_actual_cause": self.semantic_ac_actual_cause,
            "ac1": self.ac1,
            "ac2": self.ac2,
            "ac3": self.ac3,
            "ledger_actual_cause": self.ledger_actual_cause,
            "admissibility": self.admissibility,
            "replay_authority": self.replay_authority,
        }


def _identity_key(hyp: Optional[SemanticFaultHypothesis]) -> str:
    if hyp is None:
        return ""
    return repr(causal_identity(hyp))


def _hyp_lookup(
    hypothesis_id: str,
    hyp_by_id: Mapping[str, SemanticFaultHypothesis],
    identity_index: Mapping[str, SemanticFaultHypothesis],
) -> Optional[SemanticFaultHypothesis]:
    hyp = hyp_by_id.get(hypothesis_id)
    if hyp is not None:
        return hyp
    return identity_index.get(hypothesis_id)


def build_identity_index(
    hypotheses: Sequence[SemanticFaultHypothesis],
) -> Dict[str, SemanticFaultHypothesis]:
    """Map causal_identity repr → hypothesis (latest ID wins)."""
    out: Dict[str, SemanticFaultHypothesis] = {}
    for hyp in hypotheses:
        out[repr(causal_identity(hyp))] = hyp
    return out


def infer_ledger_transition_reason(row: SemanticActualCauseResult) -> str:
    """Why a semantic AC row was or was not admitted to ledger entries."""
    if row.is_actual_cause and row.ac1_passed and row.ac2_passed and row.ac3_passed:
        return TRANSITION_LEDGER_ADMITTED
    if not row.is_actual_cause:
        cf = row.counterfactual_result or {}
        esc = cf.get("phase16_escalation") or {}
        if esc.get("resolved_counterfactual_status") == "RESOLVED_FAILURE":
            return TRANSITION_REPLAY_CONTRADICTION
        if not row.ac1_passed:
            return TRANSITION_AC_GATE_AC1
        if not row.ac2_passed:
            return TRANSITION_AC_GATE_AC2
        if not row.ac3_passed:
            return TRANSITION_AC_GATE_AC3
        return TRANSITION_AC_GATE_NOT_ACTUAL
    if not row.ac1_passed:
        return TRANSITION_AC_GATE_AC1
    if not row.ac2_passed:
        return TRANSITION_AC_GATE_AC2
    if not row.ac3_passed:
        return TRANSITION_AC_GATE_AC3
    return TRANSITION_AC_GATE_NOT_ACTUAL


def stamp_causal_state_provenance(
    *,
    target: Dict[str, Any],
    ac_row: SemanticActualCauseResult,
    hyp: Optional[SemanticFaultHypothesis],
    ledger_actual_cause: Optional[bool],
    evidence_source: str,
) -> None:
    """Attach structured causal-state provenance without collapsing booleans."""
    transition = infer_ledger_transition_reason(ac_row)
    prior = bool(ac_row.is_actual_cause)
    new = bool(ledger_actual_cause) if ledger_actual_cause is not None else prior
    if prior and not new and transition == TRANSITION_LEDGER_ADMITTED:
        transition = TRANSITION_NONE
    target["v2_causal_state"] = {
        "semantic_ac_actual_cause": prior,
        "reconciled_actual_cause": prior,
        "ledger_actual_cause": ledger_actual_cause,
        "ac1": ac_row.ac1_passed,
        "ac2": ac_row.ac2_passed,
        "ac3": ac_row.ac3_passed,
        "causal_identity_key": _identity_key(hyp),
        "transition_reason": transition,
        "evidence_source": evidence_source,
    }


def stamp_entry_causal_state(
    entry: CausalEvidenceEntry,
    ac_row: SemanticActualCauseResult,
    hyp: Optional[SemanticFaultHypothesis],
) -> None:
    meta = dict(entry.metadata or {})
    stamp_causal_state_provenance(
        target=meta,
        ac_row=ac_row,
        hyp=hyp,
        ledger_actual_cause=True,
        evidence_source="CausalEvidenceReconciler",
    )
    entry.metadata = meta


def stamp_inconclusive_causal_state(
    row: Dict[str, Any],
    ac_row: SemanticActualCauseResult,
    hyp: Optional[SemanticFaultHypothesis],
) -> None:
    stamp_causal_state_provenance(
        target=row,
        ac_row=ac_row,
        hyp=hyp,
        ledger_actual_cause=False,
        evidence_source="CausalEvidenceReconciler.inconclusive",
    )


def audit_ac_ledger_transitions(
    semantic: SemanticActualCauseAnalysis,
    ledger: CausalEvidenceLedger,
    hypotheses: Optional[SemanticHypothesisAnalysis],
) -> List[CausalStateTransitionRecord]:
    """Read-only audit: semantic AC row → ledger placement."""
    hyp_by_id = {h.hypothesis_id: h for h in (hypotheses.hypotheses if hypotheses else [])}
    identity_index = build_identity_index(hypotheses.hypotheses if hypotheses else [])
    entry_by_hid = {
        e.hypothesis_id: e for e in ledger.entries if e.hypothesis_id
    }
    inconclusive_by_hid = {
        r.get("hypothesis_id"): r for r in ledger.inconclusive if r.get("hypothesis_id")
    }
    records: List[CausalStateTransitionRecord] = []
    for ac_row in semantic.results:
        hid = ac_row.hypothesis_id
        hyp = _hyp_lookup(hid, hyp_by_id, identity_index)
        entry = entry_by_hid.get(hid)
        incon = inconclusive_by_hid.get(hid)
        ledger_actual = None if entry is None and incon is None else bool(entry is not None)
        admissibility = None if entry is None else entry.admissibility
        replay_auth = None
        if entry is not None:
            v2 = (entry.metadata or {}).get("v2_replay_validation_integrity") or {}
            replay_auth = v2.get("executable_validation_authority")
        prior = bool(ac_row.is_actual_cause)
        new = bool(ledger_actual) if ledger_actual is not None else prior
        reason = infer_ledger_transition_reason(ac_row)
        if prior and not new:
            pass  # explicit reason already in infer
        elif not prior and not new:
            reason = infer_ledger_transition_reason(ac_row)
        elif prior and new:
            reason = TRANSITION_LEDGER_ADMITTED
        records.append(
            CausalStateTransitionRecord(
                hypothesis_id=hid,
                causal_identity_key=_identity_key(hyp),
                prior_actual_cause=prior,
                new_actual_cause=new,
                transition_reason=reason,
                evidence_source="semantic_to_ledger",
                semantic_ac_actual_cause=prior,
                ac1=ac_row.ac1_passed,
                ac2=ac_row.ac2_passed,
                ac3=ac_row.ac3_passed,
                ledger_actual_cause=ledger_actual,
                admissibility=admissibility,
                replay_authority=replay_auth,
            )
        )
    return records


def apply_v2_causal_state_provenance(
    ledger: CausalEvidenceLedger,
    semantic: SemanticActualCauseAnalysis,
    hypotheses: SemanticHypothesisAnalysis,
    *,
    replay_analysis: Optional[Any] = None,
) -> Dict[str, Any]:
    """Stamp v2 causal-state provenance on ledger rows (V2 ACTIVE path only)."""
    hyp_by_id = {h.hypothesis_id: h for h in hypotheses.hypotheses}
    identity_index = build_identity_index(hypotheses.hypotheses)
    ac_by_id = {r.hypothesis_id: r for r in semantic.results}
    silent_demotions = 0
    inconclusive_preserved = 0

    for entry in ledger.entries:
        ac_row = ac_by_id.get(entry.hypothesis_id or "")
        if ac_row is None:
            continue
        hyp = _hyp_lookup(entry.hypothesis_id or "", hyp_by_id, identity_index)
        stamp_entry_causal_state(entry, ac_row, hyp)
        if ac_row.is_actual_cause and not entry.actual_cause:
            silent_demotions += 1

    for row in ledger.inconclusive:
        hid = row.get("hypothesis_id")
        if not hid:
            continue
        ac_row = ac_by_id.get(str(hid))
        if ac_row is None:
            continue
        hyp = _hyp_lookup(str(hid), hyp_by_id, identity_index)
        stamp_inconclusive_causal_state(row, ac_row, hyp)
        if ac_row.is_actual_cause and not row.get("actual_cause", False):
            silent_demotions += 1
        if ac_row.is_actual_cause and row.get("actual_cause", False) is False:
            v2 = row.get("v2_causal_state") or {}
            if v2.get("transition_reason") == TRANSITION_INCONCLUSIVE_REPLAY_PRESERVED:
                inconclusive_preserved += 1

    transitions = audit_ac_ledger_transitions(semantic, ledger, hypotheses)
    metrics = {
        "v2_causal_state_stamped": len(transitions),
        "v2_silent_actual_cause_demotions": silent_demotions,
        "v2_inconclusive_replay_preserved": inconclusive_preserved,
        "v2_ac_ledger_transitions": [t.to_dict() for t in transitions],
    }
    ledger.metrics = dict(ledger.metrics or {})
    ledger.metrics.update(metrics)
    return metrics


def record_escalation_transition(
    cf: Dict[str, Any],
    *,
    prior_actual_cause: bool,
    new_actual_cause: bool,
    reason: str,
) -> None:
    """Structured transition record when escalation modifies actual_cause."""
    cf["v2_causal_state_transition"] = {
        "prior_actual_cause": prior_actual_cause,
        "new_actual_cause": new_actual_cause,
        "transition_reason": reason,
        "evidence_source": "CounterfactualEscalationAnalyzer",
    }
