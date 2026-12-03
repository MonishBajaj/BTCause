"""Evaluation-only repair target alignment (post-repair)."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Set

from btrace.integrations.kios_repair.dto import (
    CausalCandidate,
    CausalDiagnosisPackage,
)
from btrace.integrations.kios_repair.guidance import resolve_assisted_authority
from btrace.integrations.kios_repair.tree_utils import structural_diff

# Post-repair alignment categories (evaluation only)
ALIGN_DIRECT_CONFIRMED = "DIRECTLY_ADDRESSES_CONFIRMED_CAUSE"
ALIGN_DIRECT_POSSIBLE = "DIRECTLY_ADDRESSES_POSSIBLE_CAUSE"
ALIGN_RELATED = "ADDRESSES_RELATED_PATH"
ALIGN_SYMPTOM = "DOWNSTREAM_SYMPTOM_REPAIR"
ALIGN_UNRELATED = "UNRELATED"
ALIGN_NO_GUIDANCE = "NO_BTRACE_GUIDANCE"
OUT_OF_GUIDANCE = "OUT_OF_BTRACE_GUIDANCE"

FAILED_NODE_OVERRIDE = "FAILED_NODE_OVERRIDE"
STATUS_INFLATION = "STATUS_INFLATION"


def _norm(s: Optional[str]) -> str:
    return re.sub(r"\s+", " ", str(s or "").strip().lower())


def _tree_text(tree: Dict[str, Any]) -> str:
    return _norm(json_dumps_tree(tree))


def json_dumps_tree(tree: Dict[str, Any]) -> str:
    import json

    return json.dumps(tree, sort_keys=True, default=str)


def _tokens_from_candidate(c: CausalCandidate) -> Set[str]:
    out: Set[str] = set()
    for field in (
        c.subject,
        c.display,
        c.actual_proposition,
        c.counterfactual_value,
        c.counterfactual_repair,
        c.implicated_node,
    ):
        if field:
            out.add(_norm(field))
            for part in re.split(r"[^a-zA-Z0-9_]+", _norm(field)):
                if len(part) >= 4:
                    out.add(part)
    if c.binding:
        for v in c.binding.values():
            if v:
                out.add(_norm(str(v)))
    # behavior names from subject
    subj = c.subject or ""
    if subj and not subj.startswith("action:"):
        out.add(_norm(subj))
    return {t for t in out if t}


def _mentions_candidate(text: str, c: CausalCandidate) -> bool:
    t = _norm(text)
    toks = _tokens_from_candidate(c)
    hits = sum(1 for tok in toks if tok and tok in t)
    return hits >= 1 and (
        hits >= 2 or any(len(tok) >= 8 and tok in t for tok in toks)
    )


def _tree_mentions_candidate(tree: Dict[str, Any], c: CausalCandidate) -> bool:
    return _mentions_candidate(_tree_text(tree), c)


def evaluate_alignment(
    *,
    repaired_tree: Optional[Dict[str, Any]],
    original_tree: Dict[str, Any],
    pkg: Optional[CausalDiagnosisPackage],
    failed_node_name: Optional[str],
    llm_thought: Optional[str] = None,
    arm: str,
) -> Dict[str, Any]:
    """Evaluation-only alignment of repair vs BTRACE guidance."""
    from btrace.integrations.kios_repair.context import ARM_ASSISTED, ARM_ORIGINAL

    result: Dict[str, Any] = {
        "arm": arm,
        "alignment": ALIGN_NO_GUIDANCE if arm == ARM_ORIGINAL else None,
        "out_of_btrace_guidance": False,
        "failed_node_override": False,
        "status_inflation": False,
        "addressed_candidate_ids": [],
        "edit_metrics": {},
    }

    if repaired_tree is not None:
        result["edit_metrics"] = structural_diff(original_tree, repaired_tree)

    text = " ".join(filter(None, [llm_thought or "", _tree_text(repaired_tree or {})]))

    if arm == ARM_ORIGINAL:
        result["alignment"] = ALIGN_NO_GUIDANCE
        return result

    if pkg is None:
        result["alignment"] = ALIGN_NO_GUIDANCE
        return result

    auth = resolve_assisted_authority(pkg)
    candidates = auth.primary_candidates
    excluded = auth.excluded_candidates

    addressed: List[str] = []
    for c in candidates:
        cid = c.hypothesis_id or c.cause_id
        if _tree_mentions_candidate(repaired_tree or {}, c) or _mentions_candidate(text, c):
            if cid:
                addressed.append(str(cid))

    for c in excluded:
        if _tree_mentions_candidate(repaired_tree or {}, c) or _mentions_candidate(text, c):
            result["out_of_btrace_guidance"] = True

    # Out of guidance: mentions nothing from allowed set but mentions unrelated cause narrative
    allowed_ids = {str(c.hypothesis_id or c.cause_id) for c in candidates}
    if candidates and not addressed:
        result["out_of_btrace_guidance"] = True
        result["alignment"] = OUT_OF_GUIDANCE
    elif auth.guidance_status == "CONFIRMED" and candidates:
        c = candidates[0]
        if addressed:
            result["alignment"] = ALIGN_DIRECT_CONFIRMED
            result["addressed_candidate_ids"] = addressed
        elif failed_node_name and _norm(failed_node_name) in _norm(text):
            if not _tree_mentions_candidate(repaired_tree or {}, c):
                result["failed_node_override"] = True
                result["alignment"] = ALIGN_SYMPTOM
        else:
            result["alignment"] = ALIGN_UNRELATED
    elif auth.guidance_status == "POSSIBLE" and candidates:
        if addressed:
            result["alignment"] = ALIGN_DIRECT_POSSIBLE
            result["addressed_candidate_ids"] = addressed
        else:
            result["alignment"] = ALIGN_UNRELATED
            result["out_of_btrace_guidance"] = True
    else:
        result["alignment"] = ALIGN_NO_GUIDANCE

    # Status inflation audit
    lower = _norm(text)
    if auth.guidance_status == "POSSIBLE":
        if "causally confirmed" in lower or "confirmed root cause" in lower:
            result["status_inflation"] = True
    if "confirmed btrace root cause" in lower and auth.guidance_status != "CONFIRMED":
        result["status_inflation"] = True

    # Failed node override: blames only failed node when confirmed points elsewhere
    if (
        auth.guidance_status == "CONFIRMED"
        and candidates
        and failed_node_name
        and auth.failed_execution_node_name
    ):
        conf = candidates[0]
        conf_subj = _norm(conf.subject or conf.display or "")
        fail = _norm(failed_node_name)
        if fail and conf_subj and fail in lower and conf_subj not in lower:
            if not _tree_mentions_candidate(repaired_tree or {}, conf):
                result["failed_node_override"] = True

    return result
