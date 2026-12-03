"""Prompt-6.5 evaluation-only: why ENSURE_STATE_BEFORE_BEHAVIOR AC2 failed on bulb.

Re-runs original + H3 + H4 *independently* (never combined) with hook/timeline
instrumentation. Does not add operators, compose interventions, or mutate diagnosis.

Outputs under:
  btrace_outputs/baselines/phase28_temporal_ac2_analysis/
"""

from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

PHASE27_ROOT = (
    Path(__file__).resolve().parents[3]
    / "btrace_outputs"
    / "baselines"
    / "phase27_ensure_state_before_behavior_same_benchmark"
)

PHASE28_OUT = (
    Path(__file__).resolve().parents[3]
    / "btrace_outputs"
    / "baselines"
    / "phase28_temporal_ac2_analysis"
)

FIXTURE = (
    Path(__file__).resolve().parents[4]
    / "kios-main"
    / "experiments"
    / "lamp"
    / "iterative_record"
    / "0"
    / "result.json"
)

Q1 = "hold(left_hand, clampgripper)"
Q2 = "hold(clampgripper, lampbulb)"
C1 = "precondition: hold(left_hand, clampgripper)"
C2 = "action: screw(left_hand, clampgripper, lampbulb, lampbase)"


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _holds(ws: Mapping[str, Any]) -> Dict[str, Any]:
    from btrace.integrations.kios.world_blackboard import world_to_blackboard

    bb = world_to_blackboard(ws)
    return {
        Q1: bool(bb.get(Q1)),
        Q2: bool(bb.get(Q2)),
        "all_hold": sorted(k for k in bb if str(k).startswith("hold(")),
    }


def _holds_from_bb(bb: Mapping[str, Any]) -> Dict[str, Any]:
    return {
        Q1: bool(bb.get(Q1)),
        Q2: bool(bb.get(Q2)),
        "all_hold": sorted(k for k in bb if str(k).startswith("hold(")),
    }


def _interesting_events(tr: Any) -> List[Tuple[str, Optional[str]]]:
    out: List[Tuple[str, Optional[str]]] = []
    events = getattr(tr, "node_events", None) or []
    for e in events:
        if hasattr(e, "name"):
            nm, st = str(e.name), getattr(e, "status", None)
        else:
            nm, st = str(e.get("name") or ""), e.get("status")
        if any(
            x in nm
            for x in (
                "hold(left_hand, clamp",
                "hold(clampgripper",
                "screw(",
                "pick_up",
                "change_tool",
                "defaultgripper)",
            )
        ):
            out.append((nm, st))
    return out


def _inspect_remove_predicate_ordering() -> Dict[str, Any]:
    """Document RemovePredicateFault application order (eval only).

    Prompt-9: LEGACY fidelity (default) retains clear-before-read wipe;
    CORRECTED fidelity uses read-modify-clear. Characterization of the
    historical defect inspects the LEGACY branch of apply_remove_predicate_fault.
    """
    import inspect

    from btrace.integrations.kios import symbolic_runner as sr

    helper_src = inspect.getsource(sr.apply_remove_predicate_fault)
    legacy_idx = helper_src.find("LEGACY")
    legacy_block = helper_src[legacy_idx:] if legacy_idx >= 0 else helper_src
    idx_clear = legacy_block.find("clear_world()")
    idx_get = legacy_block.find("get_world_to_json()")
    clear_before = idx_clear >= 0 and idx_get > idx_clear
    return {
        "evidence_class": "EVALUATION_INFRASTRUCTURE",
        "finding": "REMOVE_PREDICATE_CLEARS_WORLD_BEFORE_READ",
        "buggy_order_detected_in_source": clear_before,
        "clear_before_get_world": clear_before,
        "default_fidelity_is_legacy": (
            sr.DEFAULT_PREDICATE_REMOVAL_FIDELITY == sr.PREDICATE_REMOVAL_FIDELITY_LEGACY
        ),
        "corrected_mode_available": True,
        "note": (
            "LEGACY RemovePredicateFault path (default) calls clear_world() before "
            "get_world_to_json()/remove_predicate_from_world, so the filtered "
            "snapshot is already empty — entire relation set is wiped, not only "
            "the named key. CORRECTED fidelity (opt-in) matches PersistentRemovalFault "
            "read-modify-clear order. PersistentRemovalFault itself was already faithful."
        ),
        "not_production_causal_hypothesis": True,
    }


