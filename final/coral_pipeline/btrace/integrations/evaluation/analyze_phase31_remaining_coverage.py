#!/usr/bin/env python3
"""Prompt-8.5: post-structural coverage analysis (evaluation-only).

Loads frozen phase31 artifacts + inspects fault-injector source semantics.
Does NOT modify diagnosis, run repairs, or rewrite frozen benchmarks.
"""

from __future__ import annotations

import inspect
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

_CORAL = Path(__file__).resolve().parents[3]
_REPO = _CORAL.parent
if str(_CORAL) not in sys.path:
    sys.path.insert(0, str(_CORAL))

PHASE31 = (
    _CORAL
    / "btrace_outputs"
    / "baselines"
    / "phase31_remove_node_same_benchmark"
)
OUT = (
    _CORAL
    / "btrace_outputs"
    / "baselines"
    / "phase32_post_structural_coverage_analysis"
)

UNRESOLVED = (
    "remove_hold_default_t0",
    "remove_hold_bulb_t8",
    "persistent_remove_clamp_hold",
    "wrong_gripper_param",
)

ALL_SCENARIOS = [
    ("tier2", "block_screw"),
    ("tier2", "block_change_tool"),
    ("tier2", "block_pick_up"),
    ("tier2", "remove_hold_default_t0"),
    ("tier2", "remove_hold_bulb_t8"),
    ("tier2", "null_effect_screw"),
    ("tier2", "persistent_remove_clamp_hold"),
    ("phase6", "delete_change_tool_branch"),
    ("phase6", "insert_blocking_precondition"),
    ("phase6", "wrong_gripper_param"),
    ("phase6", "wrong_action_place_for_screw"),
    ("phase6", "wrong_initial_hold"),
]


def _load(path: Path) -> Optional[Any]:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _art(suite: str, scenario: str) -> Path:
    base = PHASE31 / suite / scenario
    nested = base / "btrace"
    return nested if nested.is_dir() else base


