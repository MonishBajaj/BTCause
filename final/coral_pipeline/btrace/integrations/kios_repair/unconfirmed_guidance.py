"""P1 adapter policy: forward evidence-backed but unconfirmed hypotheses to KIOS guidance.

Does not alter BTRACE diagnosis, AC tests, or causal modules.
"""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional, Set, Tuple

from btrace.integrations.kios_repair.dto import (
    FINAL_UNKNOWN,
    GUIDANCE_INCONCLUSIVE,
    GUIDANCE_SYMBOLIC_NOT_CONFIRMED,
)

_BOOKKEEPING_HYP_TYPES = frozenset({"UNMODELED_CAUSE"})

_HARD_EXCLUSION_AC = frozenset({"INELIGIBLE"})


def replay_contradicted_hypothesis_ids(step16: Mapping[str, Any]) -> Set[str]:
    """Hypothesis ids BTRACE placed in final replay_contradicted (hard exclude)."""
    ids: Set[str] = set()
    for cause in step16.get("replay_contradicted") or []:
        if not isinstance(cause, dict):
            continue
        hid = (cause.get("metadata") or {}).get("hypothesis_id") or cause.get(
            "hypothesis_id"
        )
        if hid:
            ids.add(str(hid))
        cid = cause.get("cause_id")
        if isinstance(cid, str) and cid.startswith("hypothesis:"):
            ids.add(cid.split(":", 1)[1])
    return ids


def _has_grounding(hyp: Mapping[str, Any]) -> bool:
    subject = hyp.get("subject")
    rel = hyp.get("related_behavior")
    if subject and str(subject).strip():
        return True
    if rel and str(rel).strip():
        return True
    binding = hyp.get("proposed_binding") or {}
    return bool(binding)


def classify_unconfirmed_guidance(
    ac: Mapping[str, Any],
) -> Optional[str]:
    """Return guidance_reason if AC row supports unconfirmed forwarding."""
    ac_st = str(ac.get("causal_status") or "")
    if ac_st not in {"NOT_ACTUAL_CAUSE", "INCONCLUSIVE"}:
        return None
    if not ac.get("ac1_passed"):
        return None
    if ac_st == "INCONCLUSIVE":
        return GUIDANCE_INCONCLUSIVE
    # NOT_ACTUAL_CAUSE with AC1 but not AC2 — symbolic non-confirmation
    if ac.get("ac2_passed") is True:
        return None
    return GUIDANCE_SYMBOLIC_NOT_CONFIRMED


def is_hard_excluded_from_guidance(
    *,
    hypothesis_id: str,
    hyp: Mapping[str, Any],
    ac: Optional[Mapping[str, Any]],
    replay_contradicted_ids: Set[str],
) -> bool:
    if hypothesis_id in replay_contradicted_ids:
        return True
    htype = str(hyp.get("hypothesis_type") or "")
    if htype in _BOOKKEEPING_HYP_TYPES:
        return True
    if not _has_grounding(hyp):
        return True
    if ac is None:
        return False
    ac_st = str(ac.get("causal_status") or "")
    if ac_st in _HARD_EXCLUSION_AC:
        return True
    # Only step16 replay_contradicted is hard exclusion — not raw AC replay
    # markers alone (see g2_gear_04 vs remove_hold_default_t0).
    sel = str(ac.get("selection_eligibility") or "")
    if sel == "REPLAY_CONTRADICTED":
        return True
    return False


def collect_unconfirmed_possible(
    *,
    final_status: str,
    step16: Mapping[str, Any],
    hyps: Mapping[str, Mapping[str, Any]],
    acs: Mapping[str, Mapping[str, Any]],
    excluded_ids: Set[str],
) -> Tuple[Dict[str, Tuple[Mapping[str, Any], Optional[Mapping[str, Any]], str]], Set[str]]:
    """Return hid → (hyp, ac, guidance_reason) for adapter-level unconfirmed pool.

    Only when final diagnosis abstained (UNKNOWN).
    """
    if final_status != FINAL_UNKNOWN:
        return {}, excluded_ids

    replay_bad = replay_contradicted_hypothesis_ids(step16)
    out: Dict[str, Tuple[Mapping[str, Any], Optional[Mapping[str, Any]], str]] = {}

    def _consider(hid: str) -> None:
        if hid in out or hid in excluded_ids or f"hypothesis:{hid}" in excluded_ids:
            return
        hyp = hyps.get(hid)
        if not hyp:
            return
        ac = acs.get(hid)
        if is_hard_excluded_from_guidance(
            hypothesis_id=hid,
            hyp=hyp,
            ac=ac,
            replay_contradicted_ids=replay_bad,
        ):
            return
        if ac is None:
            return
        reason = classify_unconfirmed_guidance(ac)
        if reason is None:
            return
        out[hid] = (hyp, ac, reason)

    # AC-indexed hypotheses (includes NOT_ACTUAL_CAUSE not promoted to primary)
    for hid in hyps:
        _consider(hid)

    # Hypothesis-retained inconclusive stubs (UNTESTED) tied to AC NOT_ACTUAL_CAUSE
    for cause in step16.get("inconclusive_causes") or []:
        if not isinstance(cause, dict):
            continue
        hid = (cause.get("metadata") or {}).get("hypothesis_id") or cause.get(
            "hypothesis_id"
        )
        if not hid:
            continue
        _consider(str(hid))

    return out, excluded_ids | replay_bad