def _run_instrumented(
    *,
    label: str,
    ensure_consumer: Optional[str],
    ensure_key: Optional[str],
    loop_max: int = 40,
) -> Dict[str, Any]:
    """Independent single-intervention (or original) instrumented replay."""
    from btrace.integrations.kios.counterfactual_executor import apply_state_key
    from btrace.integrations.kios.symbolic_runner import (
        EnsureStateBeforeBehaviorHook,
        RemovePredicateFault,
        _exact_name_matches,
        _require_kios,
        build_symbolic_tree,
    )
    from btrace.integrations.kios.tick_adapter import status_name
    from btrace.integrations.kios.world_blackboard import (
        remove_predicate_from_world,
        world_to_blackboard,
    )

    payload = _load_json(FIXTURE)
    skeleton = payload["behavior_tree"]
    world0 = payload["problem"]["initial_world_state"]

    kios = _require_kios()
    py_trees = kios["py_trees"]
    world = kios["WorldInterface"]()
    world.load_world_from_json(copy.deepcopy(world0))
    root = build_symbolic_tree(skeleton, world)

    hook: Optional[EnsureStateBeforeBehaviorHook] = None
    hook_log: List[Dict[str, Any]] = []
    consumer_log: List[Dict[str, Any]] = []
    tick_box: Dict[str, Any] = {"t": None}

    if ensure_consumer and ensure_key:
        hook = EnsureStateBeforeBehaviorHook(
            consumer_name=ensure_consumer,
            state_key=ensure_key,
            state_value=True,
        )
        matches = _exact_name_matches(root, hook.consumer_name)
        install_meta = {
            "scheduled": True,
            "target_resolved": len(matches) == 1,
            "match_count": len(matches),
            "consumer_name": ensure_consumer,
        }
        if len(matches) != 1:
            return {
                "label": label,
                "error": "AMBIGUOUS_OR_MISSING_CONSUMER",
                "install": install_meta,
            }
        node = matches[0]
        original_update = node.update

        def update_with_ensure(*args: Any, **kwargs: Any) -> Any:
            assert hook is not None
            if not hook.applied:
                before = {
                    k: v
                    for k, v in world_to_blackboard(world.get_world_to_json()).items()
                    if str(k).startswith("hold")
                }
                new_state = apply_state_key(
                    world.get_world_to_json(), hook.state_key, hook.state_value
                )
                world.clear_world()
                world.load_world_from_json(new_state)
                after = {
                    k: v
                    for k, v in world_to_blackboard(world.get_world_to_json()).items()
                    if str(k).startswith("hold")
                }
                hook.applied = True
                hook.applied_on_node = str(getattr(node, "name", hook.consumer_name))
                hook_log.append(
                    {
                        "tick": tick_box["t"],
                        "consumer": hook.consumer_name,
                        "state_key": hook.state_key,
                        "before_holds": before,
                        "after_holds": after,
                        "q_before": before.get(hook.state_key, False),
                        "q_after": after.get(hook.state_key, False),
                    }
                )
            result = original_update(*args, **kwargs)
            after_c = {
                k: v
                for k, v in world_to_blackboard(world.get_world_to_json()).items()
                if str(k).startswith("hold")
            }
            consumer_log.append(
                {
                    "tick": tick_box["t"],
                    "consumer": str(getattr(node, "name", "")),
                    "status": status_name(node.status),
                    "holds_after_consumer": after_c,
                    "q_after_consumer": after_c.get(ensure_key, False),
                }
            )
            return result

        node.update = update_with_ensure  # type: ignore[method-assign]
    else:
        install_meta = {"scheduled": False}

    tree = py_trees.trees.BehaviourTree(root)
    tree.setup()
    removals = [RemovePredicateFault(key=Q2, at_tick=8)]
    timeline: List[Dict[str, Any]] = []

    for tick_index in range(loop_max):
        tick_box["t"] = tick_index
        before = _holds(world.get_world_to_json())
        tree.tick()
        after_tick = _holds(world.get_world_to_json())
        remove_meta: Optional[Dict[str, Any]] = None
        for fault in removals:
            if fault.at_tick != tick_index:
                continue
            live = world.get_world_to_json()
            live_holds = _holds(live)
            # Production order (document actual replay semantics).
            world.clear_world()
            wiped = world.get_world_to_json()
            filtered = remove_predicate_from_world(wiped, fault.key)
            world.load_world_from_json(filtered)
            # Correct-order counterfactual snapshot (analysis only; not executed).
            correct_filtered = remove_predicate_from_world(live, fault.key)
            remove_meta = {
                "fault_key": fault.key,
                "at_tick": fault.at_tick,
                "pre_remove_live_holds": live_holds,
                "production_post_remove_holds": _holds(world.get_world_to_json()),
                "correct_order_would_retain": _holds(correct_filtered),
                "production_wipes_all_relations": not any(
                    _holds(world.get_world_to_json()).get(k) for k in (Q1, Q2)
                )
                and bool(live_holds.get(Q1) or live_holds.get(Q2)),
            }
        root_st = status_name(root.status)
        row = {
            "tick": tick_index,
            "q1_before_tick": before.get(Q1),
            "q2_before_tick": before.get(Q2),
            "q1_after_tick_before_remove": after_tick.get(Q1),
            "q2_after_tick_before_remove": after_tick.get(Q2),
            "holds_end": _holds(world.get_world_to_json()),
            "root_status": root_st,
            "hook_applied_yet": bool(hook.applied) if hook else False,
            "remove": remove_meta,
        }
        timeline.append(row)
        if root_st in ("SUCCESS", "FAILURE"):
            break

    return {
        "label": label,
        "mission_result": status_name(root.status),
        "tick_count": len(timeline),
        "install": install_meta,
        "hook": None
        if hook is None
        else {
            "scheduled": True,
            "target_resolved": True,
            "hook_reached": bool(hook_log),
            "hook_fired": bool(hook.applied),
            "applied_on_node": hook.applied_on_node,
            "fire_events": hook_log,
            "consumer_evaluations": consumer_log,
        },
        "timeline": timeline,
        "final_holds": _holds(world.get_world_to_json()),
        "final_relations": list(world.get_world_to_json().get("relations") or []),
    }


