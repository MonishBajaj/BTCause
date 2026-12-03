"""
Phase 5E.1 — Domain-aware LLM report generation (integration layer).

Parallel report path; does not modify ``LLMReportWriter`` or Explainer core.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from btrace.integrations.domain_llm_context import domain_context_to_serializable

LOGGER = logging.getLogger(__name__)

DOMAIN_AWARE_SYSTEM_PROMPT = """You are a technical report writer for BTrace runtime behavior-tree missions.
You receive BOTH standard BTrace deterministic evidence AND domain-aware runtime semantics.

PRIORITY RULES:
1. Treat ``authoritative_outcome`` and ``achievement_timeline_by_tick`` as the primary narrative
   for mission success/failure when domain semantics are present.
2. Early BTrace condition FAILURE entries often mean "not yet satisfied" — NOT mission failure.
3. Narrate successful runtime actions and conditions listed in the achievement timeline
   (use exact node names from evidence; do not invent objects not in the trace).
4. State only facts present in the evidence. Use exact node names and tick numbers.
5. Do not invent events, outcomes, or causal links.

Write markdown with EXACTLY these sections (use these headings):

## Authoritative Runtime Outcome
## Inferred Mission Semantics
## Mission Achievement Timeline
## Goal Satisfaction Proof
## Evidence Summary
## Runtime Interpretation Notes
## Deterministic BTRACE Perspective
## Generalization Note

Under Mission Achievement Timeline, use grouped tick bullets like:
Tick N:
- node_name succeeded.

