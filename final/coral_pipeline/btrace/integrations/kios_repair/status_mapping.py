"""Deterministic BTRACE evidence → CausalCandidate.causal_status mapping."""

from __future__ import annotations

from typing import Any, Mapping, Optional

from btrace.integrations.kios_repair.dto import (
    FINAL_CONFIRMED,
    FINAL_UNKNOWN,
    STATUS_CONFIRMED,
    STATUS_CONTRADICTED,
    STATUS_INCONCLUSIVE,
    STATUS_POSSIBLE,
)

# Final diagnosis abstention sentinels (from final_causal_diagnosis.py)
PRIMARY_ABSTENTIONS = frozenset(
    {
        "UNKNOWN",
        "NO_REPLAY_CONFIRMED_ROOT",
        "MULTIPLE",
        "",
        None,
    }
)

_CONTRADICT_MARKERS = frozenset(
    {
        "CONTRADICTS_SYMBOLIC_CAUSE",
        "CONTRADICTED",
        "REPLAY_CONTRADICTED",
    }
)

_CONFIRM_VALIDATION = frozenset(
    {
        "EXECUTABLE_REPLAY_CONFIRMED",
        "STRUCTURAL_COUNTERFACTUAL_VALIDATED",
    }
)

_CONFIRM_CONFIDENCE = frozenset(
    {
        "REPLAY_CONFIRMED",
        "STRUCTURALLY_VALIDATED",
    }
)


def map_final_status(primary_root_cause_v2: Optional[str]) -> str:
    """Package final_status: CONFIRMED iff BTRACE selected a concrete primary."""
    if primary_root_cause_v2 in PRIMARY_ABSTENTIONS:
        return FINAL_UNKNOWN
    return FINAL_CONFIRMED


def map_candidate_status_from_diagnosed(cause: Mapping[str, Any]) -> str:
    """Map a DiagnosedCause / step16 cause dict to candidate causal_status."""
    exec_v = str(cause.get("execution_validation") or "")
    replay = str(cause.get("replay_status") or "")
    elig = str(cause.get("selection_eligibility") or "")
    conf = str(cause.get("confidence") or "")
    vclass = str(cause.get("validation_class") or "")

    if (
        exec_v in _CONTRADICT_MARKERS
        or replay in _CONTRADICT_MARKERS
        or elig in _CONTRADICT_MARKERS
    ):
        return STATUS_CONTRADICTED

    if (
        exec_v == "CONFIRMED"
        or conf in _CONFIRM_CONFIDENCE
        or vclass in _CONFIRM_VALIDATION
    ):
        return STATUS_CONFIRMED

    # Symbolically / multi-step validated but not replay-confirmed
    if conf in {
        "SYMBOLICALLY_VALIDATED",
        "MULTI_STEP_SYMBOLIC_VALIDATED",
        "INCONCLUSIVE",
    } or vclass in {
        "SYMBOLIC_CAUSAL_VALIDATED",
        "MULTI_STEP_SYMBOLIC_VALIDATED",
        "UNRESOLVED",
    }:
        # Selected primary still "confirmed" at package level; candidate strength:
        if conf == "INCONCLUSIVE" or vclass == "UNRESOLVED":
            return STATUS_INCONCLUSIVE
        return STATUS_INCONCLUSIVE

    return STATUS_POSSIBLE


def map_ac_status(ac_causal_status: Optional[str]) -> Optional[str]:
    """Map SemanticActualCauseResult.causal_status → interface status or None (drop)."""
    st = str(ac_causal_status or "")
    if st == "ACTUAL_CAUSE":
        # Without replay confirm, treat as POSSIBLE until diagnosis says otherwise
        return STATUS_POSSIBLE
    if st == "INCONCLUSIVE":
        return STATUS_INCONCLUSIVE
    if st == "CAUSALITY_INCONCLUSIVE_SEARCH_LIMIT":
        return STATUS_INCONCLUSIVE
    if st in {"NOT_ACTUAL_CAUSE", "INELIGIBLE", "UNTESTED"}:
        return None  # not eligible as possible by itself from AC row
    return None


def is_replay_contradicted(entry: Mapping[str, Any]) -> bool:
    for key in (
        "execution_validation",
        "replay_status",
        "selection_eligibility",
        "replay_validation",
        "replay_outcome",
    ):
        val = str(entry.get(key) or "")
        if val in _CONTRADICT_MARKERS or "CONTRADICT" in val:
            return True
    return False