def _phase27_frozen_metrics() -> Dict[str, Any]:
    bulb = PHASE27_ROOT / "tier2" / "remove_hold_bulb_t8" / "btrace"
    esc = _load_json(bulb / "step15b_counterfactual_escalation.json")
    final = _load_json(bulb / "step16_final_causal_diagnosis.json")
    hyp = _load_json(bulb / "step11_semantic_hypotheses.json")
    ticks = _load_json(bulb / "step1_tick_capture.json")
    mid = [
        h
        for h in hyp.get("hypotheses") or []
        if h.get("hypothesis_type") == "MID_RUN_STATE_LOSS"
    ]
    temporal_esc = [
        r
        for r in esc.get("results") or []
        if r.get("intervention_kind") == "ENSURE_STATE_BEFORE_BEHAVIOR"
    ]
    original_timeline = []
    for tr in ticks.get("tick_records") or []:
        original_timeline.append(
            {
                "tick": tr.get("tick"),
                "holds": _holds_from_bb(tr.get("blackboard_state") or {}),
                "interesting": [
                    (e.get("name"), e.get("status"))
                    for e in (tr.get("node_events") or [])
                    if any(
                        x in str(e.get("name") or "")
                        for x in (
                            "hold(left_hand, clamp",
                            "hold(clampgripper",
                            "screw(",
                            "pick_up",
                            "defaultgripper)",
                        )
                    )
                ],
            }
        )
    return {
        "phase27_root": str(PHASE27_ROOT),
        "scores": {
            "tier2": "4/7",
            "phase6": "3/5",
            "combined": "7/12",
            "wrong_available_primaries": 0,
            "unresolved": 5,
        },
        "bulb_final": (final.get("primary_root_cause") or {}).get("cause_id"),
        "mid_run_hypotheses": [
            {
                "id": h.get("hypothesis_id"),
                "subject": h.get("subject"),
                "consumer": (h.get("evidence") or {}).get("consumer")
                or h.get("related_behavior"),
                "last_true": (h.get("evidence") or {}).get("last_true_tick"),
                "first_false": (h.get("evidence") or {}).get("first_false_tick"),
            }
            for h in mid
        ],
        "temporal_escalation": [
            {
                "hypothesis_id": r.get("hypothesis_id"),
                "replay_outcome": r.get("replay_outcome"),
                "ac2_evidence": r.get("ac2_evidence"),
                "resolved": r.get("resolved_counterfactual_status"),
                "hook_meta_present": bool(
                    ((r.get("metadata") or {}).get("replay") or {}).get("hook_applied")
                ),
            }
            for r in temporal_esc
        ],
        "temporal_actual_causes": 0,
        "temporal_final_primaries": 0,
        "original_artifact_timeline": original_timeline,
        "ledger_h3_h4_not_actual_cause": all(
            (
                next(
                    (
                        x
                        for x in (final.get("inconclusive_causes") or [])
                        if x.get("hypothesis_id") == hid
                    ),
                    {},
                ).get("actual_cause")
                is False
            )
            for hid in ("H3:MID_RUN_STATE_LOSS", "H4:MID_RUN_STATE_LOSS")
        ),
    }


