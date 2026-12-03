"""
Phase 5B.2 — Runtime outcome-aware reporting overlay (integration layer).

Does not mutate BTRACE ``MissionExplanation``; produces parallel report metadata and markdown.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, TYPE_CHECKING

if TYPE_CHECKING:
    from btrace.integrations.domain_semantics import DomainMissionSemantics


def build_runtime_outcome_report_overlay(
    explanation: Any,
    runtime_metadata: Dict[str, Any],
    tick_records: Optional[List[Any]] = None,
) -> Dict[str, Any]:
    """
    Build authoritative runtime outcome fields for matrix, metadata, and markdown reports.

    Does not modify ``explanation``.
    """
    del tick_records  # reserved for future blackboard proof helpers

    btrace_reported = str(
        runtime_metadata.get("btrace_reported_outcome")
        or getattr(explanation, "mission_outcome", None)
        or "UNKNOWN"
    )
    runtime_outcome = str(
        runtime_metadata.get("runtime_mission_outcome") or "UNKNOWN"
    )
    goal_met = bool(runtime_metadata.get("runtime_mission_goal_met"))
    runtime_source = str(
        runtime_metadata.get("runtime_success_source") or "virtualhome_condition_set"
    )

    if goal_met:
        authoritative = "SUCCESS"
    else:
        authoritative = btrace_reported

    aligned = btrace_reported == runtime_outcome
    reason: Optional[str] = runtime_metadata.get("outcome_mismatch_reason")
    if reason is None and not aligned:
        if goal_met and btrace_reported == "FAILURE":
            reason = (
                "BTRACE outcome derived from stale final node_events; "
                "VirtualHome goal satisfied in condition_set."
            )
        elif not goal_met and btrace_reported == "SUCCESS":
            reason = (
                "BTRACE reported SUCCESS from final node_events but "
                "VirtualHome goal predicates are not satisfied in condition_set."
            )
        else:
            reason = (
                f"BTRACE reported {btrace_reported} vs VirtualHome runtime "
                f"{runtime_outcome} (goal_met={goal_met})."
            )

    warning: Optional[str] = None
    if goal_met and btrace_reported == "FAILURE":
        warning = (
            "Stale py_trees leaf statuses in TickRecords may show FAILURE even when "
            "VirtualHome condition_set satisfies the mission goal. Prefer "
            "authoritative_outcome for runtime mission evaluation."
        )
    elif not goal_met and btrace_reported == "SUCCESS":
        warning = (
            "BTRACE reported SUCCESS from node_events but VirtualHome condition_set "
            "does not satisfy all goal predicates."
        )

    return {
        "btrace_reported_outcome": btrace_reported,
        "runtime_mission_outcome": runtime_outcome,
        "runtime_mission_goal_met": goal_met,
        "authoritative_outcome": authoritative,
        "outcome_alignment": aligned,
        "outcome_mismatch_reason": reason,
        "report_warning": warning,
        "runtime_success_source": runtime_source,
        "report_overlay_applied": True,
    }


def _goal_predicate_proof(
    goal_predicates: List[str],
    condition_set: List[str],
) -> List[Dict[str, Any]]:
    cond = set(condition_set)
    rows: List[Dict[str, Any]] = []
    for pred in goal_predicates:
        rows.append(
            {
                "predicate": pred,
                "satisfied": pred in cond,
            }
        )
    return rows


def _last_tick_blackboard_goal_snapshot(
    tick_records: Optional[List[Any]],
    goal_predicates: Set[str],
) -> Dict[str, Any]:
    if not tick_records:
        return {}
    last = max(tick_records, key=lambda r: getattr(r, "tick", 0))
    bb = getattr(last, "blackboard_state", None) or {}
    snap: Dict[str, Any] = {"tick": getattr(last, "tick", None)}
    for pred in sorted(goal_predicates):
        snap[pred] = bb.get(pred, False)
    return snap


def _goal_scoped_filter_section(runtime_metadata: Dict[str, Any]) -> List[str]:
    if not runtime_metadata.get("goal_scoped_filter_applied"):
        return []
    suppressed = runtime_metadata.get("suppressed_complementary_conditions") or []
    preserved = runtime_metadata.get("preserved_goal_failures") or []
    before = runtime_metadata.get("btrace_mission_outcome_before_filter")
    after = runtime_metadata.get("btrace_mission_outcome_after_filter")
    aligned_before = runtime_metadata.get("outcome_alignment_before_filter")
    aligned_after = runtime_metadata.get("outcome_alignment_after_filter")
    changed = runtime_metadata.get("outcome_changed_after_filter")
    goal_aligned = runtime_metadata.get("final_tick_goal_aligned")

    lines = [
        "## Goal-Scoped Runtime Filtering",
        "",
        "| Metric | Value |",
        "|--------|-------|",
        f"| Filter applied (final tick only) | `{runtime_metadata.get('goal_scoped_filter_applied')}` |",
        f"| Complementary failures suppressed | `{runtime_metadata.get('suppressed_complementary_conditions_count', 0)}` |",
        f"| Preserved goal failures | `{len(preserved)}` |",
        f"| Final tick goal-aligned | `{goal_aligned}` |",
        f"| BTRACE outcome before filter | `{before}` |",
        f"| BTRACE outcome after filter | `{after}` |",
        f"| Outcome changed after filter | `{changed}` |",
        f"| Outcome alignment before filter | `{aligned_before}` |",
        f"| Outcome alignment after filter | `{aligned_after}` |",
        "",
    ]
    if suppressed:
        lines.append("### Suppressed complementary conditions")
        lines.append("")
        for item in suppressed:
            opp = item.get("satisfied_opposite")
            lines.append(
                f"- `{item.get('node_name')}` ({item.get('status')}) "
                f"— opposite satisfied: `{opp}`"
            )
        lines.append("")
    if preserved:
        lines.extend(
            [
                "### Preserved goal failures",
                "",
                *[f"- `{p}`" for p in preserved],
                "",
            ]
        )
    else:
        lines.extend(
            [
                "### Preserved goal failures",
                "",
                "*(none — no goal predicate FAILURE on final tick)*",
                "",
            ]
        )
    if changed:
        lines.extend(
            [
                "### Outcome change",
                "",
                f"BTRACE mission outcome moved from **{before}** to **{after}** "
                "after goal-scoped filtering of the final tick.",
                "",
            ]
        )
    return lines


def _authoritative_outcome_section(overlay: Dict[str, Any]) -> List[str]:
    domain = overlay.get("domain_name") or "runtime"
    runtime_label = (
        f"{domain} runtime outcome"
        if overlay.get("domain_name")
        else "Runtime mission outcome"
    )
    return [
        "## Authoritative Runtime Outcome",
        "",
        "| Field | Value |",
        "|-------|-------|",
        f"| BTRACE reported outcome | `{overlay.get('btrace_reported_outcome')}` |",
        f"| {runtime_label} | `{overlay.get('runtime_mission_outcome')}` |",
        f"| **Authoritative outcome** | **`{overlay.get('authoritative_outcome')}`** |",
        f"| Goal met | `{overlay.get('runtime_mission_goal_met')}` |",
        f"| Outcome alignment | `{overlay.get('outcome_alignment')}` |",
        "",
    ]


def _inferred_mission_semantics_section(overlay: Dict[str, Any]) -> List[str]:
    candidates = overlay.get("inferred_goal_candidates") or []
    if not candidates and not overlay.get("generic_bt_semantics_applied"):
        return []
    lines = [
        "## Inferred Mission Semantics",
        "",
        "Goal candidates inferred from metadata, blackboard, and tick records "
        "(not from fixed task templates):",
        "",
        "| Key / predicate | Source | Confidence |",
        "|-----------------|--------|------------|",
    ]
    for c in candidates[:20]:
        lines.append(
            f"| `{c.get('key')}` | `{c.get('source')}` | `{c.get('confidence')}` |"
        )
    evidence = overlay.get("evidence_summary") or {}
    if evidence.get("goal_inference_low_confidence"):
        lines.extend(
            [
                "",
                "**Warning:** No high-confidence goal candidates (confidence ≥ 0.7). "
                "Review inferred goals before trusting mission narrative.",
                "",
            ]
        )
    else:
        lines.append("")
    return lines


def _evidence_summary_section(overlay: Dict[str, Any]) -> List[str]:
    summary = overlay.get("evidence_summary")
    if not summary:
        return []
    return [
        "## Evidence Summary",
        "",
        "| Metric | Value |",
        "|--------|-------|",
        f"| Final tick | `{summary.get('final_tick')}` |",
        f"| First achievement tick | `{summary.get('first_achievement_tick')}` |",
        f"| Successful actions (timeline) | `{summary.get('successful_action_count')}` |",
        f"| Achievement entries | `{summary.get('achievement_entry_count')}` |",
        f"| Inferred goals | `{summary.get('inferred_goal_count')}` |",
        f"| High-confidence goals | `{summary.get('high_confidence_goal_count')}` |",
        f"| Unresolved failed conditions (final tick) | "
        f"`{len(summary.get('unresolved_failed_conditions') or [])}` |",
        "",
    ]


def _generalization_note_section() -> List[str]:
    return [
        "## Generalization Note",
        "",
        "This report was derived from deterministic BT execution records "
        "(`tick_records`, `structure_map`, `blackboard_state`, `blackboard_updates`) "
        "using generic semantics extraction (Phase 5F). It does not rely on "
        "hardcoded mission objects or fixed demo goals in the generic layer.",
        "",
    ]


def _achievement_timeline_section(overlay: Dict[str, Any]) -> List[str]:
    timeline = overlay.get("achievement_timeline") or []
    if not timeline:
        return [
            "## Mission Achievement Timeline",
            "",
            "*(no achievement evidence recorded in trace)*",
            "",
        ]
    lines = [
        "## Mission Achievement Timeline",
        "",
        "Chronological evidence from tick records (generic extraction):",
        "",
    ]
    by_tick: Dict[int, List[Dict[str, Any]]] = {}
    for entry in timeline:
        by_tick.setdefault(int(entry.get("tick", 0)), []).append(entry)
    for tick in sorted(by_tick):
        lines.append(f"Tick {tick}:")
        for entry in by_tick[tick]:
            node = entry.get("node")
            ev_type = entry.get("evidence_type", "event")
            meaning = entry.get("meaning") or f"`{node}` succeeded."
            lines.append(f"- [{ev_type}] {meaning}")
        lines.append("")
    return lines


def _goal_satisfaction_proof_section(overlay: Dict[str, Any]) -> List[str]:
    proof = overlay.get("goal_satisfaction_proof")
    if proof is None:
        return []
    lines = [
        "## Goal Satisfaction Proof",
        "",
        "| Predicate | Satisfied |",
        "|-----------|-----------|",
    ]
    for row in proof:
        mark = "yes" if row.get("satisfied") else "**no**"
        lines.append(f"| `{row.get('predicate')}` | {mark} |")
    lines.extend(
        [
            "",
            f"- All goal predicates satisfied: **{overlay.get('runtime_mission_goal_met')}**",
            "",
        ]
    )
    return lines


def _trace_interpretation_warning_section(overlay: Dict[str, Any]) -> List[str]:
    warning = overlay.get("trace_interpretation_warning")
    note = overlay.get("failure_centric_btrace_note")
    if not warning and not note:
        return []
    lines = ["## Trace Interpretation Warning", ""]
    if warning:
        lines.extend([str(warning), ""])
    if note:
        lines.extend([str(note), ""])
    return lines


def build_report_overlay_with_domain_semantics(
    *,
    domain_semantics: "DomainMissionSemantics",
    btrace_result: Any,
    tick_records: Optional[List[Any]],
    structure_map: Dict[str, Any],
    metadata: Dict[str, Any],
) -> Dict[str, Any]:
    """Phase 5E: delegate overlay construction to a domain plugin."""
    return domain_semantics.build_report_overlay(
        btrace_result=btrace_result,
        tick_records=tick_records or [],
        structure_map=structure_map,
        metadata=metadata,
    )


def _trace_cleaning_section(runtime_metadata: Dict[str, Any]) -> List[str]:
    if not runtime_metadata.get("runtime_trace_cleaning_applied"):
        return []
    active_ok = runtime_metadata.get("active_node_capture_success")
    stale_fail = runtime_metadata.get("stale_failure_count", 0)
    refreshed = runtime_metadata.get("refreshed_condition_count", 0)
    fallback = runtime_metadata.get("fallback_snapshot_ticks", 0)
    action_ticks = runtime_metadata.get("action_completion_ticks", 0)
    mode = runtime_metadata.get("runtime_capture_mode", "unknown")
    return [
        "## Runtime Trace Cleaning (Phase 5C)",
        "",
        "| Metric | Value |",
        "|--------|-------|",
        f"| Active-node capture used successfully (any step) | `{active_ok}` |",
        f"| Primary capture mode (last step) | `{mode}` |",
        f"| Stale FAILURE statuses corrected | `{stale_fail}` |",
        f"| Condition statuses refreshed from `condition_set` | `{refreshed}` |",
        f"| Action completion enrichment ticks | `{action_ticks}` |",
        f"| Full-tree fallback ticks | `{fallback}` |",
        "",
        "- **Active-node capture:** prefers visitor subset, then py_trees RUNNING leaves; "
        "full-tree snapshot only as fallback (`stale_status_risk=true`).",
        "- **Condition refresh:** `Is*` predicates get SUCCESS/FAILURE from current "
        "`agent.condition_set`, not stale py_trees memory.",
        "- **Action completion:** when Unity `run_script` succeeds, the matching action "
        "leaf may be recorded as SUCCESS for that step.",
        "",
    ]


def render_runtime_aware_markdown_report(
    *,
    overlay: Dict[str, Any],
    runtime_metadata: Dict[str, Any],
    goal_str: str,
    tick_records: Optional[List[Any]] = None,
    original_llm_report_path: Optional[str] = None,
    domain_semantics: Optional["DomainMissionSemantics"] = None,
) -> str:
    """Integration-layer markdown; keeps BTRACE and domain runtime perspectives visible."""
    del domain_semantics  # overlay already built via plugin when provided
    goals = list(runtime_metadata.get("runtime_goal_predicates") or [])
    cond = list(runtime_metadata.get("runtime_final_condition_set") or [])
    use_domain_proof = overlay.get("goal_satisfaction_proof") is not None
    proof = (
        overlay.get("goal_satisfaction_proof")
        if use_domain_proof
        else _goal_predicate_proof(goals, cond)
    )
    bb_snap = _last_tick_blackboard_goal_snapshot(
        tick_records, set(goals)
    )

    domain_title = overlay.get("domain_name", "runtime")
    lines = [
        f"# BTrace {domain_title.title()} Runtime-Aware Mission Report",
        "",
        "This report supplements the standard BTRACE Step 5 / LLM output. "
        "It does **not** replace the original deterministic or LLM reports.",
        "",
        "---",
        "",
    ]
    lines.extend(_authoritative_outcome_section(overlay))
    lines.extend(_inferred_mission_semantics_section(overlay))
    lines.extend(_achievement_timeline_section(overlay))
    lines.extend(_goal_satisfaction_proof_section(overlay))
    lines.extend(_evidence_summary_section(overlay))
    lines.extend(_trace_interpretation_warning_section(overlay))
    lines.extend(_generalization_note_section())

    if overlay.get("outcome_mismatch_reason"):
        lines.extend(
            [
                "### Mismatch reason",
                "",
                str(overlay["outcome_mismatch_reason"]),
                "",
            ]
        )

    if overlay.get("report_warning"):
        lines.extend(
            [
                "### Warning",
                "",
                str(overlay["report_warning"]),
                "",
            ]
        )

    lines.extend(
        [
            "## Outcome summary (legacy)",
            "",
            f"| Field | Value |",
            f"|-------|-------|",
            f"| Success source | `{overlay.get('runtime_success_source')}` |",
            "",
        ]
    )

    lines.extend(_trace_cleaning_section(runtime_metadata))
    lines.extend(_goal_scoped_filter_section(runtime_metadata))

    if (
        overlay.get("runtime_mission_goal_met")
        and overlay.get("btrace_reported_outcome") == "FAILURE"
    ):
        lines.extend(
            [
                "## Interpretation",
                "",
                "BTRACE deterministic explainer reported **FAILURE**, but VirtualHome "
                "runtime state satisfies the mission goal. For runtime evaluation, "
                f"the **authoritative outcome is {overlay.get('authoritative_outcome')}**.",
                "",
                "Early-tick FAILURE statuses on condition leaves often reflect "
                "inactive branches or stale py_trees state, not failed Unity actions.",
                "",
            ]
        )
    elif overlay.get("authoritative_outcome") == "FAILURE":
        lines.extend(
            [
                "## Interpretation",
                "",
                "VirtualHome runtime did not satisfy all goal predicates in "
                "`agent.condition_set`. BTRACE and runtime outcomes should be "
                "reviewed together.",
                "",
            ]
        )
    else:
        lines.extend(
            [
                "## Interpretation",
                "",
                "BTRACE and VirtualHome runtime outcomes agree on mission success.",
                "",
            ]
        )

    if not use_domain_proof:
        lines.extend(
            [
                "## Mission goal",
                "",
                f"Goal string: `{goal_str}`",
                "",
                "### Goal predicate proof (`goal ⊆ condition_set`)",
                "",
                "| Predicate | Satisfied in final `condition_set` |",
                "|-----------|-----------------------------------|",
            ]
        )
        for row in proof:
            pred = row.get("predicate")
            satisfied = row.get("satisfied")
            mark = "yes" if satisfied else "**no**"
            lines.append(f"| `{pred}` | {mark} |")

        lines.extend(
            [
                "",
                f"- All goal predicates satisfied: **{overlay.get('runtime_mission_goal_met')}**",
                f"- Final condition_set size: {len(cond)} predicates",
                "",
            ]
        )
    else:
        lines.extend(
            [
                "## Mission goal",
                "",
                f"Goal string: `{goal_str}`",
                "",
            ]
        )

    if bb_snap:
        lines.extend(
            [
                "### Final tick blackboard snapshot (goal keys)",
                "",
                f"Last tick index: `{bb_snap.get('tick')}`",
                "",
            ]
        )
        for pred in goals:
            val = bb_snap.get(pred, "n/a")
            lines.append(f"- `{pred}`: {val}")
        lines.append("")

    if original_llm_report_path:
        lines.extend(
            [
                "## Related artifacts",
                "",
                f"- Original BTRACE LLM report: `{original_llm_report_path}`",
                f"- Standard Step 5 explanation JSON (unchanged `mission_outcome` from explainer)",
                "",
            ]
        )

    lines.extend(
        [
            "---",
            "",
            "*Generated by Phase 5E domain-semantics-aware runtime report overlay.*",
        ]
    )
    return "\n".join(lines)