def _write(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")


def inspect_remove_predicate_injector() -> Dict[str, Any]:
    """Evaluation-only: document RemovePredicateFault vs PersistentRemoval order.

    Prompt-9: LEGACY default retains historical wipe; CORRECTED is opt-in.
    This inspector characterizes the LEGACY defect (Track A semantics).
    """
    from btrace.integrations.kios import symbolic_runner as sr

    helper = inspect.getsource(sr.apply_remove_predicate_fault)
    run_src = inspect.getsource(sr.run_kios_skeleton)
    legacy_idx = helper.find("LEGACY")
    legacy_block = helper[legacy_idx:] if legacy_idx >= 0 else helper
    buggy = (
        legacy_block.find("clear_world()") >= 0
        and legacy_block.find("clear_world()") < legacy_block.find("get_world_to_json()")
    )
    persistent_ok = (
        "state = world.get_world_to_json()\n"
        "            for fault in persistent:\n"
        "                state = remove_predicate_from_world(state, fault.key)"
    )
    return {
        "RemovePredicateFault": {
            "declared_mutation": "delete single predicate key after at_tick",
            "source_order": "LEGACY: clear_world() THEN get_world_to_json() THEN remove_predicate",
            "actual_effect": "TOTAL_WORLD_WIPE (objects/relations emptied before remove)",
            "matches_declared": False,
            "fidelity": "BROADER_THAN_DECLARED",
            "buggy_pattern_present_in_source": buggy,
            "default_fidelity": sr.DEFAULT_PREDICATE_REMOVAL_FIDELITY,
            "corrected_mode_available": True,
        },
        "PersistentRemovalFault": {
            "declared_mutation": "delete single predicate key after every tick",
            "source_order": "get_world_to_json() THEN remove_predicate THEN clear+reload",
            "actual_effect": "SINGLE_KEY_DELETE_PER_TICK",
            "matches_declared": True,
            "fidelity": "FAITHFUL_TO_DECLARED_MUTATION",
            "correct_pattern_present_in_source": persistent_ok in run_src,
        },
        "note": "Injector internals are evaluation-only; not production causal evidence.",
    }


def _phase16_for(ac_row: Dict[str, Any]) -> Dict[str, Any]:
    cf = ac_row.get("counterfactual_result") or {}
    if not isinstance(cf, dict):
        return {}
    return dict(cf.get("phase16_escalation") or {})


def summarize_scenario(suite: str, scenario: str) -> Dict[str, Any]:
    d = _art(suite, scenario)
    hyps = _load(d / "step11_semantic_hypotheses.json") or {}
    cf = _load(d / "step12_semantic_counterfactuals.json") or {}
    ac = _load(d / "step13_semantic_actual_causes.json") or {}
    ledger = _load(d / "step14_causal_evidence_ledger.json") or {}
    replay = _load(d / "step15_executable_replay.json") or {}
    esc = _load(d / "step15b_counterfactual_escalation.json") or {}
    final = _load(d / "step16_final_causal_diagnosis.json") or {}
    gaps = _load(d / "step9_causal_gaps.json") or {}
    ticks = _load(d / "step1_tick_capture.json") or {}

    hyp_list = hyps.get("hypotheses") or []
    hyp_types = dict(Counter(h.get("hypothesis_type") for h in hyp_list))
    gap_types = dict(
        Counter(
            g.get("gap_type") or g.get("type") or "?"
            for g in (gaps.get("gaps") or gaps.get("causal_gaps") or [])
        )
    )

    key_ac = []
    for row in ac.get("results") or []:
        p16 = _phase16_for(row)
        key_ac.append(
            {
                "id": row.get("hypothesis_id"),
                "type": row.get("hypothesis_type"),
                "ac1": row.get("ac1_passed"),
                "ac2": row.get("ac2_passed"),
                "ac3": row.get("ac3_passed"),
                "is_actual_cause": row.get("is_actual_cause"),
                "eligibility": row.get("eligibility"),
                "symbolic_validation": (row.get("counterfactual_result") or {}).get(
                    "counterfactual_validation"
                )
                if isinstance(row.get("counterfactual_result"), dict)
                else None,
                "phase16_resolved": p16.get("resolved_counterfactual_status"),
                "phase16_ac2_evidence": p16.get("ac2_evidence"),
                "phase16_intervention": p16.get("intervention_kind"),
                "phase16_replay_outcome": p16.get("replay_outcome"),
            }
        )

    replay_rows = []
    for e in replay.get("results") or []:
        meta = e.get("metadata") or {}
        intervention = meta.get("intervention") or {}
        replay_rows.append(
            {
                "cause_id": e.get("cause_id"),
                "kind": intervention.get("kind"),
                "applied": e.get("intervention_applied"),
                "mission": e.get("mission_outcome"),
                "validation": e.get("replay_validation"),
                "conflict": e.get("symbolic_replay_conflict"),
                "first_divergence_tick": e.get("first_divergence_tick"),
                "first_divergence_behavior": e.get("first_divergence_behavior"),
                "initial_state_equivalence": e.get("initial_state_equivalence"),
            }
        )

    esc_rows = []
    for r in esc.get("results") or []:
        elig = r.get("eligibility") or {}
        esc_rows.append(
            {
                "id": r.get("hypothesis_id"),
                "kind": r.get("intervention_kind"),
                "eligible": elig.get("eligible") if isinstance(elig, dict) else elig,
                "attempted": r.get("replay_attempted"),
                "resolved": r.get("resolved_counterfactual_status"),
                "ac2_evidence": r.get("ac2_evidence"),
                "replay_outcome": r.get("replay_outcome")
                or ((r.get("metadata") or {}).get("replay") or {}).get("mission_outcome"),
            }
        )

    ledger_rows = []
    for e in ledger.get("entries") or []:
        if e.get("actual_cause") or e.get("symbolic_replay_conflict") or e.get(
            "replay_validation"
        ):
            ledger_rows.append(
                {
                    "cause_id": e.get("cause_id"),
                    "role": e.get("semantic_role"),
                    "actual_cause": e.get("actual_cause"),
                    "replay_validation": e.get("replay_validation"),
                    "conflict": e.get("symbolic_replay_conflict"),
                }
            )

    # primary intervention family from hyps
    family_map = {
        "BEHAVIOR_EXECUTION_FAILURE": "REMOVE_EXECUTION_FAULT",
        "BEHAVIOR_EFFECT_FAILURE": "REMOVE_EFFECT_FAULT",
        "STATE_REQUIREMENT_FAILURE": "STATE_INITIALIZATION_REPAIR",
        "MISSING_BEHAVIOR_CANDIDATE": "INSERT_BEHAVIOR",
        "PARAMETER_GROUNDING_MISMATCH": "REBIND_PARAMETER",
        "BEHAVIOR_SUBSTITUTION_CANDIDATE": "REPLACE_BEHAVIOR",
        "MID_RUN_STATE_LOSS": "ENSURE_STATE_BEFORE_BEHAVIOR",
        "UNEXPECTED_STRUCTURE_CANDIDATE": "REMOVE_NODE",
    }
    primary_hyps = [
        h
        for h in hyp_list
        if h.get("hypothesis_type") in family_map
    ]

    return {
        "suite": suite,
        "scenario": scenario,
        "artifact_dir": str(d),
        "tick_count": ticks.get("tick_records_count")
        or len(ticks.get("tick_records") or []),
        "gap_types": gap_types,
        "hyp_types": hyp_types,
        "primary_hypothesis_families": [
            {
                "id": h.get("hypothesis_id"),
                "type": h.get("hypothesis_type"),
                "subject": h.get("subject"),
                "related_requirement": h.get("related_requirement"),
                "related_behavior": h.get("related_behavior"),
            }
            for h in primary_hyps
        ],
        "ac_rows": key_ac,
        "replay_rows": replay_rows,
        "escalation_rows": esc_rows,
        "ledger_rows": ledger_rows,
        "final_display": final.get("primary_root_cause_v2_display")
        or final.get("primary_root_cause_v2"),
        "final_type": final.get("cause_type"),
        "final_validation": final.get("validation_class"),
        "cf_prevents": sum(
            1
            for r in (cf.get("results") or [])
            if r.get("counterfactual_validation") == "PREVENTS_FAILURE"
        ),
        "cf_inconclusive": sum(
            1
            for r in (cf.get("results") or [])
            if r.get("counterfactual_validation") == "INCONCLUSIVE"
        ),
    }


def classify_unresolved(summaries: List[Dict[str, Any]], injector: Dict[str, Any]) -> List[Dict[str, Any]]:
    by_name = {s["scenario"]: s for s in summaries}
    out = []

    # remove_hold_default_t0
    s = by_name["remove_hold_default_t0"]
    state_esc = [
        e
        for e in s["escalation_rows"]
        if e.get("kind") == "STATE_INITIALIZATION_REPAIR" and e.get("attempted")
    ]
    out.append(
        {
            "scenario": "remove_hold_default_t0",
            "primary_bottleneck": "REPLAY_CONTRADICTION",
            "secondary": "BENCHMARK_INJECTOR_ARTIFACT",
            "intervention_faithful": "FAITHFUL",
            "replay_result": "FAILURE / AC2 VIOLATED_REPLAY (STATE_INITIALIZATION_REPAIR)",
            "unknown_quality": "HEALTHY_UNKNOWN",
            "injector_fidelity": injector["RemovePredicateFault"]["fidelity"],
            "btrace_vs_benchmark": "BOTH",
            "notes": (
                "STATE hyp + STATE_INIT applied; RemovePredicateFault at t0 clears entire "
                "world before remove_predicate (total wipe), so single-state repair cannot "
                "negate the executed fault. No MID_RUN hyp (Prompt-5). Prompt-8 unchanged."
            ),
            "state_escalations": state_esc,
        }
    )

    # bulb
    s = by_name["remove_hold_bulb_t8"]
    mid = [e for e in s["escalation_rows"] if e.get("kind") == "ENSURE_STATE_BEFORE_BEHAVIOR"]
    out.append(
        {
            "scenario": "remove_hold_bulb_t8",
            "primary_bottleneck": "REPLAY_CONTRADICTION",
            "secondary": "BENCHMARK_INJECTOR_ARTIFACT",
            "intervention_faithful": "FAITHFUL",
            "replay_result": "FAILURE ×2 ENSURE (Prompt-6.5: anchor gap + re-corruption)",
            "unknown_quality": "HEALTHY_UNKNOWN",
            "injector_fidelity": injector["RemovePredicateFault"]["fidelity"],
            "btrace_vs_benchmark": "BOTH",
            "notes": (
                "Temporal track exhausted (Prompt-6/6.5). Same RemovePredicateFault wipe at "
                "t8. Prompt-8 adds no new ordinary evidence. Leave UNKNOWN."
            ),
            "ensure_escalations": mid,
        }
    )

    # persistent
    s = by_name["persistent_remove_clamp_hold"]
    mid_hyps = s["hyp_types"].get("MID_RUN_STATE_LOSS", 0)
    out.append(
        {
            "scenario": "persistent_remove_clamp_hold",
            "primary_bottleneck": "REPLAY_CONTRADICTION",
            "secondary": "MODEL_SEMANTICS_INSUFFICIENT",
            "intervention_faithful": "FAITHFUL",
            "replay_result": "STATE_INIT CONTRADICTS (recurring single-key delete)",
            "unknown_quality": "HEALTHY_UNKNOWN",
            "injector_fidelity": injector["PersistentRemovalFault"]["fidelity"],
            "btrace_vs_benchmark": "BTRACE_CAUSAL_LIMITATION",
            "notes": (
                f"MID_RUN hyps={mid_hyps}. PersistentRemoval deletes clamp hold every tick "
                "(faithful). One-time STATE repair cannot hold. No ordinary runtime event "
                "identifies mechanism M; mechanism intervention NOT_JUSTIFIED."
            ),
            "mechanism_readiness": "NOT_JUSTIFIED",
        }
    )

    # wrong_gripper
    s = by_name["wrong_gripper_param"]
    param = [e for e in s["escalation_rows"] if e.get("kind") == "REBIND_PARAMETER"]
    out.append(
        {
            "scenario": "wrong_gripper_param",
            "primary_bottleneck": "REPLAY_CONTRADICTION",
            "secondary": "HYPOTHESIS_AMBIGUITY",
            "intervention_faithful": "FAITHFUL",
            "replay_result": "REBIND + STATE_INIT both VIOLATED_REPLAY",
            "unknown_quality": "HEALTHY_UNKNOWN",
            "injector_fidelity": "FAITHFUL_TO_DECLARED_MUTATION",
            "btrace_vs_benchmark": "BTRACE_CAUSAL_LIMITATION",
            "notes": (
                "Planted mutation: substitute_param clamp→parallel under pick_up subtree only "
                "(faithful). PARAMETER hyp rebinds change_tool tool2, not pick_up; REBIND is "
                "faithful to that hyp but does not reverse the tree mutation → AC2 fail. "
                "No REBIND_IMPLEMENTATION_GAP; CURRENT_REBIND_FAITHFUL_BUT_CONTRADICTED."
            ),
            "parameter_escalations": param,
            "parameter_track_verdict": "CURRENT_REBIND_FAITHFUL_BUT_CONTRADICTED",
        }
    )
    return out


def capability_matrix(summaries: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows = []
    for s in summaries:
        # pick dominant validated family if any
        finals = s.get("final_display")
        replay_ok = any(
            r.get("validation") == "CONFIRMS_SYMBOLIC_CAUSE" for r in s["replay_rows"]
        )
        contradicted = any(
            r.get("validation") == "CONTRADICTS_SYMBOLIC_CAUSE" or r.get("conflict")
            for r in s["replay_rows"]
        ) or any(
            e.get("ac2_evidence") == "VIOLATED_REPLAY" for e in s["escalation_rows"]
        )
        families = sorted(
            {
                h["type"]
                for h in s["primary_hypothesis_families"]
                if h.get("type")
            }
        )
        rows.append(
            {
                "scenario": s["scenario"],
                "suite": s["suite"],
                "hyp_families": families,
                "final": finals,
                "final_validation": s.get("final_validation"),
                "replay_confirmed_primary": replay_ok
                or (s.get("final_validation") == "EXECUTABLE_REPLAY_CONFIRMED"),
                "has_replay_contradiction": contradicted,
                "unresolved": finals
                in {None, "UNKNOWN", "NO_REPLAY_CONFIRMED_ROOT", "MULTIPLE", ""},
            }
        )
    return rows


def complexity_table() -> List[Dict[str, Any]]:
    return [
        {
            "capability": "REPLACE_BEHAVIOR (Prompt-3/4)",
            "hyps_on_suite": 1,
            "actual_causes": 1,
            "benchmark_gain": "+1 (wrong_action_place_for_screw)",
            "wrong_attribution_change": 0,
        },
        {
            "capability": "ENSURE_STATE_BEFORE_BEHAVIOR (Prompt-5/6)",
            "hyps_on_suite": 2,
            "actual_causes": 0,
            "benchmark_gain": 0,
            "wrong_attribution_change": 0,
            "note": "2 faithful replays, both AC2 violated (Prompt-6.5)",
        },
        {
            "capability": "REMOVE_NODE (Prompt-7/8)",
            "hyps_on_suite": 1,
            "actual_causes": 1,
            "benchmark_gain": "+1 (insert_blocking_precondition; 7→8/12)",
            "wrong_attribution_change": 0,
        },
    ]


def build_report() -> Dict[str, Any]:
    injector = inspect_remove_predicate_injector()
    summaries = [summarize_scenario(suite, name) for suite, name in ALL_SCENARIOS]
    unresolved = classify_unresolved(summaries, injector)
    matrix = capability_matrix(summaries)
    overall = _load(PHASE31 / "overall_same_benchmark_summary.json") or {}
    t2 = _load(PHASE31 / "tier2_v1_tip_v2_comparison.json") or {}
    p6 = _load(PHASE31 / "phase6_v1_tip_v2_comparison.json") or {}

    healthy = sum(1 for u in unresolved if u["unknown_quality"] == "HEALTHY_UNKNOWN")
    architectural = sum(
        1 for u in unresolved if u["unknown_quality"] == "ARCHITECTURAL_UNKNOWN"
    )
    injector_affected = sum(
        1
        for u in unresolved
        if u["injector_fidelity"] == "BROADER_THAN_DECLARED"
        or "BENCHMARK_INJECTOR" in str(u.get("secondary"))
    )

    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "phase": "PROMPT_8_5_POST_STRUCTURAL_COVERAGE_ANALYSIS",
        "production_causal_changes": False,
        "phase31_root": str(PHASE31),
        "phase31_scores": {
            "combined_v2": (overall.get("combined") or {}).get("v2"),
            "tier2_v2": (t2.get("metrics") or {}).get("btrace_v2_match"),
            "phase6_v2": (p6.get("metrics") or {}).get("btrace_v2_match"),
            "wrong_available": (t2.get("metrics") or {}).get("v2_wrong_answer", 0)
            + (p6.get("metrics") or {}).get("v2_wrong_answer", 0),
            "unresolved": 4,
        },
        "injector_audit": injector,
        "scenario_summaries": summaries,
        "unresolved_classifications": unresolved,
        "capability_matrix": matrix,
        "complexity_vs_coverage": complexity_table(),
        "unknown_quality_counts": {
            "healthy_UNKNOWN": healthy,
            "architectural_UNKNOWN": architectural,
            "injector_affected": injector_affected,
        },
        "recommendation": {
            "next_single_phase": "BENCHMARK FIDELITY AUDIT",
            "architecture_completion": "CURRENT_ARCHITECTURE_SUFFICIENT_FOR_AVAILABLE_EVIDENCE",
            "benchmark_fidelity": "BENCHMARK_FIDELITY_MATERIALLY_AFFECTS_UNRESOLVED_CASES",
            "rationale": (
                "All 4 unresolved are HEALTHY_UNKNOWN after faithful intervention tests. "
                "2/4 (remove_hold_*) are materially distorted by RemovePredicateFault total "
                "wipe. Fix/evaluate benchmark fidelity before any new BTRACE operator. "
                "Temporal/parameter/mechanism tracks lack evidence-supported architectural gaps."
            ),
        },
        "deferred_tracks": {
            "temporal_expansion": "REJECTED — Prompt-6.5 exhausted; 0 actual causes; wipe artifact",
            "parameter_expansion": "REJECTED — REBIND faithful but contradicted; no impl gap",
            "persistent_mechanism": "REJECTED — no ordinary mechanism identity; NOT_JUSTIFIED",
            "multi_repair_or_hp_extension": "REJECTED — out of scientific policy",
        },
    }


def render_md(report: Dict[str, Any]) -> str:
    lines = [
        "# Prompt-8.5 — Post-Structural Coverage Analysis",
        "",
        "Evaluation-only. phase31 frozen. No production causal changes.",
        "",
        "## Scores (frozen Prompt-8)",
        f"- Combined v2: {report['phase31_scores']['combined_v2']}",
        f"- Tier-2 / Phase-6: {report['phase31_scores']['tier2_v2']} / {report['phase31_scores']['phase6_v2']}",
        f"- Wrong available: {report['phase31_scores']['wrong_available']}",
        f"- Unresolved: {report['phase31_scores']['unresolved']}",
        "",
        "## Remaining-four bottleneck table",
        "",
        "| Scenario | Primary | Secondary | Faithful? | Replay | Unknown | Injector |",
        "|---|---|---|---|---|---|---|",
    ]
    for u in report["unresolved_classifications"]:
        lines.append(
            f"| {u['scenario']} | {u['primary_bottleneck']} | {u['secondary']} | "
            f"{u['intervention_faithful']} | {u['replay_result']} | {u['unknown_quality']} | "
            f"{u['injector_fidelity']} |"
        )
    lines += [
        "",
        "## Injector fidelity",
        "",
        f"- RemovePredicateFault: **{report['injector_audit']['RemovePredicateFault']['fidelity']}** "
        f"({report['injector_audit']['RemovePredicateFault']['actual_effect']})",
        f"- PersistentRemovalFault: **{report['injector_audit']['PersistentRemovalFault']['fidelity']}**",
        "",
        "## Recommendation",
        "",
        f"- Next phase: **{report['recommendation']['next_single_phase']}**",
        f"- Architecture: {report['recommendation']['architecture_completion']}",
        f"- Benchmark fidelity: {report['recommendation']['benchmark_fidelity']}",
        "",
        report["recommendation"]["rationale"],
        "",
        "See `post_structural_coverage_analysis.json` and `PROMPT85_FULL_REPORT.md`.",
        "",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    report = build_report()
    OUT.mkdir(parents=True, exist_ok=True)
    _write(OUT / "post_structural_coverage_analysis.json", report)
    _write(OUT / "post_structural_coverage_analysis.md", render_md(report))
    _write(OUT / "injector_fidelity_audit.json", report["injector_audit"])
    _write(OUT / "unresolved_classifications.json", report["unresolved_classifications"])
    _write(OUT / "capability_matrix.json", report["capability_matrix"])
    print(f"wrote {OUT}")
    print("NEXT:", report["recommendation"]["next_single_phase"])
    print(
        "healthy/architectural/injector_affected:",
        report["unknown_quality_counts"],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
