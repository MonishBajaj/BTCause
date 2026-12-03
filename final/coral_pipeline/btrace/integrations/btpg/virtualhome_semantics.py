"""
Phase 5E/5F — VirtualHome domain plugin wrapping generic BT semantics.

VH-specific outcome uses runtime metadata when present; achievement timeline and
goal inference come from :class:`GenericBTSemantics` (no hardcoded action prefixes).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from btrace.integrations.btpg.runtime_outcome import build_outcome_alignment_overlay
from btrace.integrations.btpg.runtime_report_overlay import (
    _goal_predicate_proof,
    build_runtime_outcome_report_overlay,
)
from btrace.integrations.domain_semantics import DomainMissionSemantics
from btrace.integrations.generic_bt_semantics import (
    GenericBTSemantics,
    count_relevance_labels,
)


class VirtualHomeMissionSemantics(DomainMissionSemantics):
    """VirtualHome plugin: generic BT inference + optional VH runtime metadata for outcome."""

    def __init__(self) -> None:
        self._generic = GenericBTSemantics()

    @property
    def domain_name(self) -> str:
        return "virtualhome"

    def compute_outcome(
        self,
        *,
        tick_records: List[Any],
        structure_map: Dict[str, Any],
        metadata: Dict[str, Any],
        btrace_mission_outcome: Optional[str] = None,
    ) -> Dict[str, Any]:
        del tick_records, structure_map
        goal_met = bool(metadata.get("runtime_mission_goal_met"))
        runtime_outcome = str(
            metadata.get("runtime_mission_outcome")
            or ("SUCCESS" if goal_met else "FAILURE")
        )
        btrace_out = str(
            btrace_mission_outcome
            or metadata.get("btrace_reported_outcome")
            or "UNKNOWN"
        )
        if goal_met:
            authoritative = "SUCCESS"
        else:
            authoritative = btrace_out

        alignment = build_outcome_alignment_overlay(
            btrace_reported_outcome=btrace_out,
            runtime_mission_outcome=runtime_outcome,
            runtime_mission_goal_met=goal_met,
        )
        return {
            "domain_name": self.domain_name,
            "runtime_mission_goal_met": goal_met,
            "runtime_mission_outcome": runtime_outcome,
            "btrace_reported_outcome": btrace_out,
            "authoritative_outcome": authoritative,
            "outcome_alignment": alignment.get("outcome_alignment"),
            "outcome_mismatch_reason": alignment.get("outcome_mismatch_reason"),
            "runtime_success_source": metadata.get(
                "runtime_success_source", "virtualhome_condition_set"
            ),
        }

    def classify_event_relevance(
        self,
        event: Dict[str, Any],
        metadata: Dict[str, Any],
    ) -> str:
        goals = self._generic.infer_goal_candidates([], {}, metadata)
        label = self._generic.classify_event_relevance(
            event,
            goals,
            [],
            {},
        )
        mapping = {
            "goal_candidate": "goal_achievement",
            "achievement_action": "supporting_action",
            "supporting_action": "supporting_action",
            "failed_condition": "failure_signal",
            "non_goal_condition": "noise_or_stale",
            "stale_or_inactive": "noise_or_stale",
            "unknown": "non_goal_condition",
        }
        return mapping.get(label, label)

    def build_achievement_timeline(
        self,
        *,
        tick_records: List[Any],
        structure_map: Dict[str, Any],
        metadata: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        goals = self._generic.infer_goal_candidates(
            tick_records, structure_map, metadata
        )
        return self._generic.build_achievement_timeline(
            tick_records, structure_map, goals
        )

    def _goal_satisfaction_proof(
        self,
        metadata: Dict[str, Any],
        goal_candidates: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        explicit = list(metadata.get("runtime_goal_predicates") or [])
        if explicit:
            return _goal_predicate_proof(
                explicit,
                list(metadata.get("runtime_final_condition_set") or []),
            )
        return [
            {
                "predicate": c["key"],
                "satisfied": c.get("confidence", 0) >= 0.7,
                "source": c.get("source"),
                "confidence": c.get("confidence"),
            }
            for c in goal_candidates
            if c.get("confidence", 0) >= 0.5
        ]

    def build_report_overlay(
        self,
        *,
        btrace_result: Any,
        tick_records: List[Any],
        structure_map: Dict[str, Any],
        metadata: Dict[str, Any],
    ) -> Dict[str, Any]:
        explanation = getattr(btrace_result, "explanation", None)
        legacy_overlay = build_runtime_outcome_report_overlay(
            explanation, metadata, tick_records
        )
        generic_bundle = self._generic.build_full_semantics(
            tick_records, structure_map, metadata
        )
        goal_candidates = generic_bundle["inferred_goal_candidates"]
        achievement_timeline = generic_bundle["achievement_timeline"]
        relevance_counts = self.count_event_relevance_with_structure(
            tick_records=tick_records,
            structure_map=structure_map,
            metadata=metadata,
        )
        goal_proof = self._goal_satisfaction_proof(metadata, goal_candidates)

        warning = (
            "Early tick FAILURE statuses on condition leaves often mean "
            "'not yet satisfied' or inactive branches, not a failed mission. "
            "Achievement timeline and goals are inferred from tick_records, "
            "structure_map, and blackboard evidence (Phase 5F generic extraction)."
        )
        failure_centric_note: Optional[str] = None
        if legacy_overlay.get("btrace_reported_outcome") != legacy_overlay.get(
            "authoritative_outcome"
        ):
            failure_centric_note = (
                "BTRACE reported outcome differs from domain authoritative outcome. "
                "Prefer authoritative_outcome and the achievement timeline derived "
                "from execution records."
            )

        return {
            **legacy_overlay,
            **generic_bundle,
            "domain_name": self.domain_name,
            "achievement_timeline": achievement_timeline,
            "goal_satisfaction_proof": goal_proof,
            "event_relevance_counts": relevance_counts,
            "trace_interpretation_warning": warning,
            "failure_centric_btrace_note": failure_centric_note,
            "domain_semantics_applied": True,
            "report_overlay_applied": True,
            "generic_bt_semantics_applied": True,
        }

    def count_event_relevance_with_structure(
        self,
        *,
        tick_records: List[Any],
        structure_map: Dict[str, Any],
        metadata: Dict[str, Any],
    ) -> Dict[str, int]:
        goals = self._generic.infer_goal_candidates(
            tick_records, structure_map, metadata
        )
        return count_relevance_labels(tick_records, goals, structure_map)
