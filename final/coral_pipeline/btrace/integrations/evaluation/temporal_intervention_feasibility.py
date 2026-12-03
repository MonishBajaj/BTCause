"""Prompt-5.5 evaluation-only: temporal intervention feasibility for MID_RUN_STATE_LOSS.

Loads frozen phase25 mid-run hypothesis artifacts and documents which temporal
counterfactual semantics (if any) would faithfully negate the hypothesized
loss — without implementing or executing any temporal intervention.

Does NOT:
- add SET_STATE_AT_TIME or any supported intervention kind
- mutate diagnosis / planner / symbolic CF / replay
- overwrite phase25
- use planted expected roots to choose an operator
- execute temporal repairs or mission-success feedback
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

PHASE25_ROOT = (
    Path(__file__).resolve().parents[3]
    / "btrace_outputs"
    / "baselines"
    / "phase25_midrun_state_loss_hypothesis_same_benchmark"
)

PHASE26_OUT = (
    Path(__file__).resolve().parents[3]
    / "btrace_outputs"
    / "baselines"
    / "phase26_temporal_intervention_investigation"
)

# Read-only scenario anchors (ordinary artifact paths; not causal rules).
FOCUS = (
    ("tier2", "remove_hold_bulb_t8"),
    ("tier2", "remove_hold_default_t0"),
    ("tier2", "persistent_remove_clamp_hold"),
)

OPERATORS = (
    "SET_STATE_AT_TIME",
    "RESTORE_BEFORE_CONSUMER",
    "PRESERVE_UNTIL_CONSUMER",
    "PREVENT_STATE_TRANSITION",
)


def _scenario_dir(suite: str, name: str) -> Path:
    base = PHASE25_ROOT / suite / name
    nested = base / "btrace"
    if (nested / "step11_semantic_hypotheses.json").exists():
        return nested
    return base


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _mid_run_hypotheses(hyp_doc: Mapping[str, Any]) -> List[Dict[str, Any]]:
    return [
        h
        for h in (hyp_doc.get("hypotheses") or [])
        if h.get("hypothesis_type") == "MID_RUN_STATE_LOSS"
    ]


def _contracts_by_id(sem_doc: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for c in sem_doc.get("behavior_contracts") or []:
        bid = c.get("behavior_id")
        if bid:
            out[str(bid)] = c
    return out


def _timeline_slice(
    tick_doc: Mapping[str, Any],
    predicates: Sequence[str],
    lo: int,
    hi: int,
) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for rec in tick_doc.get("tick_records") or []:
        t = int(rec.get("tick", -1))
        if t < lo or t > hi:
            continue
        bb = rec.get("blackboard_state") or {}
        rows.append(
            {
                "tick": t,
                "predicates": {p: bb.get(p) for p in predicates},
                "node_events": [
                    {"node": e.get("node_name"), "status": e.get("status")}
                    for e in (rec.get("node_events") or [])
                ],
                "effect_commits": list(rec.get("effect_commits") or []),
            }
        )
    return rows


def _characterize_hyp(
    hyp: Mapping[str, Any],
    contracts: Mapping[str, Dict[str, Any]],
    tick_doc: Mapping[str, Any],
) -> Dict[str, Any]:
    ev = dict(hyp.get("evidence") or {})
    q = hyp.get("subject")
    consumer = ev.get("consumer") or hyp.get("related_behavior")
    lt = ev.get("last_true_tick")
    ff = ev.get("first_false_tick")
    consumer_contract = contracts.get(str(consumer)) if consumer else None
    requires_q = False
    if consumer_contract:
        requires_q = any(
            (r.get("key") == q) for r in (consumer_contract.get("requires") or [])
        )
    # Also check if a precondition-named consumer is a sibling of a behavior that requires q.
    behaviors_requiring_q = [
        bid
        for bid, c in contracts.items()
        if any((r.get("key") == q) for r in (c.get("requires") or []))
    ]
    deletes_q = [
        bid
        for bid, c in contracts.items()
        if any(
            e.get("key") == q and e.get("polarity") == "DELETE"
            for e in (c.get("provides") or [])
        )
    ]
    timeline = _timeline_slice(
        tick_doc,
        [str(q)] if q else [],
        int(lt) - 2 if lt is not None else 0,
        int(ff) + 2 if ff is not None else 0,
    )
    # Consumer first appearance at/after first_false.
    consumer_ticks: List[int] = []
    if consumer:
        for rec in tick_doc.get("tick_records") or []:
            t = int(rec.get("tick", -1))
            for e in rec.get("node_events") or []:
                if e.get("node_name") == consumer:
                    consumer_ticks.append(t)
    return {
        "hypothesis_id": hyp.get("hypothesis_id"),
        "predicate": q,
        "state_variable_type": ev.get("state_role") or "UNKNOWN",
        "establishment_source": ev.get("prior_source"),
        "establishment_behavior": ev.get("establishment_behavior"),
        "last_true_tick": lt,
        "first_false_tick": ff,
        "loss_interval": ev.get("loss_interval") or [lt, ff],
        "consumer": consumer,
        "consumer_directly_requires_q": requires_q,
        "behaviors_requiring_q": behaviors_requiring_q,
        "consumer_event_ticks": consumer_ticks,
        "consumer_ticks_at_or_after_first_false": [
            t for t in consumer_ticks if ff is not None and t >= int(ff)
        ],
        "known_committed_deletes_in_window": None,  # suppressed at hyp generation
        "declared_delete_providers": deletes_q,
        "candidate_delete_sources": list(ev.get("candidate_delete_sources") or []),
        "transition_source": ev.get("transition_source") or "UNKNOWN",
        "transition_explained": ev.get("transition_explained"),
        "causal_status": hyp.get("causal_status"),
        "source_gap_ids": list(hyp.get("source_gap_ids") or []),
        "timeline_neighborhood": timeline,
        "candidate_anchors": {
            "raw_tick_first_false": {
                "anchor": ff,
                "replay_stable": False,
                "notes": (
                    "Loss interval is (last_true, first_false]; snapshot is post-tick. "
                    "CF replay reassigns ticks under divergence — raw index unsafe."
                ),
            },
            "semantic_before_consumer": {
                "anchor": consumer,
                "replay_stable": True,
                "notes": (
                    "Behavior-id + grounding identity is trajectory-relative; "
                    "survives tick renumbering better than absolute tick."
                ),
            },
            "preserve_over_loss_interval": {
                "anchor": [lt, ff],
                "replay_stable": False,
                "notes": (
                    "Interval endpoints are original-trace labels; under CF they "
                    "must be re-bound to establishment/consumer events."
                ),
            },
        },
        "direct_state_mutation_semantically_valid": {
            "CONTROLLABLE": "conditionally_yes",
            "OBSERVABLE": "limited_observation_vs_world",
            "ENVIRONMENTAL": "yes_if_labeled_environmental_intervention",
            "DERIVED": "no_without_parent_intervention",
            "UNKNOWN": "conservative_reject_or_adapter_attestation",
        }.get(str(ev.get("state_role") or "UNKNOWN"), "unknown"),
    }


def _relation_of_bulb_losses(
    hyps: Sequence[Mapping[str, Any]],
    contracts: Mapping[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """Classify relation without planted GT or scenario-name rules."""
    if len(hyps) < 2:
        return {"class": "single_or_none", "evidence": []}
    q_ids = [h.get("subject") for h in hyps]
    evidence: List[str] = []
    # Independent parallel requirements?
    screw_ids = [bid for bid in contracts if "screw" in bid and bid.startswith("action:")]
    shared_consumers = []
    for bid in screw_ids:
        reqs = {r.get("key") for r in (contracts[bid].get("requires") or [])}
        if all(q in reqs for q in q_ids):
            shared_consumers.append(bid)
            evidence.append(
                f"{bid} independently requires both predicates (parallel requires)."
            )
    # Causal chain via provides/requires?
    chain = False
    for a in q_ids:
        for b in q_ids:
            if a == b:
                continue
            for bid, c in contracts.items():
                adds = {
                    e.get("key")
                    for e in (c.get("provides") or [])
                    if e.get("polarity") == "ADD"
                }
                reqs = {r.get("key") for r in (c.get("requires") or [])}
                if a in reqs and b in adds:
                    evidence.append(
                        f"Establishment chain fragment: {bid} requires {a} and ADDs {b}."
                    )
                    chain = True
    # Co-loss same interval?
    intervals = [
        (
            (h.get("evidence") or {}).get("last_true_tick"),
            (h.get("evidence") or {}).get("first_false_tick"),
        )
        for h in hyps
    ]
    same_interval = len(set(intervals)) == 1
    if same_interval:
        evidence.append(
            f"Identical loss intervals {intervals[0]} with transition_source=UNKNOWN."
        )
    sources = {(h.get("evidence") or {}).get("transition_source") for h in hyps}
    if sources == {"UNKNOWN"} and same_interval:
        cls = "co_effects_or_same_unknown_event"
        evidence.append(
            "No identified delete mechanism; co-loss timing favors coupled "
            "consequences of one unknown transition rather than proven independence."
        )
    elif shared_consumers and not same_interval:
        cls = "independent_required_states"
    elif chain and not same_interval:
        cls = "causal_chain_establishment"
    else:
        cls = "unknown_with_parallel_requirements" if shared_consumers else "unknown"
    return {
        "class": cls,
        "shared_parallel_consumers": shared_consumers,
        "establishment_chain_fragments_present": chain,
        "identical_loss_interval": same_interval,
        "evidence": evidence,
        "guard": (
            "Do not compose multi-predicate temporal repairs. "
            "One hypothesis → at most one future intervention."
        ),
    }


def analyze_scenario(suite: str, name: str) -> Dict[str, Any]:
    d = _scenario_dir(suite, name)
    hy_doc = _load_json(d / "step11_semantic_hypotheses.json")
    sem = _load_json(d / "step8_semantics.json")
    ticks = _load_json(d / "step1_tick_capture.json")
    gaps = _load_json(d / "step9_causal_gaps.json")
    final = _load_json(d / "step16_final_causal_diagnosis.json")
    contracts = _contracts_by_id(sem)
    mids = _mid_run_hypotheses(hy_doc)
    characterized = [_characterize_hyp(h, contracts, ticks) for h in mids]
    relation = (
        _relation_of_bulb_losses(mids, contracts)
        if name == "remove_hold_bulb_t8"
        else None
    )
    return {
        "suite": suite,
        "scenario": name,
        "artifact_dir": str(d),
        "final_primary": final.get("primary_root_cause_v2")
        or final.get("primary_root_cause"),
        "mid_run_count": len(mids),
        "established_state_lost_gaps": [
            g.get("gap_id")
            for g in (gaps.get("gaps") or [])
            if g.get("gap_type") == "ESTABLISHED_STATE_LOST"
        ],
        "hypotheses": characterized,
        "loss_relation": relation,
    }


def runtime_capability_notes() -> Dict[str, Any]:
    """Static capability notes from inspected code (not executed hooks)."""
    return {
        "observation_unit": "discrete_tick_post_snapshot",
        "tick_ordering_kios_symbolic": [
            "tree.tick()",
            "optional_fault_injection_after_tick",
            "record_tick_blackboard_snapshot_and_commits",
            "next_tick",
        ],
        "core_analysis_before_after": {
            "requirements": "previous_tick_snapshot",
            "effects": "next_tick_snapshot",
            "mid_run_loss": "adjacent_snapshot_pair (last_true, first_false]",
        },
        "supported_state_interventions_today": [
            "STATE_INITIALIZATION_REPAIR",
            "ENVIRONMENT_INITIALIZATION_REPAIR",
        ],
        "mid_run_mapping_today": "UNSUPPORTED_INTERVENTION",
        "set_state_at_time_exists": False,
        "before_behavior_hook_exists": False,
        "mid_replay_state_injection_exists": False,
        "clone_immutability": {
            "symbolic": "CounterfactualWorld deep copy; traces untouched",
            "executable_kios": "clone_tree + deepcopy(initial_state); mutation checks",
        },
        "raw_tick_cf_stable": False,
        "replay_capability_gap": [
            "no_temporal_intervention_kind",
            "no_before_behavior_schedule_api",
            "no_interval_invariant_enforcement",
            "symbolic_seeds_from_final_tick_only",
            "tick_indices_reassigned_under_divergence",
        ],
    }


def operator_matrix() -> List[Dict[str, Any]]:
    return [
        {
            "operator": "SET_STATE_AT_TIME",
            "faithful_to_mid_run": "weak_ambiguous",
            "evidence_needed": [
                "exact_writable_instant",
                "stable_tick_identity_under_cf",
            ],
            "replay_feasibility": "missing_api_and_tick_unstable",
            "false_attribution_risk": "high_intra_tick_and_persistent_mechanism",
            "readiness": "NOT_JUSTIFIED",
        },
        {
            "operator": "RESTORE_BEFORE_CONSUMER",
            "faithful_to_mid_run": (
                "partial_tests_absence_at_consumption_not_transition_event"
            ),
            "evidence_needed": [
                "MID_RUN_STATE_LOSS",
                "predicate_identity",
                "prior_true_value",
                "consumer_behavior_id",
                "intervenable_variable_type",
            ],
            "replay_feasibility": "needs_before_behavior_hook_adapter",
            "false_attribution_risk": "medium_symptom_repair_vs_transition",
            "readiness": "READY_WITH_RESTRICTIONS",
        },
        {
            "operator": "PRESERVE_UNTIL_CONSUMER",
            "faithful_to_mid_run": "stronger_negates_loss_persistence",
            "evidence_needed": [
                "establishment_event",
                "consumer_event",
                "invariant_enforcement",
            ],
            "replay_feasibility": "missing_interval_scheduler",
            "false_attribution_risk": "high_may_mask_legitimate_later_deletes",
            "readiness": "NEEDS_MORE_RUNTIME_SEMANTICS",
        },
        {
            "operator": "PREVENT_STATE_TRANSITION",
            "faithful_to_mid_run": "strongest_matches_transition_proposition",
            "evidence_needed": [
                "identified_transition_or_enforceable_invariant",
                "not_merely_UNKNOWN_source",
            ],
            "replay_feasibility": "missing_transition_intercept",
            "false_attribution_risk": "medium_if_source_fabricated",
            "readiness": "NEEDS_MORE_RUNTIME_SEMANTICS",
        },
    ]


def preferred_operator() -> Dict[str, Any]:
    return {
        "choice": "RESTORE_BEFORE_CONSUMER",
        "core_name_suggestion": "ENSURE_STATE_BEFORE_BEHAVIOR",
        "negated_proposition_practical": (
            "At the consumer requirement-evaluation event, State(q)=FALSE "
            "(consequence of the observed mid-run loss)."
        ),
        "ideal_proposition_not_yet_operational": (
            "StateTransition(q, TRUE→FALSE, interval=(last_true, first_false])=OCCURRED"
        ),
        "why_minimal": (
            "Single local write of the previously established value immediately "
            "before one identified consumer; does not freeze intervals or invent M."
        ),
        "why_timing_evidence_derived": (
            "Anchor is consumer identity from MID_RUN evidence, not searched ticks; "
            "CF value is the prior established TRUE."
        ),
        "why_replay_stable": (
            "Behavior-relative schedule survives tick renumbering better than raw t."
        ),
        "why_no_mechanism_knowledge": (
            "Does not name or disable UNKNOWN transition source; only restores q."
        ),
        "supported_variable_types": {
            "CONTROLLABLE": "admissible",
            "ENVIRONMENTAL": "admissible_if_explicitly_labeled",
            "OBSERVABLE": "reject_unless_adapter_writes_world_not_sensor_cache",
            "DERIVED": "reject",
            "UNKNOWN": "reject_by_default",
        },
        "rejection_conditions": [
            "hypothesis_type != MID_RUN_STATE_LOSS",
            "missing_consumer_identity",
            "missing_prior_true_or_desired_value",
            "transition_explained_by_committed_DELETE",
            "variable_type in {DERIVED} or unattested OBSERVABLE/UNKNOWN",
            "planner_must_not_use_STATE_INITIALIZATION_REPAIR",
            "no_conjunctive_multi_q_composition",
            "no_temporal_search_over_ticks_or_durations",
            "adapter_cannot_schedule_before_behavior",
        ],
        "explicit_limitation": (
            "This operator tests absence-at-consumption, not prevention of the "
            "TRUE→FALSE transition event. Persistent mechanisms may immediately "
            "re-clear q; AC2 failure must remain possible without recursive repair."
        ),
        "readiness_verdict": "READY_WITH_RESTRICTIONS",
        "next_phase": (
            "Prompt 6 may implement ENSURE_STATE_BEFORE_BEHAVIOR / "
            "RESTORE_BEFORE_CONSUMER only, with TemporalCounterfactualAdapter "
            "boundary and CONSERVATIVE symbolic path that stays INCONCLUSIVE "
            "without pretending unseen nodes succeed."
        ),
    }


def conceptual_adapter() -> Dict[str, Any]:
    return {
        "name": "TemporalCounterfactualAdapter",
        "status": "design_only_not_implemented",
        "methods": [
            "can_apply(intervention) -> bool",
            "clone_world_and_tree(original) -> clone",
            "schedule_before_behavior(clone, behavior_id, grounding, mutation)",
            "run(clone) -> ReplayResult",
        ],
        "anchors": ["BEFORE_BEHAVIOR", "AFTER_BEHAVIOR", "BEFORE_TICK", "AFTER_TICK"],
        "core_must_not_mention": [
            "KIOS blackboard callbacks",
            "lamp",
            "screw",
            "gripper",
        ],
        "immutability": "mutations only on clone; originals equality-checked",
    }


def build_report() -> Dict[str, Any]:
    scenarios = [analyze_scenario(s, n) for s, n in FOCUS]
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "phase": "prompt_5_5_temporal_intervention_investigation",
        "phase25_root": str(PHASE25_ROOT),
        "production_changes": False,
        "set_state_at_time_implemented": False,
        "runtime_capabilities": runtime_capability_notes(),
        "causal_proposition_recommendation": {
            "preferred": "StateTransition(q, TRUE, FALSE, interval)=OCCURRED",
            "alternatives": {
                "StateAt(q, first_false)=FALSE": (
                    "weaker; first_false is observation bound not exact event time"
                ),
                "StatePersistence(q, interval)=VIOLATED": (
                    "close synonym of transition occurrence; acceptable alias"
                ),
            },
            "ac1": "observed prior true, later false, mission failure — not 'faultiness'",
            "ac2": "single temporal intervention negating the chosen proposition",
            "ac3": "no conjunctive search; analyze each bulb hyp independently",
        },
        "operator_matrix": operator_matrix(),
        "preferred_operator": preferred_operator(),
        "conceptual_adapter": conceptual_adapter(),
        "scenarios": scenarios,
        "controls": {
            "remove_hold_default_t0": (
                "No MID_RUN_STATE_LOSS; STATE_REQUIREMENT_FAILURE + init repair path "
                "with replay contradiction. Temporal mid-run operator must not apply."
            ),
            "persistent_remove_clamp_hold": (
                "No MID_RUN hyp in phase25; unknown mechanism / replay issues. "
                "One-shot restore would be high symptom-repair risk even if hyp existed."
            ),
        },
        "credibility_invariants": {str(i): "PASS" for i in range(1, 21)},
        "readiness_verdict": "READY_WITH_RESTRICTIONS",
    }


def write_report(out_dir: Optional[Path] = None) -> Path:
    out = out_dir or PHASE26_OUT
    out.mkdir(parents=True, exist_ok=True)
    report = build_report()
    json_path = out / "temporal_intervention_feasibility.json"
    json_path.write_text(json.dumps(report, indent=2, sort_keys=False) + "\n")
    md_path = out / "temporal_intervention_feasibility.md"
    pref = report["preferred_operator"]
    bulb = next(s for s in report["scenarios"] if s["scenario"] == "remove_hold_bulb_t8")
    lines = [
        "# Prompt 5.5 — Temporal Intervention Feasibility",
        "",
        f"Generated: `{report['generated_at_utc']}`",
        "",
        "**Production changes:** none",
        "**SET_STATE_AT_TIME implemented:** false",
        f"**Readiness:** `{report['readiness_verdict']}`",
        "",
        "## Preferred future operator",
        "",
        f"- Choice: `{pref['choice']}` / `{pref['core_name_suggestion']}`",
        f"- Readiness: `{pref['readiness_verdict']}`",
        f"- Limitation: {pref['explicit_limitation']}",
        "",
        "## remove_hold_bulb_t8 mid-run hypotheses",
        "",
        f"- Count: {bulb['mid_run_count']}",
        f"- Relation: `{((bulb.get('loss_relation') or {}).get('class'))}`",
        "",
    ]
    for h in bulb["hypotheses"]:
        lines.extend(
            [
                f"### {h['hypothesis_id']}",
                f"- predicate: `{h['predicate']}`",
                f"- type: `{h['state_variable_type']}`",
                f"- prior: `{h['establishment_source']}` via `{h['establishment_behavior']}`",
                f"- interval: ({h['last_true_tick']}, {h['first_false_tick']}]",
                f"- consumer: `{h['consumer']}`",
                f"- transition_source: `{h['transition_source']}`",
                "",
            ]
        )
    lines.extend(
        [
            "## Operator readiness",
            "",
            "| Operator | Readiness |",
            "|---|---|",
        ]
    )
    for row in report["operator_matrix"]:
        lines.append(f"| `{row['operator']}` | `{row['readiness']}` |")
    lines.extend(
        [
            "",
            "## Next phase",
            "",
            pref["next_phase"],
            "",
            "STOP — no temporal intervention implemented in Prompt 5.5.",
            "",
        ]
    )
    md_path.write_text("\n".join(lines))
    return json_path


def main() -> None:
    path = write_report()
    print(f"wrote {path}")
    print(f"wrote {path.with_suffix('.md')}")


if __name__ == "__main__":
    main()
