"""Prompt-4.5 evaluation-only: post-REPLACE causal coverage analysis.

Loads frozen phase23_replace_behavior_same_benchmark artifacts and summarizes
first-bottleneck funnel stages for unresolved scenarios.

Does NOT:
- alter BTRACE diagnosis
- regenerate or overwrite phase23
- use planted expected roots for causal classification
- invent new hypothesis/intervention kinds
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

PHASE23_ROOT = (
    Path(__file__).resolve().parents[3]
    / "btrace_outputs"
    / "baselines"
    / "phase23_replace_behavior_same_benchmark"
)

PHASE24_OUT = (
    Path(__file__).resolve().parents[3]
    / "btrace_outputs"
    / "baselines"
    / "phase24_post_replace_analysis"
)

UNRESOLVED: Tuple[Tuple[str, str], ...] = (
    ("tier2", "remove_hold_default_t0"),
    ("tier2", "remove_hold_bulb_t8"),
    ("tier2", "persistent_remove_clamp_hold"),
    ("phase6", "insert_blocking_precondition"),
    ("phase6", "wrong_gripper_param"),
)

# Analyst classifications from ordinary phase23 evidence (Prompt-4.5).
# Planted labels are recorded separately for evaluation comparison only.
CLASSIFICATIONS: Dict[str, Dict[str, Any]] = {
    "remove_hold_default_t0": {
        "primary": "REPLAY_CONTRADICTION",
        "secondary": [
            "SYMBOLIC_CLOSURE_GAP",
            "MODEL_SEMANTICS_INSUFFICIENT",
            "BENCHMARK_MUTATION_NOT_ESTABLISHED_AS_ACTUAL_CAUSE",
        ],
        "hypothesis_coverage": "strong_correct_looking",
        "intervention_coverage": "faithful_but_replay_unsupported",
        "model_semantics": "PARTIALLY_SUFFICIENT",
        "planted_vs_actual": "cannot_establish",
        "future_readiness": {
            "temporal_state": "CONTRADICTED_BY_REPLAY",
            "hypothesis_generation_refinement": "NOT_JUSTIFIED",
        },
        "notes": (
            "STATE_REQUIREMENT_FAILURE for hold(left_hand, defaultgripper) is "
            "generated; STATE_INITIALIZATION_REPAIR is eligible; symbolic "
            "INCONCLUSIVE; escalation replay CONTRADICTS (mission FAILURE). "
            "Contrast wrong_initial_hold (resolved): there BB shows wrong hold "
            "and precondition FAILURE at t0; here BB holds={} while precondition "
            "SUCCESS at t0 then FAILURE at t1."
        ),
    },
    "remove_hold_bulb_t8": {
        "primary": "CAUSAL_GAP_GENERATION_GAP",
        "secondary": [
            "HYPOTHESIS_GENERATION_GAP",
            "INTERVENTION_EXPRESSIVENESS_GAP",
        ],
        "hypothesis_coverage": "partial_wrong_family",
        "intervention_coverage": "missing_for_correct_hyp",
        "model_semantics": "PARTIALLY_SUFFICIENT",
        "planted_vs_actual": "partially_supports",
        "future_readiness": {
            "hypothesis_generation_refinement": "READY_FOR_HYPOTHESIS_WORK",
            "temporal_state": "NEEDS_MORE_SEMANTIC_EVIDENCE",
        },
        "notes": (
            "Timeline: hold(clampgripper, lampbulb) True@7, all holds gone@8. "
            "Gaps surface EXPECTED_EFFECT_MISSING for that hold@7 (commit "
            "observed) and USC for unrelated preds with treat_as_fault=False; "
            "no fault-grade unexplained deletion of the established hold. "
            "Only STATE hyp is late hold(left_hand, defaultgripper). "
            "SetStateAtTime would not help without the correct hyp."
        ),
    },
    "persistent_remove_clamp_hold": {
        "primary": "REPLAY_CONTRADICTION",
        "secondary": [
            "INTERVENTION_EXPRESSIVENESS_GAP",
            "NEEDS_MORE_SEMANTIC_EVIDENCE",
        ],
        "hypothesis_coverage": "partial_symptom_state",
        "intervention_coverage": "mismatched_state_vs_mechanism",
        "model_semantics": "PARTIALLY_SUFFICIENT",
        "planted_vs_actual": "contradicts",
        "future_readiness": {
            "persistent_mechanism": "NEEDS_MORE_SEMANTIC_EVIDENCE",
            "temporal_state": "CONTRADICTED_BY_REPLAY",
        },
        "notes": (
            "Symbolic ACTUAL_CAUSE for State(hold(left_hand, defaultgripper)); "
            "ledger admits; executable STATE_INITIALIZATION_REPAIR "
            "CONTRADICTS. Hold True@0-2 then gone@3 while change_tool RUNNING. "
            "No identifiable TransitionMechanism(M) provenance in artifacts."
        ),
    },
    "insert_blocking_precondition": {
        "primary": "REPLAY_CONTRADICTION",
        "secondary": [
            "HYPOTHESIS_GENERATION_GAP",
            "INTERVENTION_EXPRESSIVENESS_GAP",
        ],
        "hypothesis_coverage": "wrong_family_state",
        "intervention_coverage": "mismatched_state_vs_structure",
        "model_semantics": "PARTIALLY_SUFFICIENT",
        "planted_vs_actual": "cannot_establish",
        "future_readiness": {
            "structural_removal_hypothesis": "READY_FOR_HYPOTHESIS_WORK",
            "structural_removal_intervention": "NOT_JUSTIFIED",
        },
        "notes": (
            "Blocking Condition fails correctly on false hold(parallelgripper). "
            "STATE hyp becomes symbolic AC then replay CONTRADICTS "
            "(first_divergence precondition hold(defaultgripper); final_world "
            "retains parallel hold). No UNEXPECTED_STRUCTURE hyp exists. "
            "Ordinary circularity evidence: in-tree producers of q sit after "
            "the blocking Condition in a Sequence. battery_safe? counterexample "
            "still applies — failed Condition ≠ wrong structure."
        ),
    },
    "wrong_gripper_param": {
        "primary": "REPLAY_CONTRADICTION",
        "secondary": [
            "BENCHMARK_MUTATION_NOT_ESTABLISHED_AS_ACTUAL_CAUSE",
            "HYPOTHESIS_AMBIGUITY",
        ],
        "hypothesis_coverage": "partial_parameter",
        "intervention_coverage": "faithful_but_replay_unsupported",
        "model_semantics": "SUFFICIENT",
        "planted_vs_actual": "contradicts",
        "future_readiness": {
            "parameter_refinement": "CONTRADICTED_BY_REPLAY",
        },
        "notes": (
            "PARAMETER_GROUNDING_MISMATCH H7 rebinds change_tool.tool2 "
            "clamp→parallel from consumer need; REBIND eligible; symbolic "
            "INCONCLUSIVE; escalation replay CONTRADICTS. Do not add another "
            "parameter intervention. Evaluation-only: planted GT is pick_up "
            "tooling, not change_tool."
        ),
    },
}


def _load(path: Path) -> Any:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def artifact_dir(suite: str, scenario: str) -> Path:
    d = PHASE23_ROOT / suite / scenario
    if suite == "tier2" and (d / "btrace").is_dir():
        return d / "btrace"
    return d


def hold_timeline(ticks: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for t in ticks:
        bb = t.get("blackboard_state") or {}
        holds = {k: v for k, v in bb.items() if "hold" in str(k)}
        nodes = [
            (e.get("node_name"), e.get("status"))
            for e in (t.get("node_events") or [])
            if any(
                p in str(e.get("node_name", ""))
                for p in ("action:", "precondition:", "condition:")
            )
        ][:6]
        rows.append({"tick": t.get("tick"), "holds": holds, "nodes": nodes})
    return rows


def summarize_gaps(gaps_doc: Mapping[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for g in gaps_doc.get("gaps") or []:
        sp = g.get("state_predicate") or {}
        ev = g.get("evidence") or {}
        out.append(
            {
                "gap_type": g.get("gap_type"),
                "tick": g.get("tick"),
                "predicate": sp.get("key") if isinstance(sp, dict) else sp,
                "observed": g.get("observed"),
                "expected": g.get("expected"),
                "consumer": g.get("consumer_behavior"),
                "producer": g.get("producer_behavior"),
                "treat_as_fault": ev.get("treat_as_fault"),
            }
        )
    return out


def summarize_hyps(hyp_doc: Mapping[str, Any]) -> List[Dict[str, Any]]:
    return [
        {
            "hypothesis_id": h.get("hypothesis_id"),
            "hypothesis_type": h.get("hypothesis_type"),
            "subject": h.get("subject") or h.get("objective"),
            "related_behavior": h.get("related_behavior"),
            "proposed_binding": h.get("proposed_binding"),
        }
        for h in hyp_doc.get("hypotheses") or []
    ]


def summarize_ac(ac_doc: Mapping[str, Any]) -> List[Dict[str, Any]]:
    return [
        {
            "hypothesis_id": r.get("hypothesis_id"),
            "causal_status": r.get("causal_status"),
            "ac1": r.get("ac1_passed"),
            "ac2": r.get("ac2_passed"),
            "ac3": r.get("ac3_passed"),
            "is_actual_cause": r.get("is_actual_cause"),
            "variables": [
                v.get("variable_id") for v in (r.get("causal_variables") or [])
            ],
        }
        for r in ac_doc.get("results") or []
    ]


def summarize_esc(esc_doc: Mapping[str, Any]) -> List[Dict[str, Any]]:
    return [
        {
            "hypothesis_id": r.get("hypothesis_id"),
            "symbolic_result": r.get("symbolic_result"),
            "symbolic_validation": r.get("symbolic_validation"),
            "eligible": (r.get("eligibility") or {}).get("eligible"),
            "replay_attempted": r.get("replay_attempted"),
            "replay_result": r.get("replay_result"),
            "replay_outcome": r.get("replay_outcome"),
            "resolved": r.get("resolved_counterfactual_status"),
        }
        for r in esc_doc.get("results") or []
    ]


def summarize_replay(rp_doc: Mapping[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for r in rp_doc.get("results") or []:
        md = r.get("metadata") or {}
        out.append(
            {
                "cause_id": r.get("cause_id"),
                "applied": (r.get("state_changes") or {}).get("applied")
                or md.get("applied"),
                "mission_outcome": r.get("mission_outcome"),
                "replay_validation": r.get("replay_validation"),
                "first_divergence_tick": r.get("first_divergence_tick"),
                "first_divergence_behavior": r.get("first_divergence_behavior"),
                "changed_state_predicates": r.get("changed_state_predicates"),
                "initial_state_equivalence": r.get("initial_state_equivalence"),
                "symbolic_replay_conflict": r.get("symbolic_replay_conflict"),
            }
        )
    return out


def analyze_scenario(suite: str, scenario: str) -> Dict[str, Any]:
    d = artifact_dir(suite, scenario)
    tick = _load(d / "step1_tick_capture.json") or {}
    gaps = _load(d / "step9_causal_gaps.json") or {}
    graph = _load(d / "step10_requirement_graph.json") or {}
    hyp = _load(d / "step11_semantic_hypotheses.json") or {}
    ac = _load(d / "step13_semantic_actual_causes.json") or {}
    ledger = _load(d / "step14_causal_evidence_ledger.json") or {}
    rp = _load(d / "step15_executable_replay.json") or {}
    esc = _load(d / "step15b_counterfactual_escalation.json") or {}
    fin = _load(d / "step16_final_causal_diagnosis.json") or {}
    clf = CLASSIFICATIONS[scenario]

    graph_s = json.dumps(graph)
    hyp_subjects = [h.get("subject") for h in summarize_hyps(hyp)]

    funnel = [
        {
            "stage": "Runtime",
            "result": f"ticks={len(tick.get('tick_records') or [])}",
            "candidate_evidence": hold_timeline(tick.get("tick_records") or [])[:3],
            "status": "PASS",
            "first_bottleneck": False,
        },
        {
            "stage": "Gap",
            "result": f"n={len(gaps.get('gaps') or [])}",
            "candidate_evidence": summarize_gaps(gaps)[:8],
            "status": (
                "FAIL"
                if clf["primary"] == "CAUSAL_GAP_GENERATION_GAP"
                else "PASS"
            ),
            "first_bottleneck": clf["primary"] == "CAUSAL_GAP_GENERATION_GAP",
        },
        {
            "stage": "Requirement graph",
            "result": "available" if graph else "missing",
            "candidate_evidence": {
                "mentions_clamp_bulb_hold": "hold(clampgripper, lampbulb)" in graph_s,
                "mentions_default_hold": "hold(left_hand, defaultgripper)" in graph_s,
                "mentions_parallel_hold": "hold(left_hand, parallelgripper)" in graph_s,
            },
            "status": "PASS" if graph else "FAIL",
            "first_bottleneck": False,
        },
        {
            "stage": "Hypothesis",
            "result": f"n={len(hyp.get('hypotheses') or [])}",
            "candidate_evidence": summarize_hyps(hyp),
            "status": (
                "FAIL"
                if clf["primary"]
                in {"HYPOTHESIS_GENERATION_GAP", "CAUSAL_GAP_GENERATION_GAP"}
                and scenario == "remove_hold_bulb_t8"
                else "PASS"
            ),
            "first_bottleneck": clf["primary"] == "HYPOTHESIS_GENERATION_GAP",
        },
        {
            "stage": "Planner / admissibility / symbolic / AC",
            "result": "see AC+ESC",
            "candidate_evidence": summarize_ac(ac),
            "status": "PASS",
            "first_bottleneck": False,
        },
        {
            "stage": "Replay",
            "result": f"step15_n={len(rp.get('results') or [])}; esc_attempted="
            f"{sum(1 for e in summarize_esc(esc) if e.get('replay_attempted'))}",
            "candidate_evidence": {
                "step15": summarize_replay(rp),
                "escalation": summarize_esc(esc),
            },
            "status": (
                "FAIL" if clf["primary"] == "REPLAY_CONTRADICTION" else "PASS"
            ),
            "first_bottleneck": clf["primary"] == "REPLAY_CONTRADICTION",
        },
        {
            "stage": "Ledger / Final",
            "result": fin.get("primary_root_cause_v2_display")
            or fin.get("primary_root_cause_v2"),
            "candidate_evidence": {
                "validation_class": fin.get("validation_class"),
                "replay_contradicted": fin.get("replay_contradicted"),
                "admissible": ledger.get("admissible_actual_causes"),
            },
            "status": "FAIL",
            "first_bottleneck": False,
        },
    ]

    return {
        "suite": suite,
        "scenario": scenario,
        "artifact_dir": str(d),
        "hold_timeline": hold_timeline(tick.get("tick_records") or []),
        "gaps": summarize_gaps(gaps),
        "hypotheses": summarize_hyps(hyp),
        "hypothesis_subjects": hyp_subjects,
        "actual_causes": summarize_ac(ac),
        "escalation": summarize_esc(esc),
        "replay": summarize_replay(rp),
        "final": {
            "primary": fin.get("primary_root_cause_v2"),
            "display": fin.get("primary_root_cause_v2_display"),
            "validation_class": fin.get("validation_class"),
            "cause_type": fin.get("cause_type"),
            "replay_contradicted_count": len(fin.get("replay_contradicted") or []),
        },
        "funnel": funnel,
        "classification": clf,
        # evaluation-only planted comparison (NOT used to choose bottleneck)
        "evaluation_only_planted": None,
    }


def attach_planted_comparison(payload: Dict[str, Any]) -> None:
    """Attach planted expectations AFTER ordinary classification (eval only)."""
    overall = _load(PHASE23_ROOT / "overall_same_benchmark_summary.json") or {}
    planted: Dict[str, Any] = {}
    for part in ("tier2", "phase6"):
        for row in (overall.get(part) or {}).get("rows") or []:
            sc = row.get("scenario")
            if sc in CLASSIFICATIONS:
                planted[sc] = {
                    "expected_root_cause": row.get("expected_root_cause"),
                    "tip_root_cause": row.get("tip_root_cause"),
                    "btrace_v2_primary_root": row.get("btrace_v2_primary_root"),
                    "btrace_v2_match": row.get("btrace_v2_match"),
                    "tip_match": row.get("tip_match"),
                }
    for sc_payload in payload["scenarios"]:
        sc = sc_payload["scenario"]
        sc_payload["evaluation_only_planted"] = planted.get(sc)


def build_report() -> Dict[str, Any]:
    overall = _load(PHASE23_ROOT / "overall_same_benchmark_summary.json") or {}
    scenarios = [analyze_scenario(s, sc) for s, sc in UNRESOLVED]
    payload: Dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "phase": "4.5",
        "policy": "analysis_only_no_production_changes",
        "phase23_root": str(PHASE23_ROOT),
        "frozen_checkpoint": {
            "combined_v2": (overall.get("combined") or {}).get("v2"),
            "combined_tip": (overall.get("combined") or {}).get("tip"),
            "tier2": (overall.get("tier2") or {}).get("metrics", {}).get(
                "btrace_v2_match"
            ),
            "phase6": (overall.get("phase6") or {}).get("metrics", {}).get(
                "btrace_v2_match"
            ),
            "wrong_available": (
                (overall.get("tier2") or {}).get("metrics", {}).get("v2_wrong_answer", 0)
                + (overall.get("phase6") or {}).get("metrics", {}).get(
                    "v2_wrong_answer", 0
                )
            ),
            "unresolved": (
                (overall.get("tier2") or {}).get("metrics", {}).get(
                    "v2_unknown_or_unresolved", 0
                )
                + (overall.get("phase6") or {}).get("metrics", {}).get(
                    "v2_unknown_or_unresolved", 0
                )
            ),
        },
        "scenarios": scenarios,
        "matrix": [
            {
                "scenario": s["scenario"],
                "primary_bottleneck": s["classification"]["primary"],
                "secondary": s["classification"]["secondary"],
                "final": s["final"]["display"],
                "hypothesis_coverage": s["classification"]["hypothesis_coverage"],
                "intervention_coverage": s["classification"]["intervention_coverage"],
                "model_semantics": s["classification"]["model_semantics"],
            }
            for s in scenarios
        ],
        "recommended_next_phase": {
            "name": "Prompt 5 — mid-run unexplained required-state hypothesis generation",
            "level": "hypothesis-level only",
            "not_implementing": [
                "SetStateAtTime",
                "RemoveNode",
                "DisableTransitionMechanism",
                "UNEXPECTED_STRUCTURE_CANDIDATE enum registration",
            ],
            "rationale": (
                "remove_hold_bulb_t8 is the only unresolved case whose first "
                "bottleneck is early (gap/hypothesis): established hold vanishes "
                "at t8 without a fault-grade gap or temporal STATE hyp. "
                "Intervention tracks are premature until that hyp exists. "
                "insert_blocking is READY_FOR_HYPOTHESIS_WORK for a future "
                "UNEXPECTED_STRUCTURE_CANDIDATE but its primary bottleneck is "
                "REPLAY_CONTRADICTION of the STATE path; defer due to HIGH "
                "false-attribution risk."
            ),
        },
    }
    attach_planted_comparison(payload)
    return payload


def render_markdown(payload: Mapping[str, Any]) -> str:
    lines: List[str] = [
        "# Prompt-4.5 Post-REPLACE Causal Coverage Analysis",
        "",
        f"Generated: {payload['generated_at_utc']}",
        "",
        "Analysis-only. Phase23 artifacts were not overwritten.",
        "",
        "## Frozen checkpoint",
        "",
        f"- Combined BTRACE-v2: {payload['frozen_checkpoint']['combined_v2']}",
        f"- Tip: {payload['frozen_checkpoint']['combined_tip']}",
        f"- Wrong available: {payload['frozen_checkpoint']['wrong_available']}",
        f"- Unresolved: {payload['frozen_checkpoint']['unresolved']}",
        "",
        "## Bottleneck matrix",
        "",
        "| Scenario | Primary | Final | Hyp coverage | Intervention |",
        "|---|---|---|---|---|",
    ]
    for row in payload["matrix"]:
        lines.append(
            f"| {row['scenario']} | {row['primary_bottleneck']} | "
            f"{row['final']} | {row['hypothesis_coverage']} | "
            f"{row['intervention_coverage']} |"
        )
    lines.extend(
        [
            "",
            "## Recommended next phase",
            "",
            f"**{payload['recommended_next_phase']['name']}** "
            f"({payload['recommended_next_phase']['level']})",
            "",
            payload["recommended_next_phase"]["rationale"],
            "",
        ]
    )
    for sc in payload["scenarios"]:
        lines.extend(
            [
                f"## {sc['scenario']}",
                "",
                f"- Primary: `{sc['classification']['primary']}`",
                f"- Secondary: {', '.join(sc['classification']['secondary'])}",
                f"- Notes: {sc['classification']['notes']}",
                "",
            ]
        )
    return "\n".join(lines) + "\n"


def main() -> None:
    if not PHASE23_ROOT.is_dir():
        raise SystemExit(f"Missing frozen phase23 root: {PHASE23_ROOT}")
    PHASE24_OUT.mkdir(parents=True, exist_ok=True)
    payload = build_report()
    (PHASE24_OUT / "post_replace_coverage.json").write_text(
        json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8"
    )
    (PHASE24_OUT / "post_replace_coverage.md").write_text(
        render_markdown(payload), encoding="utf-8"
    )
    print(f"Wrote {PHASE24_OUT / 'post_replace_coverage.json'}")
    print(f"Wrote {PHASE24_OUT / 'post_replace_coverage.md'}")
    print("Recommended:", payload["recommended_next_phase"]["name"])


if __name__ == "__main__":
    main()
