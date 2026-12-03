"""
Phase 5G — Goal-free markdown report from generic BT semantics.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


def render_generic_runtime_report(
    *,
    generic_semantics: Dict[str, Any],
    metadata: Optional[Dict[str, Any]] = None,
    btrace_mission_outcome: Optional[str] = None,
) -> str:
    """Render evidence-based runtime report without domain-specific goal strings."""
    metadata = metadata or {}
    goals = generic_semantics.get("inferred_goal_candidates") or []
    timeline = generic_semantics.get("achievement_timeline") or []
    inferred = generic_semantics.get("inferred_outcome") or {}
    evidence_summary = generic_semantics.get("evidence_summary") or {}
    unresolved = evidence_summary.get("unresolved_failed_conditions") or []

    lines = [
        "# Generic BT Runtime Report (Phase 5G)",
        "",
        "Evidence-based inference from tick records, structure map, and blackboard. "
        "No explicit mission goal string was required.",
        "",
        "## Inferred Mission Semantics",
        "",
    ]

    if goals:
        lines.append("| Goal candidate | Confidence | Source | Evidence |")
        lines.append("|---|---:|---|---|")
        for g in goals[:20]:
            ev = str(g.get("evidence", "")).replace("|", "\\|")
            if len(ev) > 120:
                ev = ev[:117] + "..."
            lines.append(
                f"| `{g.get('key', '')}` | {g.get('confidence', 0):.3f} | "
                f"{g.get('source', '')} | {ev} |"
            )
        if len(goals) > 20:
            lines.append(f"| … | | | ({len(goals) - 20} more) |")
    else:
        lines.append("_No goal candidates inferred with sufficient confidence._")

    lines.extend(
        [
            "",
            "## Inferred Outcome",
            "",
            f"- **Outcome:** `{inferred.get('inferred_outcome', 'UNKNOWN')}`",
            f"- **Confidence:** {inferred.get('confidence', 0):.3f}",
        ]
    )
    if btrace_mission_outcome:
        lines.append(f"- **BTRACE reported:** `{btrace_mission_outcome}`")
    lines.append("")
    lines.append("**Evidence:**")
    for ev in inferred.get("evidence") or []:
        lines.append(f"- {ev}")
    warns = inferred.get("warnings") or []
    if warns:
        lines.append("")
        lines.append("**Warnings:**")
        for w in warns:
            lines.append(f"- `{w}`")

    lines.extend(["", "## Achievement Timeline", ""])
    if timeline:
        lines.append("| Tick | Node | Type | Evidence | Confidence | Meaning |")
        lines.append("|---:|---|---|---|---:|---|")
        for e in timeline:
            meaning = str(e.get("meaning", "")).replace("|", "\\|")
            lines.append(
                f"| {e.get('tick')} | `{e.get('node')}` | {e.get('node_type')} | "
                f"{e.get('evidence_type')} | {e.get('confidence', 0):.3f} | {meaning} |"
            )
    else:
        lines.append("_No achievement events recorded._")

    lines.extend(["", "## Unresolved Failures", ""])
    if unresolved:
        for u in unresolved:
            lines.append(
                f"- Tick {u.get('tick')}: `{u.get('node')}` ({u.get('relevance')})"
            )
    else:
        final_fails = inferred.get("final_failures") or []
        if final_fails:
            for f in final_fails:
                lines.append(
                    f"- Tick {f.get('tick')}: `{f.get('node')}` "
                    f"({f.get('node_type')}, relevance={f.get('relevance')})"
                )
        else:
            lines.append("_No mission-relevant unresolved failures on final tick._")

    if metadata.get("stale_status_risk"):
        lines.append("")
        lines.append(
            "> **Note:** Stale py_trees leaf statuses may appear as FAILURE while "
            "blackboard/world state has progressed. Prefer achievement timeline and "
            "inferred outcome confidence when they disagree with raw final-tick FAILURE."
        )

    lines.extend(
        [
            "",
            "## Evidence Sources Used",
            "",
            "- `tick_records` — per-tick node_events, control_flow",
            "- `structure_map` — BT node types and depth",
            "- `blackboard_state` — final tick snapshot",
            "- `blackboard_updates` — false→true transitions",
            "- `blackboard_reads` — when present in records",
        ]
    )
    if metadata:
        optional_keys = [
            k
            for k in (
                "scenario",
                "btml_path",
                "runtime_steps_executed",
                "generated_at_utc",
            )
            if k in metadata
        ]
        if optional_keys:
            lines.append("- `runtime metadata` — optional context only (not required goals)")
            for k in optional_keys:
                lines.append(f"  - `{k}`: `{metadata.get(k)}`")

    lines.append("")
    lines.append(
        f"_Semantics source: `{generic_semantics.get('semantics_source', 'generic')}`; "
        f"mode: `{generic_semantics.get('inference_mode', 'goal_free')}`._"
    )
    return "\n".join(lines) + "\n"
