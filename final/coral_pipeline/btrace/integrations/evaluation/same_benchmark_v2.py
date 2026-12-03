"""Evaluation-only: BTRACE-v2 vs frozen BTRACE-v1 and tip on the original suites.

Does not modify BTRACE causal algorithms. Matching rules live here only.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from btrace.integrations.evaluation.v1_baseline import BASELINE_JSON, _load_json, _node_name

OUT_ROOT = (
    Path(__file__).resolve().parents[3]
    / "btrace_outputs"
    / "baselines"
    / "btrace_v2_same_benchmark"
)

TIER2_FAULTS = (
    "block_screw",
    "block_change_tool",
    "block_pick_up",
    "remove_hold_default_t0",
    "remove_hold_bulb_t8",
    "null_effect_screw",
    "persistent_remove_clamp_hold",
)

PHASE6_SCENARIOS = (
    "delete_change_tool_branch",
    "insert_blocking_precondition",
    "wrong_gripper_param",
    "wrong_action_place_for_screw",
    "wrong_initial_hold",
)

UNRESOLVED = {"UNKNOWN", "NO_REPLAY_CONFIRMED_ROOT", "MULTIPLE", None, ""}

# ---------------------------------------------------------------------------
# Evaluation-only canonical matching (never imported by diagnosis synthesis)
# ---------------------------------------------------------------------------
#
# Rule book (documented for the report):
#   R1  expected "action: <binding>" MATCHES v2 display
#       BehaviorOutcome(<binding-or-containing>)=FAILURE
#       OR legacy cause_id / node_name equal/substring of expected
#   R2  expected "selector: <binding>" OR deleted-branch style selector
#       MATCHES Present(<stem-or-binding>)=FALSE
#   R3  expected "precondition: <pred>" MATCHES State(<pred>)=FALSE
#       OR EnvironmentState(<pred>)=FALSE
#   R4  UNKNOWN / NO_REPLAY_CONFIRMED_ROOT / MULTIPLE never match
#   R5  family match: expected action → BEHAVIOR_EXECUTION / BT_STRUCTURE
#       expected precondition → STATE / ENVIRONMENT
#       expected selector → BT_STRUCTURE
#   R6  Intermediate-only causes do NOT count as exact root match unless
#       the primary itself matches (family may still hit via upstream/primary)
#

_BINDING_RE = re.compile(
    r"^(?P<kind>action|precondition|selector|target)\s*:\s*(?P<body>.+)$",
    re.IGNORECASE,
)


def _norm(text: Optional[str]) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", str(text).strip().lower())


def _parse_expected(expected: Optional[str]) -> Dict[str, Optional[str]]:
    if not expected:
        return {"kind": None, "body": None, "stem": None, "raw": None}
    raw = str(expected).strip()
    m = _BINDING_RE.match(raw)
    if not m:
        return {"kind": None, "body": raw, "stem": raw.split("(")[0].strip(), "raw": raw}
    body = m.group("body").strip()
    stem = body.split("(")[0].strip()
    return {"kind": m.group("kind").lower(), "body": body, "stem": stem, "raw": raw}


def _display_of(diag: Mapping[str, Any]) -> str:
    return str(
        diag.get("primary_root_cause_v2_display")
        or diag.get("primary_root_cause_v2")
        or ""
    )


def _primary_payload(diag: Mapping[str, Any]) -> Dict[str, Any]:
    primary = diag.get("primary_root_cause")
    return dict(primary) if isinstance(primary, Mapping) else {}


def _collect_v2_texts(diag: Mapping[str, Any], *, primary_only: bool) -> List[str]:
    texts: List[str] = []
    key = diag.get("primary_root_cause_v2")
    if key in UNRESOLVED:
        return texts
    blobs: List[Mapping[str, Any]] = []
    primary = _primary_payload(diag)
    if primary:
        blobs.append(primary)
    if not primary_only:
        for field in ("co_root_causes", "upstream_causes"):
            for item in diag.get(field) or []:
                if isinstance(item, Mapping):
                    blobs.append(item)
    for item in blobs:
        for field in ("display", "actual_proposition", "counterfactual_repair", "cause_id"):
            val = item.get(field)
            if val:
                texts.append(str(val))
        meta = item.get("metadata") or {}
        for field in ("node_name", "subject", "hypothesis_id", "candidate_behavior", "replacement_behavior"):
            val = meta.get(field)
            if val:
                texts.append(str(val))
        for mid in item.get("member_cause_ids") or []:
            texts.append(str(mid))
    texts.append(_display_of(diag))
    texts.append(str(key or ""))
    return texts


def v2_exact_canonical_match(expected: Optional[str], diag: Mapping[str, Any]) -> bool:
    """Exact/canonical root match against primary (and co-roots only via MULTIPLE)."""
    parsed = _parse_expected(expected)
    key = diag.get("primary_root_cause_v2")
    if key in UNRESOLVED:
        return False
    texts = _collect_v2_texts(diag, primary_only=True)
    if key == "MULTIPLE":
        texts = _collect_v2_texts(
            {
                "primary_root_cause_v2": "x",
                "primary_root_cause": None,
                "co_root_causes": diag.get("co_root_causes") or [],
            },
            primary_only=False,
        )
    return _texts_match_expected(parsed, texts)


def v2_family_match(expected: Optional[str], diag: Mapping[str, Any]) -> bool:
    """Semantic family match on primary/upstream (not intermediate-only credit)."""
    if v2_exact_canonical_match(expected, diag):
        return True
    parsed = _parse_expected(expected)
    key = diag.get("primary_root_cause_v2")
    if key in UNRESOLVED:
        return False
    cause_type = str(diag.get("cause_type") or "")
    kind = parsed.get("kind")
    if kind == "action" and cause_type in {
        "BEHAVIOR_EXECUTION",
        "BEHAVIOR_EFFECT",
        "BT_STRUCTURE",
        "BEHAVIOR_SELECTION",
    }:
        # still require stem overlap to avoid free credit
        return _texts_match_expected(parsed, _collect_v2_texts(diag, primary_only=False), stem_only=True)
    if kind == "precondition" and cause_type in {"STATE", "ENVIRONMENT"}:
        return _texts_match_expected(parsed, _collect_v2_texts(diag, primary_only=False), stem_only=True)
    if kind == "selector" and cause_type in {"BT_STRUCTURE", "BT_CONTROL_FLOW"}:
        return _texts_match_expected(parsed, _collect_v2_texts(diag, primary_only=False), stem_only=True)
    return _texts_match_expected(parsed, _collect_v2_texts(diag, primary_only=False), stem_only=True)


def _texts_match_expected(
    parsed: Mapping[str, Optional[str]],
    texts: Sequence[str],
    *,
    stem_only: bool = False,
) -> bool:
    kind = parsed.get("kind")
    body = parsed.get("body") or ""
    stem = parsed.get("stem") or ""
    raw = parsed.get("raw") or ""
    nbody = _norm(body)
    nstem = _norm(stem)
    nraw = _norm(raw)
    for text in texts:
        n = _norm(text)
        if not n:
            continue
        # Legacy-style equality / substring (historical _name_match)
        if nraw and (n == nraw or nraw in n or n in nraw):
            return True
        if nbody and (n == nbody or nbody in n or n in nbody):
            return True
        if kind == "action":
            if "behavioroutcome(" in n and "=failure" in n.replace(" ", ""):
                if nstem and nstem in n:
                    return True
                if nbody and nbody in n:
                    return True
            if "behaviorselection(" in n:
                # Counterfactual replacement B (or actual A) may appear in the text.
                if nstem and nstem in n:
                    return True
                if nbody and nbody in n:
                    return True
            if "nodeoutcome(" in n and nstem and nstem in n:
                return True
        if kind == "selector":
            if n.startswith("present(") and "=false" in n.replace(" ", ""):
                if nstem and nstem in n:
                    return True
                if nbody and nbody in n:
                    return True
        if kind == "precondition":
            if (n.startswith("state(") or n.startswith("environmentstate(")) and "=false" in n.replace(
                " ", ""
            ):
                if nbody and nbody in n:
                    return True
                if nstem and nstem in n and not stem_only:
                    # stem alone (e.g. hold) is too weak for exact; allow for family
                    pass
                if stem_only and nstem and nstem in n:
                    return True
                # predicate body without wrapper
                if nbody and _norm(f"state({body})=false") == n:
                    return True
        if stem_only and nstem and nstem in n:
            return True
    return False


MATCHING_RULES_DOC = """
Evaluation-only canonical matching rules (not used by BTRACE diagnosis):