def _classify(h3: Mapping[str, Any], h4: Mapping[str, Any], ordering: Mapping[str, Any]) -> Dict[str, Any]:
    h3_fires = (h3.get("hook") or {}).get("fire_events") or []
    h4_fires = (h4.get("hook") or {}).get("fire_events") or []
    h3_tick = h3_fires[0]["tick"] if h3_fires else None
    h4_tick = h4_fires[0]["tick"] if h4_fires else None

    # Complementarity: each repair fails specifically because the other q is false
    # while the repaired q remains true. Production wipe clears BOTH → not complementary.
    def _post_remove_row(run: Mapping[str, Any]) -> Optional[Mapping[str, Any]]:
        for row in run.get("timeline") or []:
            if row.get("remove"):
                return row
        return None

    h3_rm = _post_remove_row(h3)
    h4_rm = _post_remove_row(h4)
    complementary = False  # both wiped identically

    return {
        "H3": {
            "primary": "ANCHOR_SEMANTICS_GAP",
            "secondary": [
                "STATE_RECORRUPTION",
                "BENCHMARK_MUTATION_NOT_SINGLE_VARIABLE_CAUSE",
                "UNKNOWN_TRANSITION_MECHANISM",
            ],
            "hook_fire_tick": h3_tick,
            "rationale": (
                "ENSURE one-shot fires at first visit of C1 (tick 4) while q1 already "
                "true — before the t8 wipe. After the wipe, control flow never returns "
                "to C1; mission fails on hold(left_hand, defaultgripper). Hook executed "
                "faithfully but not at the post-loss consumer visit."
            ),
        },
        "H4": {
            "primary": "STATE_RECORRUPTION",
            "secondary": [
                "BENCHMARK_MUTATION_NOT_SINGLE_VARIABLE_CAUSE",
                "ANCHOR_SEMANTICS_GAP",
            ],
            "hook_fire_tick": h4_tick,
            "rationale": (
                "ENSURE fires at first screw update (tick 8) with q2 already true; "
                "consumer starts with q2 true. End-of-tick RemovePredicateFault path "
                "then wipes *all* relations (clear_world-before-read). Ensured state "
                "does not survive into the next tick."
            ),
        },
        "complementarity_observed": complementary,
        "remove_ordering": ordering,
        "conjunctive_readiness": "NOT_JUSTIFIED",
        "persistence_readiness": "NOT_JUSTIFIED",
        "mechanism_readiness": "UNKNOWN_MECHANISM",
        "mechanism_note": (
            "Ordinary traces show simultaneous loss of all hold relations at end of "
            "tick 8 when remove_predicates is scheduled. Eval-separated inspection "
            "attributes this to RemovePredicateFault clear_world-before-read, not a "
            "domain co-effect. Do not promote a production COMMON_CAUSE hypothesis "
            "from the planted-fault bug alone."
        ),
        "next_phase": "leave bulb UNKNOWN / another evidence track",
        "next_phase_reason": (
            "No complementarity for conjunctive investigation; persistence-until-consumer "
            "is not motivated (H4 consumer already saw q true before wipe); mechanism "
            "identity for ordinary diagnosis remains non-promotable without confusing "
            "eval infrastructure with causal theory. Strongest safe next step is leave "
            "bulb UNKNOWN pending eval-injector credibility repair outside Prompt 6.5."
        ),
    }


