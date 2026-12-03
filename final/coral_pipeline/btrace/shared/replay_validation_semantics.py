"""Replay validation semantics and causal-evidence authority (Phase 9.2).

General counterfactual-validation principles — no benchmark-specific logic.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from btrace.shared.causal_evidence import CausalEvidenceEntry, CausalEvidenceLedger
from btrace.shared.counterfactual_escalation import (
    AC2_EXECUTABLE_REPLAY,
    AC2_INCONCLUSIVE_REPLAY,
    AC2_UNSUPPORTED,
    AC2_VIOLATED_REPLAY,
    CounterfactualEscalationAnalysis,
)
from btrace.shared.executable_replay import (
    INIT_PARTIAL,
    INIT_VERIFIED,
    INT_ENSURE_STATE_BEFORE_BEHAVIOR,
    INT_ORDER,
    INT_REACHABILITY,
    INT_REMOVE_EFFECT_FAULT,
    INT_REMOVE_EXECUTION_FAULT,
    INT_STATE_INIT_REPAIR,
    OUTCOME_FAILURE,
    OUTCOME_SUCCESS,
    OUTCOME_TIMEOUT,
    VAL_CONFIRMS,
    VAL_CONTRADICTS,
    VAL_EXECUTION_ERROR,
    VAL_INCONCLUSIVE,
    VAL_UNSUPPORTED,
    ExecutableReplayAnalysis,
    ExecutableReplayResult,
    classify_replay_outcome,
)
from btrace.shared.semantic_causality import (
    SemanticActualCauseAnalysis,
    SemanticActualCauseResult,
    VAR_BEHAVIOR_EFFECT_REALIZATION,
    VAR_BEHAVIOR_OUTCOME,
    VAR_BEHAVIOR_ORDER,
    VAR_BEHAVIOR_REACHABILITY,
    VAR_STATE_VALUE,
)
from btrace.shared.semantic_fault import (
    HYP_EFFECT,
    HYP_EXECUTION,
    HYP_ORDER,
    HYP_REACH,
    HYP_STATE,
    SemanticHypothesisAnalysis,
)

SEM_POSITIVE = "POSITIVE_CAUSAL_EVIDENCE"
SEM_NEGATIVE = "NEGATIVE_CAUSAL_EVIDENCE"
SEM_UNAVAILABLE = "UNAVAILABLE_INCONCLUSIVE_EVIDENCE"

AUTHORITY_NONE = "NONE"
AUTHORITY_POSITIVE = "POSITIVE"
AUTHORITY_NEGATIVE = "NEGATIVE"

FIDELITY_EXACT = "EXACT"
FIDELITY_BROADER = "BROADER_THAN_HYPOTHESIS"
FIDELITY_UNKNOWN = "UNKNOWN"

FINAL_AC2_SYMBOLIC = "SYMBOLIC"
FINAL_AC2_EXECUTABLE = "EXECUTABLE"
FINAL_AC2_INCONCLUSIVE = "INCONCLUSIVE"
FINAL_AC2_MIXED_INCONCLUSIVE = "SYMBOLIC_SUPPORTED_EXECUTABLE_INCONCLUSIVE"


@dataclass(frozen=True)
class ReplayResultContract:
    attempted: bool
    intervention_applied: bool
    execution_completed: bool
    mission_observed: bool
    validation_semantics: str
    semantic_class: str
    error_kind: Optional[str]
    executable_validation_authority: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "attempted": self.attempted,
            "intervention_applied": self.intervention_applied,
            "execution_completed": self.execution_completed,
            "mission_observed": self.mission_observed,
            "validation_semantics": self.validation_semantics,
            "semantic_class": self.semantic_class,
            "error_kind": self.error_kind,
            "executable_validation_authority": self.executable_validation_authority,
        }


def replay_positive_evidence_requires(
    *,
    intervention_applied: bool,
    execution_completed: bool,
    mission_observed: bool,
    validation_semantics: str,
) -> bool:
    """Invariant: EXECUTION_ERROR and other unavailable states never satisfy positive evidence."""
    if validation_semantics in {
        VAL_EXECUTION_ERROR,
        VAL_UNSUPPORTED,
        VAL_INCONCLUSIVE,
    }:
        return False
    return (
        intervention_applied
        and execution_completed
        and mission_observed
        and validation_semantics == VAL_CONFIRMS
    )


def _error_kind(validation: str, limitations: Sequence[str]) -> Optional[str]:
    if validation != VAL_EXECUTION_ERROR:
        if validation == VAL_UNSUPPORTED:
            return "UNSUPPORTED_INTERVENTION"
        if validation == VAL_INCONCLUSIVE and any("timeout" in str(x).lower() for x in limitations):
            return "TIMEOUT"
        return None
    for lim in limitations:
        text = str(lim).lower()
        if "timeout" in text:
            return "TIMEOUT"
        if "runtime_error" in text or "execution_error" in text:
            return "RUNTIME_ERROR"
        if "intervention_error" in text:
            return "INTERVENTION_ERROR"
    return "EXECUTION_ERROR"


def classify_intervention_fidelity(
    *,
    hypothesis_type: Optional[str],
    intervention_kind: Optional[str],
    causal_variables: Optional[Sequence[Mapping[str, Any]]] = None,
) -> str:
    """Classify whether an intervention targets exactly the hypothesized causal variable."""
    hyp = hypothesis_type or ""
    kind = intervention_kind or ""
    types = {v.get("variable_type") for v in (causal_variables or []) if isinstance(v, Mapping)}

    if hyp == HYP_EXECUTION or VAR_BEHAVIOR_OUTCOME in types:
        if kind == INT_REMOVE_EXECUTION_FAULT:
            return FIDELITY_EXACT
        if kind == INT_REMOVE_EFFECT_FAULT:
            return FIDELITY_BROADER
        return FIDELITY_UNKNOWN

    if hyp == HYP_EFFECT or VAR_BEHAVIOR_EFFECT_REALIZATION in types:
        if kind == INT_REMOVE_EFFECT_FAULT:
            return FIDELITY_EXACT
        if kind == INT_REMOVE_EXECUTION_FAULT:
            return FIDELITY_BROADER
        return FIDELITY_UNKNOWN

    if hyp == HYP_STATE or VAR_STATE_VALUE in types:
        if kind in {INT_STATE_INIT_REPAIR, INT_ENSURE_STATE_BEFORE_BEHAVIOR}:
            return FIDELITY_EXACT
        return FIDELITY_UNKNOWN

    if hyp == HYP_REACH or VAR_BEHAVIOR_REACHABILITY in types:
        if kind == INT_REACHABILITY:
            return FIDELITY_EXACT
        return FIDELITY_UNKNOWN

    if hyp == HYP_ORDER or VAR_BEHAVIOR_ORDER in types:
        if kind == INT_ORDER:
            return FIDELITY_EXACT
        return FIDELITY_UNKNOWN

    return FIDELITY_UNKNOWN


def _semantic_class(
    validation: str,
    *,
    intervention_applied: bool,
    execution_completed: bool,
    mission_observed: bool,
    fidelity: str,
) -> str:
    if validation == VAL_CONTRADICTS and intervention_applied and execution_completed and mission_observed:
        return SEM_NEGATIVE
    if replay_positive_evidence_requires(
        intervention_applied=intervention_applied,
        execution_completed=execution_completed,
        mission_observed=mission_observed,
        validation_semantics=validation,
    ):
        if fidelity == FIDELITY_BROADER:
            return SEM_UNAVAILABLE
        return SEM_POSITIVE
    return SEM_UNAVAILABLE


def _authority(semantic_class: str) -> str:
    if semantic_class == SEM_POSITIVE:
        return AUTHORITY_POSITIVE
    if semantic_class == SEM_NEGATIVE:
        return AUTHORITY_NEGATIVE
    return AUTHORITY_NONE


def build_replay_contract(
    *,
    replay_validation: str,
    intervention_applied: bool = False,
    execution_completed: bool = False,
    mission_outcome: Optional[str] = None,
    limitations: Optional[Sequence[str]] = None,
    hypothesis_type: Optional[str] = None,
    intervention_kind: Optional[str] = None,
    causal_variables: Optional[Sequence[Mapping[str, Any]]] = None,
    attempted: bool = True,
) -> ReplayResultContract:
    mission_observed = mission_outcome is not None and mission_outcome not in {OUTCOME_TIMEOUT}
    fidelity = classify_intervention_fidelity(
        hypothesis_type=hypothesis_type,
        intervention_kind=intervention_kind,
        causal_variables=causal_variables,
    )
    sem = _semantic_class(
        replay_validation,
        intervention_applied=intervention_applied,
        execution_completed=execution_completed,
        mission_observed=mission_observed,
        fidelity=fidelity,
    )
    return ReplayResultContract(
        attempted=attempted,
        intervention_applied=intervention_applied,
        execution_completed=execution_completed,
        mission_observed=mission_observed,
        validation_semantics=replay_validation,
        semantic_class=sem,
        error_kind=_error_kind(replay_validation, limitations or ()),
        executable_validation_authority=_authority(sem),
    )


def build_replay_contract_from_result(
    result: ExecutableReplayResult,
    *,
    hypothesis_type: Optional[str] = None,
    intervention_kind: Optional[str] = None,
    causal_variables: Optional[Sequence[Mapping[str, Any]]] = None,
) -> ReplayResultContract:
    return build_replay_contract(
        replay_validation=result.replay_validation,
        intervention_applied=bool(result.intervention_applied),
        execution_completed=bool(result.replay_completed),
        mission_outcome=result.mission_outcome,
        limitations=result.limitations,
        hypothesis_type=hypothesis_type or (result.metadata or {}).get("hypothesis_type"),
        intervention_kind=intervention_kind or (result.metadata or {}).get("intervention_kind"),
        causal_variables=causal_variables,
        attempted=bool(result.replay_started or result.supported),
    )


def finalize_executable_replay_result(
    result: ExecutableReplayResult,
    *,
    original_outcome: str,
) -> ExecutableReplayResult:
    """Ensure replay_validation reflects classify_replay_outcome when executor omitted it."""
    if result.replay_validation == VAL_EXECUTION_ERROR:
        return result
    if result.replay_validation == VAL_UNSUPPORTED and not result.replay_completed:
        return result
    if result.replay_validation in {VAL_CONFIRMS, VAL_CONTRADICTS} and result.replay_completed:
        return result
    error = None
    if result.replay_validation == VAL_EXECUTION_ERROR:
        error = "execution_error"
    validation, conflict = classify_replay_outcome(
        original_outcome=original_outcome,
        replay_outcome=result.mission_outcome,
        intervention_applied=result.intervention_applied,
        initial_state_equivalence=result.initial_state_equivalence,
        supported=result.supported,
        completed=result.replay_completed,
        error=error,
    )
    result.replay_validation = validation
    result.symbolic_replay_conflict = conflict
    return result


def resolve_final_ac2_metadata(
    ac_row: SemanticActualCauseResult,
    contract: ReplayResultContract,
    *,
    escalation_ac2: Optional[str] = None,
) -> Dict[str, Any]:
    """Separate symbolic, executable, and combined AC2 views without rewriting AC booleans."""
    cf = dict(ac_row.counterfactual_result or {})
    symbolic_validation = cf.get("counterfactual_validation") or cf.get("validation")
    symbolic_ac2 = bool(ac_row.ac2_passed)

    executable_ac2: str
    if contract.executable_validation_authority == AUTHORITY_POSITIVE:
        executable_ac2 = AC2_EXECUTABLE_REPLAY
    elif contract.executable_validation_authority == AUTHORITY_NEGATIVE:
        executable_ac2 = AC2_VIOLATED_REPLAY
    elif contract.validation_semantics == VAL_UNSUPPORTED:
        executable_ac2 = AC2_UNSUPPORTED
    else:
        executable_ac2 = AC2_INCONCLUSIVE_REPLAY

    if escalation_ac2:
        executable_ac2 = escalation_ac2

    if symbolic_ac2 and contract.executable_validation_authority == AUTHORITY_NONE:
        final_ac2 = FINAL_AC2_MIXED_INCONCLUSIVE
    elif contract.executable_validation_authority == AUTHORITY_POSITIVE:
        final_ac2 = FINAL_AC2_EXECUTABLE
    elif symbolic_ac2 and contract.executable_validation_authority != AUTHORITY_NEGATIVE:
        final_ac2 = FINAL_AC2_SYMBOLIC
    else:
        final_ac2 = FINAL_AC2_INCONCLUSIVE

    return {
        "symbolic_counterfactual_result": symbolic_validation,
        "executable_replay_result": contract.validation_semantics,
        "final_ac2_result": final_ac2,
        "symbolic_ac2_passed": symbolic_ac2,
        "executable_ac2_evidence": executable_ac2,
        "executable_validation_authority": contract.executable_validation_authority,
        "replay_semantic_class": contract.semantic_class,
        "intervention_fidelity": classify_intervention_fidelity(
            hypothesis_type=ac_row.hypothesis_type,
            intervention_kind=(cf.get("phase16_escalation") or {}).get("intervention_kind"),
            causal_variables=[v.to_dict() for v in ac_row.causal_variables],
        ),
    }


def _stamp_entry(entry: CausalEvidenceEntry, contract: ReplayResultContract, fidelity: str) -> None:
    meta = dict(entry.metadata or {})
    replay_meta = dict(meta.get("replay") or {})
    replay_meta["replay_validation_contract"] = contract.to_dict()
    replay_meta["replay_semantic_class"] = contract.semantic_class
    replay_meta["executable_validation_authority"] = contract.executable_validation_authority
    replay_meta["intervention_fidelity"] = fidelity
    meta["replay"] = replay_meta
    meta["v2_replay_validation_integrity"] = {
        "replay_semantic_class": contract.semantic_class,
        "executable_validation_authority": contract.executable_validation_authority,
        "intervention_fidelity": fidelity,
        "validation_semantics": contract.validation_semantics,
    }
    entry.metadata = meta


def apply_v2_replay_validation_integrity(
    ledger: CausalEvidenceLedger,
    ac_analysis: SemanticActualCauseAnalysis,
    replay_analysis: ExecutableReplayAnalysis,
    escalation: CounterfactualEscalationAnalysis,
    hypotheses: SemanticHypothesisAnalysis,
) -> Dict[str, Any]:
    """Stamp replay semantic classes and validation authority (V2 ACTIVE path only)."""
    esc_by_hid = {r.hypothesis_id: r for r in escalation.results}
    ac_by_hid = {r.hypothesis_id: r for r in ac_analysis.results}
    hyp_by_id = {h.hypothesis_id: h for h in hypotheses.hypotheses}
    replay_by_cause = {r.cause_id: r for r in replay_analysis.results}

    stamped = 0
    positive = negative = unavailable = 0

    for entry in ledger.entries:
        hyp_type = (entry.metadata or {}).get("hypothesis_type")
        hid = entry.hypothesis_id
        hyp = hyp_by_id.get(hid or "")
        if hyp is not None:
            hyp_type = hyp.hypothesis_type

        replay_result = replay_by_cause.get(entry.cause_id)
        replay_block = dict((entry.metadata or {}).get("replay") or {})
        intervention_kind = replay_block.get("intervention_kind")

        if replay_result is not None:
            intervention_kind = intervention_kind or (replay_result.metadata or {}).get(
                "intervention_kind"
            )
            replay_result = finalize_executable_replay_result(
                replay_result,
                original_outcome=OUTCOME_FAILURE,
            )
            contract = build_replay_contract_from_result(
                replay_result,
                hypothesis_type=hyp_type,
                intervention_kind=intervention_kind,
                causal_variables=entry.causal_variables,
            )
        else:
            esc = esc_by_hid.get(hid or "")
            validation = VAL_INCONCLUSIVE
            intervention_applied = False
            execution_completed = False
            mission_outcome = None
            limitations: List[str] = []
            if esc is not None and esc.replay_attempted:
                validation = esc.replay_result or VAL_INCONCLUSIVE
                intervention_applied = True
                execution_completed = validation not in {VAL_EXECUTION_ERROR, VAL_UNSUPPORTED}
                mission_outcome = esc.replay_outcome
                limitations = list(esc.limitations or [])
                intervention_kind = intervention_kind or esc.intervention_kind
            contract = build_replay_contract(
                replay_validation=validation,
                intervention_applied=intervention_applied,
                execution_completed=execution_completed,
                mission_outcome=mission_outcome,
                limitations=limitations,
                hypothesis_type=hyp_type,
                intervention_kind=intervention_kind,
                causal_variables=entry.causal_variables,
                attempted=bool(esc and esc.replay_attempted),
            )

        fidelity = classify_intervention_fidelity(
            hypothesis_type=hyp_type,
            intervention_kind=intervention_kind,
            causal_variables=entry.causal_variables,
        )
        _stamp_entry(entry, contract, fidelity)

        ac_row = ac_by_hid.get(hid or "")
        if ac_row is not None:
            esc = esc_by_hid.get(hid or "")
            esc_ac2 = esc.ac2_evidence if esc is not None else None
            integrity = resolve_final_ac2_metadata(ac_row, contract, escalation_ac2=esc_ac2)
            integrity["intervention_fidelity"] = fidelity
            cf = dict(ac_row.counterfactual_result or {})
            cf["v2_replay_validation_integrity"] = integrity
            ac_row.counterfactual_result = cf

        stamped += 1
        if contract.semantic_class == SEM_POSITIVE:
            positive += 1
        elif contract.semantic_class == SEM_NEGATIVE:
            negative += 1
        else:
            unavailable += 1

    return {
        "v2_replay_validation_stamped": stamped,
        "v2_replay_positive_evidence": positive,
        "v2_replay_negative_evidence": negative,
        "v2_replay_unavailable_evidence": unavailable,
    }