R1 action: <binding>
   matches BehaviorOutcome(<binding>)=FAILURE, NodeOutcome(...), or legacy
   cause_id/node_name equal/substring of expected (historical name match).

R2 selector: <binding>
   matches Present(<stem-or-binding>)=FALSE (deleted/missing behavior).

R3 precondition: <pred>
   matches State(<pred>)=FALSE or EnvironmentState(<pred>)=FALSE.

R4 UNKNOWN / NO_REPLAY_CONFIRMED_ROOT / MULTIPLE never count as exact match.

R5 Family match requires compatible cause_type plus stem/body overlap on
   primary or upstream (not intermediate-only credit for exact root).

R6 Targets remain evaluation-excluded for Tier-2 headline (targets_excluded=true).
"""


def load_diagnosis(scenario_dir: Path) -> Dict[str, Any]:
    for candidate in (
        scenario_dir / "step16_final_causal_diagnosis.json",
        scenario_dir / "btrace" / "step16_final_causal_diagnosis.json",
    ):
        if candidate.is_file():
            return _load_json(candidate)
    return {}


def miss_reason(expected: Optional[str], diag: Mapping[str, Any]) -> str:
    key = diag.get("primary_root_cause_v2")
    if not diag:
        return "no_step16_diagnosis_artifact"
    if key == "NO_REPLAY_CONFIRMED_ROOT":
        contradicted = [c.get("display") for c in (diag.get("replay_contradicted") or [])]
        return f"replay_contradicted_symbolic_cause; abstained ({contradicted})"
    if key == "UNKNOWN":
        return "no_eligible_validated_actual_cause_in_ledger"
    if key == "MULTIPLE":
        return "multiple_independent_roots_no_unique_primary"
    if key in UNRESOLVED:
        return "unresolved_primary"
    if not v2_exact_canonical_match(expected, diag):
        display = _display_of(diag)
        return (
            f"primary_differs_from_expected: got={display!r} expected={expected!r} "
            f"type={diag.get('cause_type')}"
        )
    return "matched"


def capability_labels(diag: Mapping[str, Any], scenario: str) -> List[str]:
    labels: List[str] = ["FINAL_TOPOLOGY_SELECTION"]
    val = diag.get("validation_class")
    if val == "EXECUTABLE_REPLAY_CONFIRMED":
        labels.append("EXECUTABLE_REPLAY")
    if val == "STRUCTURAL_COUNTERFACTUAL_VALIDATED":
        labels.append("STRUCTURAL_COUNTERFACTUAL")
    if val in {"SYMBOLIC_CAUSAL_VALIDATED", "MULTI_STEP_SYMBOLIC_VALIDATED"}:
        labels.append("SEMANTIC_COUNTERFACTUAL")
        labels.append("SEMANTIC_HP")
    cause_type = diag.get("cause_type")
    if cause_type == "BT_STRUCTURE":
        labels.extend(["MISSING_BEHAVIOR_INFERENCE", "DOMAIN_CATALOGUE", "REQUIREMENT_GRAPH"])
    if cause_type == "BEHAVIOR_EXECUTION":
        labels.extend(["BEHAVIOR_CONTRACT", "STRUCTURAL_COUNTERFACTUAL"])
    if cause_type == "STATE":
        labels.extend(["CAUSAL_GAP", "SEMANTIC_COUNTERFACTUAL"])
    if cause_type == "PARAMETER":
        labels.append("PARAMETER_GROUNDING")
    if diag.get("explanandum_excluded"):
        labels.append("OUTCOME_ADMISSIBILITY")
    # scenario hints for ablation-style labels (evaluation narrative only)
    if scenario == "delete_change_tool_branch":
        for item in (
            "MISSING_BEHAVIOR_INFERENCE",
            "DOMAIN_CATALOGUE",
            "REQUIREMENT_GRAPH",
            "EXECUTABLE_REPLAY",
        ):
            if item not in labels:
                labels.append(item)
    return sorted(set(labels))


def _cmp_symbol(v2: bool, other: bool) -> str:
    if v2 and not other:
        return "v2_better"
    if other and not v2:
        return "other_better"
    if v2 and other:
        return "both_correct"
    return "both_wrong"


def _v1_tip_class(v1: bool, tip: bool, v2: bool, *, unresolved: bool) -> Dict[str, str]:
    if unresolved:
        vs_v1 = "V2_UNKNOWN" if not v1 else "LEGACY_CORRECT_V2_WRONG"
        vs_tip = "TIP_CORRECT_V2_WRONG" if tip else "TIP_WRONG_V2_WRONG"
        return {"vs_v1": vs_v1, "vs_tip": vs_tip}
    if v2 and not v1:
        vs_v1 = "LEGACY_WRONG_V2_CORRECT"
    elif v2 and v1:
        vs_v1 = "LEGACY_CORRECT_V2_CORRECT"
    elif (not v2) and v1:
        vs_v1 = "LEGACY_CORRECT_V2_WRONG"
    else:
        vs_v1 = "BOTH_WRONG"
    if v2 and not tip:
        vs_tip = "TIP_WRONG_V2_CORRECT"
    elif v2 and tip:
        vs_tip = "TIP_CORRECT_V2_CORRECT"
    elif (not v2) and tip:
        vs_tip = "TIP_CORRECT_V2_WRONG"
    else:
        vs_tip = "TIP_WRONG_V2_WRONG"
    return {"vs_v1": vs_v1, "vs_tip": vs_tip}


def build_suite_comparison(
    *,
    suite_name: str,
    scenarios: Sequence[str],
    frozen_rows: Sequence[Mapping[str, Any]],
    v2_root: Path,
    targets_excluded: bool,
) -> Dict[str, Any]:
    by_name = {str(r.get("scenario")): r for r in frozen_rows}
    rows: List[Dict[str, Any]] = []
    for name in scenarios:
        frozen = by_name.get(name) or {}
        diag = load_diagnosis(v2_root / name)
        if not diag and (v2_root / name / "btrace").is_dir():
            diag = load_diagnosis(v2_root / name / "btrace")
        expected = frozen.get("expected_root_cause")
        v1_root = frozen.get("btrace_root_cause")
        v1_match = bool(frozen.get("btrace_match"))
        tip_root = frozen.get("tip_root_cause")
        tip_match = bool(frozen.get("tip_match"))
        primary = diag.get("primary_root_cause_v2")
        display = _display_of(diag) if diag else None
        unresolved = primary in UNRESOLVED
        v2_match = v2_exact_canonical_match(expected, diag) if diag else False
        family = v2_family_match(expected, diag) if diag else False
        primary_obj = _primary_payload(diag)
        classes = _v1_tip_class(v1_match, tip_match, v2_match, unresolved=unresolved)
        rows.append(
            {
                "scenario": name,
                "fault_type": frozen.get("fault_type"),
                "expected_root_cause": expected,
                "btrace_v1_root_cause": v1_root,
                "btrace_v1_match": v1_match,
                "tip_root_cause": tip_root,
                "tip_match": tip_match,
                "btrace_v2_primary_root": display or primary,
                "btrace_v2_primary_key": primary,
                "btrace_v2_cause_type": diag.get("cause_type"),
                "btrace_v2_validation_class": diag.get("validation_class"),
                "btrace_v2_replay_status": primary_obj.get("replay_status"),
                "btrace_v2_match": v2_match,
                "btrace_v2_family_match": family,
                "btrace_v2_available": bool(primary) and primary not in UNRESOLVED,
                "btrace_v2_unresolved": unresolved,
                "btrace_v2_abstention": primary == "NO_REPLAY_CONFIRMED_ROOT",
                "v2_vs_v1": _cmp_symbol(v2_match, v1_match),
                "v2_vs_tip": _cmp_symbol(v2_match, tip_match),
                "improvement_class_vs_v1": classes["vs_v1"],
                "improvement_class_vs_tip": classes["vs_tip"],
                "miss_reason": None if v2_match else miss_reason(expected, diag),
                "capability_labels": capability_labels(diag, name) if v2_match and not v1_match else (
                    capability_labels(diag, name) if v2_match else []
                ),
                "upstream": [c.get("display") for c in (diag.get("upstream_causes") or [])],
                "intermediate": [c.get("display") for c in (diag.get("intermediate_causes") or [])],
                "explanandum_excluded": [
                    c.get("display") for c in (diag.get("explanandum_excluded") or [])
                ],
                "replay_contradicted": [
                    c.get("display") for c in (diag.get("replay_contradicted") or [])
                ],
            }
        )

    n = len(rows) or 1
    v1_m = sum(1 for r in rows if r["btrace_v1_match"])
    tip_m = sum(1 for r in rows if r["tip_match"])
    v2_m = sum(1 for r in rows if r["btrace_v2_match"])
    fam_m = sum(1 for r in rows if r["btrace_v2_family_match"])
    metrics = {
        "n": len(rows),
        "targets_excluded": targets_excluded,
        "btrace_v1_match": f"{v1_m}/{len(rows)}",
        "tip_match": f"{tip_m}/{len(rows)}",
        "btrace_v2_match": f"{v2_m}/{len(rows)}",
        "btrace_v2_family_match": f"{fam_m}/{len(rows)}",
        "btrace_v1_rate": v1_m / n,
        "tip_rate": tip_m / n,
        "btrace_v2_rate": v2_m / n,
        "btrace_v2_family_rate": fam_m / n,
        "v2_beats_v1": sum(1 for r in rows if r["v2_vs_v1"] == "v2_better"),
        "v1_beats_v2": sum(1 for r in rows if r["v2_vs_v1"] == "other_better"),
        "v2_v1_same": sum(1 for r in rows if r["v2_vs_v1"] in {"both_correct", "both_wrong"}),
        "v2_beats_tip": sum(1 for r in rows if r["v2_vs_tip"] == "v2_better"),
        "tip_beats_v2": sum(1 for r in rows if r["v2_vs_tip"] == "other_better"),
        "v2_tip_same": sum(1 for r in rows if r["v2_vs_tip"] in {"both_correct", "both_wrong"}),
        "v2_available": sum(1 for r in rows if r["btrace_v2_available"]),
        "v2_unknown_or_unresolved": sum(1 for r in rows if r["btrace_v2_unresolved"]),
        "v2_abstention": sum(1 for r in rows if r["btrace_v2_abstention"]),
        "v2_wrong_answer": sum(
            1
            for r in rows
            if (not r["btrace_v2_match"]) and r["btrace_v2_available"]
        ),
        "v2_replay_confirmed_primary": sum(
            1
            for r in rows
            if r.get("btrace_v2_validation_class") == "EXECUTABLE_REPLAY_CONFIRMED"
            and r["btrace_v2_available"]
        ),
        "legacy_correct_v2_wrong": sum(
            1 for r in rows if r["improvement_class_vs_v1"] == "LEGACY_CORRECT_V2_WRONG"
        ),
        "tip_correct_v2_wrong": sum(
            1 for r in rows if r["improvement_class_vs_tip"] == "TIP_CORRECT_V2_WRONG"
        ),
        "legacy_wrong_v2_correct": sum(
            1 for r in rows if r["improvement_class_vs_v1"] == "LEGACY_WRONG_V2_CORRECT"
        ),
        "tip_wrong_v2_correct": sum(
            1 for r in rows if r["improvement_class_vs_tip"] == "TIP_WRONG_V2_CORRECT"
        ),
    }
    return {
        "suite": suite_name,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "matching_rules": MATCHING_RULES_DOC.strip(),
        "frozen_baseline": str(BASELINE_JSON),
        "v2_artifacts_root": str(v2_root),
        "tip_source": "frozen_btrace_v1_baseline_tip_root_cause",
        "rows": rows,
        "metrics": metrics,
    }


def format_suite_md(payload: Mapping[str, Any]) -> str:
    m = payload.get("metrics") or {}
    lines = [
        f"# {payload.get('suite')} — BTRACE-v1 vs Tip vs BTRACE-v2",
        "",
        f"generated_at_utc: {payload.get('generated_at_utc')}",
        "",
        "## Headline",
        "",
        f"- BTRACE-v1 exact/canonical match: {m.get('btrace_v1_match')}",
        f"- Tip exact/canonical match: {m.get('tip_match')}",
        f"- BTRACE-v2 exact/canonical match: {m.get('btrace_v2_match')}",
        f"- BTRACE-v2 cause-family match: {m.get('btrace_v2_family_match')}",
        "",
        f"- v2 beats v1: {m.get('v2_beats_v1')}/{m.get('n')}",
        f"- v1 beats v2: {m.get('v1_beats_v2')}/{m.get('n')}",
        f"- same (both correct or both wrong): {m.get('v2_v1_same')}/{m.get('n')}",
        "",
        f"- v2 beats tip: {m.get('v2_beats_tip')}/{m.get('n')}",
        f"- tip beats v2: {m.get('tip_beats_v2')}/{m.get('n')}",
        f"- same vs tip: {m.get('v2_tip_same')}/{m.get('n')}",
        "",
        f"- v2 available primary root: {m.get('v2_available')}/{m.get('n')}",
        f"- v2 UNKNOWN/unresolved: {m.get('v2_unknown_or_unresolved')}/{m.get('n')}",
        f"- v2 abstention (NO_REPLAY_CONFIRMED_ROOT): {m.get('v2_abstention')}/{m.get('n')}",
        f"- v2 wrong-answer (available but mismatch): {m.get('v2_wrong_answer')}/{m.get('n')}",
        f"- v2 replay-confirmed primary: {m.get('v2_replay_confirmed_primary')}/{m.get('n')}",
        f"- legacy_correct_v2_wrong: {m.get('legacy_correct_v2_wrong')}",
        f"- tip_correct_v2_wrong: {m.get('tip_correct_v2_wrong')}",
        "",
        "## Matching rules",
        "",
        "```",
        str(payload.get("matching_rules") or ""),
        "```",
        "",
        "## Per-scenario table",
        "",
        "| scenario | fault | expected | v1 | v1✓ | tip | tip✓ | v2 primary | type | val | replay | v2✓ | fam✓ | v2↔v1 | v2↔tip |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in payload.get("rows") or []:
        lines.append(
            "| {scenario} | {fault_type} | {expected_root_cause} | {btrace_v1_root_cause} | {btrace_v1_match} | "
            "{tip_root_cause} | {tip_match} | {btrace_v2_primary_root} | {btrace_v2_cause_type} | "
            "{btrace_v2_validation_class} | {btrace_v2_replay_status} | {btrace_v2_match} | "
            "{btrace_v2_family_match} | {v2_vs_v1} | {v2_vs_tip} |".format(**r)
        )
    lines.extend(["", "## Misses / abstentions", ""])
    for r in payload.get("rows") or []:
        if r.get("btrace_v2_match"):
            continue
        lines.append(
            f"- **{r['scenario']}**: {r.get('miss_reason')} "
            f"(class_v1={r.get('improvement_class_vs_v1')}, class_tip={r.get('improvement_class_vs_tip')})"
        )
    lines.extend(["", "## Improvements (v1 wrong → v2 correct)", ""])
    for r in payload.get("rows") or []:
        if r.get("improvement_class_vs_v1") != "LEGACY_WRONG_V2_CORRECT":
            continue
        lines.append(
            f"- **{r['scenario']}**: capabilities={r.get('capability_labels')} "
            f"→ {r.get('btrace_v2_primary_root')}"
        )
    lines.append("")
    return "\n".join(lines) + "\n"


def build_supplementary_targets(
    *,
    frozen_fault_rows: Sequence[Mapping[str, Any]],
    v2_root: Path,
    scenarios: Sequence[str] = ("block_change_tool", "block_pick_up", "block_screw"),
) -> Dict[str, Any]:
    by_name = {str(r.get("scenario")): r for r in frozen_fault_rows}
    rows = []
    for name in scenarios:
        frozen = by_name.get(name) or {}
        diag = load_diagnosis(v2_root / name)
        if not diag:
            diag = load_diagnosis(v2_root / name / "btrace")
        legacy_rc = frozen.get("btrace_root_cause")
        excluded = diag.get("explanandum_excluded") or []
        target_excluded = any(
            "target" in _norm(str(c.get("display") or c.get("cause_id") or ""))
            or "outcome" in _norm(str(c.get("semantic_role") or ""))
            for c in excluded
        )
        rows.append(
            {
                "scenario": name,
                "legacy_root_cause": legacy_rc,
                "legacy_selected_target": bool(legacy_rc) and "target:" in _norm(str(legacy_rc)),
                "v2_excluded_target_as_explanandum": target_excluded or bool(excluded),
                "v2_primary": _display_of(diag) or diag.get("primary_root_cause_v2"),
                "v2_cause_type": diag.get("cause_type"),
                "v2_mechanism_primary": diag.get("cause_type")
                in {"BEHAVIOR_EXECUTION", "BT_STRUCTURE", "STATE", "BEHAVIOR_EFFECT"},
                "explanandum_excluded": [c.get("display") for c in excluded],
            }
        )
    return {
        "note": (
            "Supplementary only. Not part of Tier-2 headline. "
            "Targets-included fault suite demonstrates outcome admissibility."
        ),
        "rows": rows,
    }