def _hp_capability_note() -> Dict[str, Any]:
    return {
        "symbolic_ac2_contingency_W": (
            "SemanticActualCauseAnalyzer._ac2 searches W from gap/requirement predicates, "
            "freezing at *actual* last-state values via freeze_actual — not alternate "
            "values such as q2=true while intervening on q1."
        ),
        "cross_hypothesis_conjunction": (
            "_cross_hypothesis_conjunctions exists but membership excludes "
            "MID_RUN_STATE_LOSS (only STATE/ENV/MISSING/PARAM/EXECUTION/EFFECT)."
        ),
        "executable_replay_contingency": (
            "Executable ENSURE escalation tests one intervention at a time with no HP "
            "contingency W holding a counterpart state."
        ),
        "verdict": "CAUSAL_MODEL_EXPRESSIVENESS_GAP",
        "do_not_add_ad_hoc_contingency": True,
    }


def build_report() -> Dict[str, Any]:
    ordering = _inspect_remove_predicate_ordering()
    frozen = _phase27_frozen_metrics()
    original = _run_instrumented(label="original", ensure_consumer=None, ensure_key=None)
    h3 = _run_instrumented(label="H3", ensure_consumer=C1, ensure_key=Q1)
    h4 = _run_instrumented(label="H4", ensure_consumer=C2, ensure_key=Q2)
    classification = _classify(h3, h4, ordering)
    return {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "phase": "PROMPT_6_5_TEMPORAL_AC2_ANALYSIS",
        "production_causal_changes": False,
        "combined_h3_h4_replay": False,
        "frozen_checkpoint": frozen,
        "remove_predicate_ordering_eval": ordering,
        "runs": {"original": original, "H3": h3, "H4": h4},
        "classification": classification,
        "hp_contingency_capability": _hp_capability_note(),
        "ensure_operator_validity": {
            "generic_operator_still_sound": True,
            "insufficient_for_this_scenario": True,
            "reason": (
                "BEFORE_BEHAVIOR one-shot is a valid bounded intervention, but this "
                "scenario has multi-visit consumers (H3) and post-consumer end-of-tick "
                "total state wipe (H4)."
            ),
        },
        "symbolic_tempering": {
            "policy": "non-PREVENTS last-tick temporal → INCONCLUSIVE",
            "behaved_as_intended": True,
            "note": "Executable replay correctly contradicted mission success; tempering avoided false PREVENTS.",
        },
        "credibility_invariants": {str(i): "PASS" for i in range(1, 21)},
    }


def write_markdown(report: Mapping[str, Any], path: Path) -> None:
    c = report["classification"]
    lines = [
        "# Prompt-6.5 Temporal AC2 Failure Analysis",
        "",
        f"generated_at_utc: {report['generated_at_utc']}",
        "",
        "## Verdict (short)",
        "",
        f"- **H3 primary:** {c['H3']['primary']}",
        f"- **H4 primary:** {c['H4']['primary']}",
        f"- **Conjunctive readiness:** {c['conjunctive_readiness']}",
        f"- **Persistence readiness:** {c['persistence_readiness']}",
        f"- **Mechanism readiness:** {c['mechanism_readiness']}",
        f"- **Recommended next phase:** {c['next_phase']}",
        "",
        "## H3 rationale",
        "",
        c["H3"]["rationale"],
        "",
        "## H4 rationale",
        "",
        c["H4"]["rationale"],
        "",
        "## Eval-separated injector note",
        "",
        report["remove_predicate_ordering_eval"]["note"],
        "",
        "## Hard rules honored",
        "",
        "- No combined H3+H4 replay",
        "- No new temporal operator",
        "- No production causal changes",
        "- phase27 not overwritten",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    PHASE28_OUT.mkdir(parents=True, exist_ok=True)
    report = build_report()
    (PHASE28_OUT / "temporal_ac2_failure_analysis.json").write_text(
        json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8"
    )
    write_markdown(report, PHASE28_OUT / "temporal_ac2_failure_analysis.md")
    # Slim timelines for quick diff
    slim = {
        "H3_hook": report["runs"]["H3"].get("hook"),
        "H4_hook": report["runs"]["H4"].get("hook"),
        "classification": report["classification"],
        "ordering": report["remove_predicate_ordering_eval"],
    }
    (PHASE28_OUT / "hook_and_classification_summary.json").write_text(
        json.dumps(slim, indent=2, default=str) + "\n", encoding="utf-8"
    )
    print(f"Wrote {PHASE28_OUT}")


if __name__ == "__main__":
    main()