Include a final tick note when goal predicates are satisfied if evidence shows goal_met=true.
"""


def render_domain_aware_llm_report_deterministic(
    domain_context: Dict[str, Any],
    *,
    goal_str: Optional[str] = None,
) -> str:
    """Deterministic domain-aware report (no API call)."""
    outcome = domain_context.get("domain_outcome") or {}
    lines = [
        "# BTrace Domain-Aware Mission Report",
        "",
        "This report supplements the standard BTRACE Step 5 LLM output using "
        "domain mission semantics. The original `step5_llm_report.md` is unchanged.",
        "",
        "---",
        "",
        "## Authoritative Runtime Outcome",
        "",
        "| Field | Value |",
        "|-------|-------|",
        f"| BTRACE reported outcome | `{outcome.get('btrace_reported_outcome')}` |",
        f"| Runtime mission outcome | `{outcome.get('runtime_mission_outcome')}` |",
        f"| **Authoritative outcome** | **`{outcome.get('authoritative_outcome')}`** |",
        f"| Outcome alignment | `{outcome.get('outcome_alignment')}` |",
        f"| Goal met | `{outcome.get('runtime_mission_goal_met')}` |",
        "",
    ]
    if outcome.get("outcome_mismatch_reason"):
        lines.extend(
            [
                f"**Mismatch reason:** {outcome['outcome_mismatch_reason']}",
                "",
            ]
        )

    candidates = domain_context.get("inferred_goal_candidates") or []
    lines.extend(["## Inferred Mission Semantics", ""])
    if candidates:
        lines.extend(
            [
                "| Key | Source | Confidence |",
                "|-----|--------|------------|",
            ]
        )
        for c in candidates[:15]:
            lines.append(
                f"| `{c.get('key')}` | `{c.get('source')}` | `{c.get('confidence')}` |"
            )
    else:
        lines.append("*(no goal candidates inferred)*")
    lines.append("")

    lines.extend(["## Mission Achievement Timeline", ""])
    grouped = domain_context.get("achievement_timeline_by_tick") or []
    if not grouped:
        lines.append("*(no mission-relevant SUCCESS actions in achievement timeline)*")
    else:
        for block in grouped:
            tick = block.get("tick")
            lines.append(f"Tick {tick}:")
            for ev in block.get("events") or []:
                lines.append(f"- {ev}")
            lines.append("")

    summary = domain_context.get("evidence_summary") or {}
    if summary:
        lines.extend(
            [
                "## Evidence Summary",
                "",
                f"- Final tick: `{summary.get('final_tick')}`",
                f"- First achievement tick: `{summary.get('first_achievement_tick')}`",
                f"- Successful actions: `{summary.get('successful_action_count')}`",
                "",
            ]
        )

    lines.extend(["## Goal Satisfaction Proof", ""])
    proof = domain_context.get("goal_satisfaction_proof") or []
    if proof:
        lines.extend(
            [
                "| Predicate | Satisfied |",
                "|-----------|-----------|",
            ]
        )
        for row in proof:
            mark = "yes" if row.get("satisfied") else "no"
            lines.append(f"| `{row.get('predicate')}` | {mark} |")
    else:
        lines.append("No goal satisfaction proof in domain context.")
    lines.append("")

    lines.extend(["## Runtime Interpretation Notes", ""])
    if domain_context.get("interpretation_warning"):
        lines.append(str(domain_context["interpretation_warning"]))
        lines.append("")
    lines.append(
        "- Early condition FAILURE statuses often mean preconditions were not yet satisfied."
    )
    lines.append(
        "- Stale py_trees leaf statuses may persist in tick traces while VirtualHome "
        "`condition_set` reflects true world state."
    )
    lines.append(
        "- Authoritative runtime outcome is derived from domain mission semantics "
        "(e.g. goal predicates satisfied in final simulator state)."
    )
    if domain_context.get("event_relevance_summary"):
        lines.append(f"- {domain_context['event_relevance_summary']}")
    lines.append("")

    lines.extend(["## Deterministic BTRACE Perspective", ""])
    lines.append(
        f"- BTRACE explainer mission outcome: "
        f"`{domain_context.get('btrace_mission_outcome')}`."
    )
    btrace_rc = domain_context.get("btrace_root_cause")
    if btrace_rc:
        lines.append(f"- BTRACE root cause: `{btrace_rc}`.")
    else:
        lines.append("- BTRACE root cause: none (SUCCESS path or no identified cause).")
    if domain_context.get("failure_centric_btrace_note"):
        lines.append(f"- {domain_context['failure_centric_btrace_note']}")
    gfs = domain_context.get("goal_scoped_filter_summary") or {}
    if domain_context.get("goal_scoped_filter_applied"):
        lines.append(
            f"- Goal-scoped final-tick filter applied: BTRACE outcome moved from "
            f"`{gfs.get('btrace_mission_outcome_before_filter')}` to "
            f"`{gfs.get('btrace_mission_outcome_after_filter')}` "
            f"({gfs.get('suppressed_complementary_conditions_count', 0)} "
            "complementary failures suppressed)."
        )
    if goal_str:
        lines.extend(["", f"Mission goal string: `{goal_str}`", ""])

    lines.extend(
        [
            "## Generalization Note",
            "",
            "Derived from generic BT semantics extraction (tick_records, structure_map, "
            "blackboard), not fixed task-specific hardcoded templates.",
            "",
            "---",
            "",
            "*Generated by Phase 5E.1/5F domain-aware report overlay (integration layer).*",
        ]
    )
    return "\n".join(lines)


def generate_domain_aware_llm_report(
    *,
    domain_context: Dict[str, Any],
    openai_api_key: Optional[str] = None,
    model: str = "gpt-4o-mini",
    goal_str: Optional[str] = None,
) -> str:
    """
    Produce domain-aware markdown report.

    Uses OpenAI when ``openai_api_key`` is set; otherwise deterministic renderer.
    Does not modify ``LLMReportWriter``.
    """
    if not domain_context.get("domain_semantics_applied"):
        return render_domain_aware_llm_report_deterministic(domain_context, goal_str=goal_str)

    if not openai_api_key:
        return render_domain_aware_llm_report_deterministic(domain_context, goal_str=goal_str)

    try:
        OpenAI = __import__("openai").OpenAI
        client = OpenAI(api_key=openai_api_key)
        payload = domain_context_to_serializable(domain_context)
        user_prompt = (
            "Write the domain-aware mission report from this evidence.\n\n"
            f"## Goal string\n{goal_str or '(not provided)'}\n\n"
            "## DomainAwareContext\n"
            + json.dumps(payload, indent=2, default=str)
        )
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": DOMAIN_AWARE_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.2,
            max_tokens=4000,
        )
        content = response.choices[0].message.content
        if content:
            return content
        LOGGER.warning("Domain-aware LLM returned empty content; using deterministic report.")
    except Exception as exc:
        LOGGER.exception("Domain-aware LLM generation failed: %s", exc)

    return render_domain_aware_llm_report_deterministic(domain_context, goal_str=goal_str)
