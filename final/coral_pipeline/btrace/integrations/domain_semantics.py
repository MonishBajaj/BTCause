"""
Phase 5E — Domain mission semantics plugin interface (integration layer).

Domain-specific outcome, achievement timeline, and report overlays live in plugins
(e.g. VirtualHome, Nav2). BTRACE core remains domain-agnostic.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional


class DomainMissionSemantics(ABC):
    """Plugin contract for domain-aware runtime mission reporting."""

    @property
    @abstractmethod
    def domain_name(self) -> str:
        """Short identifier, e.g. ``virtualhome``, ``nav2``."""

    @abstractmethod
    def compute_outcome(
        self,
        *,
        tick_records: List[Any],
        structure_map: Dict[str, Any],
        metadata: Dict[str, Any],
        btrace_mission_outcome: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Return outcome fields including ``authoritative_outcome`` when known."""

    @abstractmethod
    def build_achievement_timeline(
        self,
        *,
        tick_records: List[Any],
        structure_map: Dict[str, Any],
        metadata: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Chronological mission-relevant SUCCESS events for reporting."""

    @abstractmethod
    def classify_event_relevance(
        self,
        event: Dict[str, Any],
        metadata: Dict[str, Any],
    ) -> str:
        """
        Label a single node event for filtering / analytics.

        Expected labels include: ``goal_achievement``, ``supporting_action``,
        ``non_goal_condition``, ``failure_signal``, ``noise_or_stale``.
        """

    @abstractmethod
    def build_report_overlay(
        self,
        *,
        btrace_result: Any,
        tick_records: List[Any],
        structure_map: Dict[str, Any],
        metadata: Dict[str, Any],
    ) -> Dict[str, Any]:
        """Full domain overlay for matrix, metadata, and markdown reports."""

    def count_event_relevance(
        self,
        *,
        tick_records: List[Any],
        metadata: Dict[str, Any],
    ) -> Dict[str, int]:
        """Aggregate ``classify_event_relevance`` over all tick node events."""
        counts: Dict[str, int] = {}
        for rec in tick_records:
            tick = getattr(rec, "tick", None)
            for ev in getattr(rec, "node_events", []) or []:
                event = {
                    "tick": tick,
                    "node_name": getattr(ev, "node_name", ""),
                    "node_type": getattr(ev, "node_type", ""),
                    "status": getattr(ev, "status", ""),
                }
                label = self.classify_event_relevance(event, metadata)
                counts[label] = counts.get(label, 0) + 1
        return counts

    def build_domain_semantics_export(
        self,
        *,
        btrace_result: Any,
        tick_records: List[Any],
        structure_map: Dict[str, Any],
        metadata: Dict[str, Any],
        domain_aware_report_generated: bool = False,
    ) -> Dict[str, Any]:
        """JSON-serializable bundle for ``*_domain_semantics.json`` exports."""
        overlay = self.build_report_overlay(
            btrace_result=btrace_result,
            tick_records=tick_records,
            structure_map=structure_map,
            metadata=metadata,
        )
        return {
            "domain_name": self.domain_name,
            "authoritative_outcome": overlay.get("authoritative_outcome"),
            "btrace_reported_outcome": overlay.get("btrace_reported_outcome"),
            "runtime_mission_outcome": overlay.get("runtime_mission_outcome"),
            "achievement_timeline": overlay.get("achievement_timeline", []),
            "inferred_goal_candidates": overlay.get("inferred_goal_candidates", []),
            "evidence_summary": overlay.get("evidence_summary", {}),
            "event_relevance_counts": overlay.get("event_relevance_counts", {}),
            "goal_satisfaction_proof": overlay.get("goal_satisfaction_proof", []),
            "semantics_source": overlay.get("semantics_source"),
            "generic_bt_semantics_applied": overlay.get(
                "generic_bt_semantics_applied"
            ),
            "domain_aware_report_generated": domain_aware_report_generated,
        }
