"""Phase-16 vs Phase-15/14: recovery table + safety metrics (evaluation-only)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from btrace.integrations.evaluation.causal_coverage import ANALYZE_SCENARIOS
from btrace.integrations.evaluation.same_benchmark_v2 import (
    OUT_ROOT as PHASE14_ROOT,
    PHASE6_SCENARIOS,
    TIER2_FAULTS,
)
from btrace.integrations.evaluation.v1_baseline import _load_json

PHASE16_ROOT = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase16_same_benchmark"
)
PHASE16_VS_PHASE15_JSON = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase16_vs_phase15.json"
)
PHASE16_VS_PHASE15_MD = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase16_vs_phase15.md"
)

_PHASE15_CLASS = {
    "block_pick_up": "COUNTERFACTUAL_CONTINUATION_GAP",
    "remove_hold_default_t0": "STATE_CAUSAL_VALIDATION_GAP",
    "remove_hold_bulb_t8": "CANDIDATE_GENERATION_GAP",
    "null_effect_screw": "EFFECT_TO_CONTROL_GAP",
    "persistent_remove_clamp_hold": "CANDIDATE_GENERATION_GAP",
    "insert_blocking_precondition": "STRUCTURAL_INTERVENTION_MISMATCH",
    "wrong_gripper_param": "PARAMETER_CAUSAL_VALIDATION_GAP",
    "wrong_action_place_for_screw": "STRUCTURAL_REPLACEMENT_GAP",
}


def _dir(suite: str, scenario: str, root: Path) -> Path:
    if suite == "tier2":
        nested = root / "tier2" / scenario / "btrace"
        return nested if nested.is_dir() else root / "tier2" / scenario
    return root / "phase6" / scenario


def _load_step(directory: Path, name: str) -> Dict[str, Any]:
    path = directory / name
    if not path.is_file():
        return {}
    return _load_json(path)


def _primary(directory: Path) -> Dict[str, Any]:
    diag = _load_step(directory, "step16_final_causal_diagnosis.json")
    primary = diag.get("primary_root_cause_v2")
    unresolved = primary in {"UNKNOWN", "NO_REPLAY_CONFIRMED_ROOT", "MULTIPLE", None, ""}
    return {
        "primary": primary,
        "display": diag.get("primary_root_cause_v2_display"),
        "validation_class": diag.get("validation_class"),
        "cause_type": diag.get("cause_type"),
        "available": bool(primary) and not unresolved,
        "unresolved": unresolved,
    }


def _match_flag(suite: str, scenario: str, root: Path, frozen_rows: List[Mapping[str, Any]]) -> bool:
    from btrace.integrations.evaluation.same_benchmark_v2 import build_suite_comparison

    scenarios = (scenario,)
    cmp_ = build_suite_comparison(
        suite_name=suite,
        scenarios=scenarios,
        frozen_rows=frozen_rows,
        v2_root=root / ("tier2" if suite == "tier2" else "phase6"),
        targets_excluded=True,
    )
    rows = cmp_.get("rows") or []
    if not rows:
        return False
    return bool(rows[0].get("btrace_v2_match"))


def _escalation_summary(directory: Path) -> Dict[str, Any]:
    payload = _load_step(directory, "step15b_counterfactual_escalation.json")
    results = payload.get("results") or []
    return {
        "available": bool(payload.get("analysis_available")),
        "metrics": payload.get("metrics") or {},
        "resolved_success": [
            r.get("hypothesis_id")
            for r in results
            if r.get("resolved_counterfactual_status") == "RESOLVED_SUCCESS_BY_REPLAY"
        ],
        "not_eligible_reasons": sorted(
            {
                r.get("eligibility", {}).get("reason") or ""
                for r in results
                if r.get("resolved_counterfactual_status") == "NOT_ELIGIBLE"
            }
            - {""}
        ),
    }


def _replay_summary(directory: Path) -> Dict[str, Any]:
    payload = _load_step(directory, "step15_executable_replay.json")
    results = payload.get("results") or []
    return {
        "confirms": sum(1 for r in results if r.get("replay_validation") == "CONFIRMS_SYMBOLIC_CAUSE"),
        "contradicts": sum(
            1 for r in results if r.get("replay_validation") == "CONTRADICTS_SYMBOLIC_CAUSE"
        ),
    }


def _actual_causes(directory: Path) -> List[Dict[str, Any]]:
    payload = _load_step(directory, "step13_semantic_actual_causes.json")
    out = []
    for r in payload.get("results") or []:
        if not r.get("is_actual_cause"):
            continue
        out.append(
            {
                "hypothesis_id": r.get("hypothesis_id"),
                "hypothesis_type": r.get("hypothesis_type"),
                "evidence_method": r.get("evidence_method"),
                "eligibility": r.get("eligibility"),
            }
        )
    return out


def build_phase16_comparison(
    *,
    phase16_root: Path = PHASE16_ROOT,
    phase14_root: Path = PHASE14_ROOT,
    frozen_baseline: Optional[Path] = None,
) -> Dict[str, Any]:
    from btrace.integrations.evaluation.v1_baseline import BASELINE_JSON

    frozen = _load_json(frozen_baseline or BASELINE_JSON)
    suites = frozen.get("suites") or {}
    tier2_frozen = (suites.get("tier2") or {}).get("rows") or []
    phase6_frozen = (suites.get("phase6") or {}).get("rows") or []

    recovery: List[Dict[str, Any]] = []
    safety = {
        "primary_available_p14": 0,
        "primary_available_p16": 0,
        "correct_primary_p14": 0,
        "correct_primary_p16": 0,
        "wrong_primary_p14": 0,
        "wrong_primary_p16": 0,
        "unknown_p14": 0,
        "unknown_p16": 0,
        "replay_resolved_causes": 0,
        "replay_contradictions_preserved": 0,
    }

    for suite, scenario in ANALYZE_SCENARIOS:
        d14 = _dir(suite, scenario, phase14_root)
        d16 = _dir(suite, scenario, phase16_root)
        p14 = _primary(d14)
        p16 = _primary(d16)
        esc = _escalation_summary(d16)
        rep14 = _replay_summary(d14)
        rep16 = _replay_summary(d16)
        causes16 = _actual_causes(d16)
        frozen_rows = tier2_frozen if suite == "tier2" else phase6_frozen
        match14 = _match_flag(suite, scenario, phase14_root, frozen_rows)
        match16 = _match_flag(suite, scenario, phase16_root, frozen_rows)

        if p14["available"]:
            safety["primary_available_p14"] += 1
        else:
            safety["unknown_p14"] += 1
        if p16["available"]:
            safety["primary_available_p16"] += 1
        else:
            safety["unknown_p16"] += 1
        if match14:
            safety["correct_primary_p14"] += 1
        elif p14["available"]:
            safety["wrong_primary_p14"] += 1
        if match16:
            safety["correct_primary_p16"] += 1
        elif p16["available"]:
            safety["wrong_primary_p16"] += 1

        replay_resolved = [
            c
            for c in causes16
            if c.get("evidence_method") == "EXECUTABLE_REPLAY_RESOLVED_UNKNOWN"
            or str(c.get("eligibility") or "").startswith("eligible_replay_resolved")
        ]
        safety["replay_resolved_causes"] += len(replay_resolved)
        if rep14["contradicts"] and rep16["contradicts"] >= rep14["contradicts"]:
            safety["replay_contradictions_preserved"] += 1

        recovery.append(
            {
                "suite": suite,
                "scenario": scenario,
                "phase15_failure_class": _PHASE15_CLASS.get(scenario, "N/A_OR_CONTROL"),
                "phase14_primary": p14.get("display") or p14.get("primary"),
                "phase16_primary": p16.get("display") or p16.get("primary"),
                "match_phase14": match14,
                "match_phase16": match16,
                "escalation_eligible_any": bool(esc["metrics"].get("escalation_eligible")),
                "escalation_resolved_success": esc["resolved_success"],
                "not_eligible_reasons": esc["not_eligible_reasons"],
                "replay_resolved_causes": replay_resolved,
                "replay_contradicts_p14": rep14["contradicts"],
                "replay_contradicts_p16": rep16["contradicts"],
                "changed": (p14.get("primary") != p16.get("primary")) or bool(replay_resolved),
            }
        )

    from btrace.integrations.evaluation.same_benchmark_v2 import build_suite_comparison

    tier2 = build_suite_comparison(
        suite_name="tier2",
        scenarios=TIER2_FAULTS,
        frozen_rows=tier2_frozen,
        v2_root=phase16_root / "tier2",
        targets_excluded=True,
    )
    phase6 = build_suite_comparison(
        suite_name="phase6",
        scenarios=PHASE6_SCENARIOS,
        frozen_rows=phase6_frozen,
        v2_root=phase16_root / "phase6",
        targets_excluded=True,
    )

    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "phase14_headline": {"tier2": "2/7", "phase6": "2/5", "combined": "4/12"},
        "phase16_headline": {
            "tier2": tier2["metrics"]["btrace_v2_match"],
            "phase6": phase6["metrics"]["btrace_v2_match"],
            "v1_tier2": tier2["metrics"]["btrace_v1_match"],
            "tip_tier2": tier2["metrics"]["tip_match"],
            "v1_phase6": phase6["metrics"]["btrace_v1_match"],
            "tip_phase6": phase6["metrics"]["tip_match"],
        },
        "safety": safety,
        "recovery_table": recovery,
        "changed_scenarios": [r["scenario"] for r in recovery if r.get("changed")],
    }


def write_phase16_vs_phase15(payload: Mapping[str, Any], out_json: Path, out_md: Path) -> None:
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    h = payload.get("phase16_headline") or {}
    s = payload.get("safety") or {}
    lines = [
        "# Phase-16 vs Phase-15 / Phase-14",
        "",
        f"generated_at_utc: {payload.get('generated_at_utc')}",
        "",
        "## Headline",
        "",
        f"- Tier-2: v1={h.get('v1_tier2')} tip={h.get('tip_tier2')} Phase14=2/7 Phase16={h.get('tier2')}",
        f"- Phase-6: v1={h.get('v1_phase6')} tip={h.get('tip_phase6')} Phase14=2/5 Phase16={h.get('phase6')}",
        "",
        "## Safety",
        "",
        f"- primary available: Phase14={s.get('primary_available_p14')} → Phase16={s.get('primary_available_p16')}",
        f"- correct primary: Phase14={s.get('correct_primary_p14')} → Phase16={s.get('correct_primary_p16')}",
        f"- wrong primary: Phase14={s.get('wrong_primary_p14')} → Phase16={s.get('wrong_primary_p16')}",
        f"- UNKNOWN: Phase14={s.get('unknown_p14')} → Phase16={s.get('unknown_p16')}",
        f"- replay-resolved causes: {s.get('replay_resolved_causes')}",
        f"- replay contradictions preserved (scenarios): {s.get('replay_contradictions_preserved')}",
        "",
        "## Recovery table (previous misses / controls)",
        "",
        "| scenario | Phase15 class | match P14 | match P16 | escalation success | notes |",
        "|---|---|---|---|---|---|",
    ]
    for row in payload.get("recovery_table") or []:
        lines.append(
            f"| {row.get('scenario')} | {row.get('phase15_failure_class')} | "
            f"{row.get('match_phase14')} | {row.get('match_phase16')} | "
            f"{row.get('escalation_resolved_success')} | "
            f"{';'.join(row.get('not_eligible_reasons') or []) or '-'} |"
        )
    lines.append("")
    lines.append(f"Changed scenarios: {payload.get('changed_scenarios')}")
    lines.append("")
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
