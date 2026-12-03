"""
Phase 5E.1 — Domain-aware LLM context augmentation (integration layer).

Augments standard BTRACE pipeline context with domain semantics without
modifying core Explainer or LLMReportWriter.
"""

from __future__ import annotations

from dataclasses import is_dataclass
from typing import Any, Dict, List, Optional

from btrace.integrations.domain_semantics import DomainMissionSemantics
from btrace.step5_explanation.explainer import PipelineContextBuilder


def _build_btrace_pipeline_context(
    *,
    explanation: Any,
    tick_records: List[Any],
    patterns: List[Any],
    changepoints: List[Any],
    causal_graph: Any,
    causality_results: List[Any],
    chain_ordering: Any,
) -> Dict[str, Any]:
    if explanation is not None and is_dataclass(explanation):
        return PipelineContextBuilder().build_context(
            mission_explanation=explanation,
            tick_records=tick_records,
            patterns=patterns,
            changepoints=changepoints,
            dataflow_result=None,
            causal_graph_result=causal_graph,
            causality_results=causality_results,
            chain_ordering=chain_ordering,
        )
    return {
        "mission_summary": {
            "mission_outcome": getattr(explanation, "mission_outcome", None)
            if explanation
            else None,
        },
        "tick_summary": {
            "tick_count": len(tick_records),
            "first_failure_tick": next(
                (
                    rec.tick
                    for rec in tick_records
                    for ev in rec.node_events
                    if ev.status == "FAILURE"
                ),
                None,
            ),
        },
        "temporal_patterns": [],
        "changepoints": [],
        "causal_graph_edges": [],
        "causality_verdicts": [],
        "chain_ordering": {},
    }


def format_achievement_timeline_by_tick(
    achievement_timeline: List[Dict[str, Any]],
    *,
    include_goal_summary: bool = True,
    goal_met: Optional[bool] = None,
    final_tick: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Group achievement entries by tick for concise LLM consumption."""
    by_tick: Dict[int, List[str]] = {}
    for entry in achievement_timeline:
        tick = int(entry.get("tick", 0))
        node = str(entry.get("node", entry.get("node_name", "")))
        line = str(entry.get("meaning") or f"{node} succeeded.")
        by_tick.setdefault(tick, []).append(line)

    grouped: List[Dict[str, Any]] = []
    for tick in sorted(by_tick):
        grouped.append(
            {
                "tick": tick,
                "events": by_tick[tick],
            }
        )

    if include_goal_summary and goal_met and final_tick is not None:
        grouped.append(
            {
                "tick": final_tick,
                "events": ["Mission goal predicates satisfied."],
            }
        )
    return grouped


def build_event_relevance_summary(
    event_relevance_counts: Dict[str, int],
) -> str:
    if not event_relevance_counts:
        return "No event relevance counts available."
    parts = [f"{k}={v}" for k, v in sorted(event_relevance_counts.items())]
    return (
        "Event relevance labels across all tick node_events: " + ", ".join(parts) + "."
    )


def build_domain_aware_llm_context(
    *,
    btrace_result: Any,
    tick_records: List[Any],
    structure_map: Dict[str, Any],
    metadata: Dict[str, Any],
    domain_semantics: Optional[DomainMissionSemantics] = None,
    report_overlay: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Preserve original BTRACE context and augment with domain semantics when available.
    """
    explanation = getattr(btrace_result, "explanation", None)
    patterns = getattr(btrace_result, "patterns", []) or []
    changepoints = getattr(btrace_result, "changepoints", []) or []
    causal_graph = getattr(btrace_result, "causal_graph", None)
    causality_results = getattr(btrace_result, "causality_results", []) or []
    chain_ordering = getattr(btrace_result, "chain_ordering", None)

    base_context = _build_btrace_pipeline_context(
        explanation=explanation,
        tick_records=tick_records,
        patterns=patterns,
        changepoints=changepoints,
        causal_graph=causal_graph,
        causality_results=causality_results,
        chain_ordering=chain_ordering,
    )

    context: Dict[str, Any] = {
        "btrace_pipeline_context": base_context,
        "btrace_mission_outcome": (
            getattr(explanation, "mission_outcome", None) if explanation else None
        ),
        "btrace_root_cause": (
            getattr(explanation, "root_cause", None) if explanation else None
        ),
        "btrace_timeline": (
            getattr(explanation, "timeline", None) if explanation else None
        ),
    }

    if domain_semantics is None and report_overlay is None:
        context["domain_semantics_applied"] = False
        return context

    overlay = report_overlay
    if overlay is None and domain_semantics is not None:
        overlay = domain_semantics.build_report_overlay(
            btrace_result=btrace_result,
            tick_records=tick_records,
            structure_map=structure_map,
            metadata=metadata,
        )

    if not overlay:
        context["domain_semantics_applied"] = False
        return context

    achievement = overlay.get("achievement_timeline") or []
    final_tick = None
    if tick_records:
        final_tick = max(getattr(r, "tick", 0) for r in tick_records)

    grouped_timeline = format_achievement_timeline_by_tick(
        achievement,
        include_goal_summary=bool(overlay.get("runtime_mission_goal_met")),
        goal_met=bool(overlay.get("runtime_mission_goal_met")),
        final_tick=final_tick,
    )

    relevance_counts = overlay.get("event_relevance_counts") or {}

    context["domain_semantics_applied"] = True
    context["domain_name"] = overlay.get("domain_name")
    context["domain_outcome"] = {
        "authoritative_outcome": overlay.get("authoritative_outcome"),
        "runtime_mission_outcome": overlay.get("runtime_mission_outcome"),
        "btrace_reported_outcome": overlay.get("btrace_reported_outcome"),
        "outcome_alignment": overlay.get("outcome_alignment"),
        "outcome_mismatch_reason": overlay.get("outcome_mismatch_reason"),
        "runtime_mission_goal_met": overlay.get("runtime_mission_goal_met"),
    }
    context["achievement_timeline"] = achievement
    context["achievement_timeline_by_tick"] = grouped_timeline
    context["inferred_goal_candidates"] = overlay.get("inferred_goal_candidates", [])
    context["evidence_summary"] = overlay.get("evidence_summary", {})
    context["semantics_source"] = overlay.get("semantics_source")
    context["generic_bt_semantics_applied"] = overlay.get(
        "generic_bt_semantics_applied"
    )
    context["goal_satisfaction_proof"] = overlay.get("goal_satisfaction_proof", [])
    context["event_relevance_summary"] = build_event_relevance_summary(relevance_counts)
    context["event_relevance_counts"] = relevance_counts
    context["interpretation_warning"] = overlay.get("trace_interpretation_warning")
    context["failure_centric_btrace_note"] = overlay.get("failure_centric_btrace_note")
    context["goal_scoped_filter_applied"] = metadata.get("goal_scoped_filter_applied")
    context["goal_scoped_filter_summary"] = {
        "suppressed_complementary_conditions_count": metadata.get(
            "suppressed_complementary_conditions_count"
        ),
        "btrace_mission_outcome_before_filter": metadata.get(
            "btrace_mission_outcome_before_filter"
        ),
        "btrace_mission_outcome_after_filter": metadata.get(
            "btrace_mission_outcome_after_filter"
        ),
    }

    if explanation is not None:
        context["btrace_node_summaries_sample"] = (
            getattr(explanation, "node_summaries", [])[:15]
        )

    return context


def domain_context_to_serializable(context: Dict[str, Any]) -> Dict[str, Any]:
    """JSON-safe copy for LLM prompts."""
    import json

    return json.loads(json.dumps(context, default=str))
