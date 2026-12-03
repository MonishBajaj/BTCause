"""Prompt-2: hypothesis → intervention planning and intervention admissibility.

Centralizes EXISTING mapping policy. Introduces no new kinds, no repair search,
and no causal evaluation. Symbolic Phase-10 labels remain a separate backend.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence

from btrace.shared.causal_evidence import CausalEvidenceEntry
from btrace.shared.executable_replay import (
    INT_ENV_INIT_REPAIR,
    INT_ENSURE_STATE_BEFORE_BEHAVIOR,
    INT_INSERT_BEHAVIOR,
    INT_ORDER,
    INT_REACHABILITY,
    INT_REBIND_PARAMETER,
    INT_REMOVE_EFFECT_FAULT,
    INT_REMOVE_EXECUTION_FAULT,
    INT_REMOVE_NODE,
    INT_REPLACE_BEHAVIOR,
    INT_STATE_INIT_REPAIR,
    INT_UNSUPPORTED,
    ReplayIntervention,
    SUPPORTED_INTERVENTION_KINDS,
    _mapping_or_attr,
)
from btrace.shared.temporal_counterfactual import (
    ANCHOR_BEFORE_BEHAVIOR,
    WRITE_ADMISSIBLE,
    WRITE_DERIVED,
    WRITE_READ_ONLY,
    WRITE_UNKNOWN,
    resolve_writability,
)
from btrace.shared.semantic_causality import (
    VAR_BEHAVIOR_EFFECT_REALIZATION,
    VAR_BEHAVIOR_EXECUTED,
    VAR_BEHAVIOR_ORDER,
    VAR_BEHAVIOR_OUTCOME,
    VAR_BEHAVIOR_PARAMETER,
    VAR_BEHAVIOR_PRESENCE,
    VAR_BEHAVIOR_REACHABILITY,
    VAR_BEHAVIOR_SELECTION,
    VAR_ENVIRONMENT_STATE,
    VAR_STATE_VALUE,
)
from btrace.shared.semantic_fault import (
    HYP_EFFECT,
    HYP_ENV,
    HYP_EXECUTION,
    HYP_MID_RUN_STATE_LOSS,
    HYP_MISSING,
    HYP_ORDER,
    HYP_PARAM,
    HYP_REACH,
    HYP_STATE,
    HYP_SUBSTITUTION,
    HYP_UNEXPECTED_STRUCTURE,
    HYP_UNMODELED,
    SemanticFaultHypothesis,
)

# ---------------------------------------------------------------------------
# Canonical hyp → replay kind (existing Prompt-1 behavior)
# ---------------------------------------------------------------------------

HYP_TO_REPLAY_KIND: Dict[str, str] = {
    HYP_EXECUTION: INT_REMOVE_EXECUTION_FAULT,
    HYP_EFFECT: INT_REMOVE_EFFECT_FAULT,
    HYP_STATE: INT_STATE_INIT_REPAIR,
    HYP_ENV: INT_ENV_INIT_REPAIR,
    HYP_MISSING: INT_INSERT_BEHAVIOR,
    HYP_SUBSTITUTION: INT_REPLACE_BEHAVIOR,
    HYP_PARAM: INT_REBIND_PARAMETER,
    HYP_REACH: INT_REACHABILITY,
    HYP_ORDER: INT_ORDER,
    HYP_UNMODELED: INT_UNSUPPORTED,
    HYP_MID_RUN_STATE_LOSS: INT_ENSURE_STATE_BEFORE_BEHAVIOR,
    HYP_UNEXPECTED_STRUCTURE: INT_REMOVE_NODE,
}

# Documentation of existing symbolic backend labels (not renamed in Prompt-2).
HYP_TO_SYMBOLIC_INTERVENTION_TYPE: Dict[str, str] = {
    HYP_EXECUTION: "BEHAVIOR_SUCCESS",
    HYP_EFFECT: "EFFECT_REPAIR",
    HYP_STATE: "STATE_REPAIR",
    HYP_ENV: "ENVIRONMENT_REPAIR",
    HYP_MISSING: "InsertAndExecuteBehavior",
    HYP_SUBSTITUTION: "ReplaceBehavior",
    HYP_PARAM: "PARAMETER_REBIND",
    HYP_REACH: "SYMBOLIC_REACHABILITY_REPAIR",
    HYP_ORDER: "ORDER_REPAIR",
    HYP_UNMODELED: "UNSUPPORTED",
    HYP_MID_RUN_STATE_LOSS: "ENSURE_STATE_BEFORE_BEHAVIOR",
    HYP_UNEXPECTED_STRUCTURE: "RemoveNode",
}

PLAN_STATUS_PLANNED = "PLANNED"
PLAN_STATUS_UNSUPPORTED = "UNSUPPORTED"
PLAN_STATUS_EMPTY = "EMPTY"

ADM_ADMISSIBLE = "ADMISSIBLE"
ADM_AMBIGUOUS = "AMBIGUOUS"
ADM_UNSUPPORTED = "UNSUPPORTED"
ADM_REJECTED = "REJECTED"


def _plan_metadata(
    *,
    hyp_type: Optional[str],
    hypothesis_id: Optional[str] = None,
    **extra: Any,
) -> Dict[str, Any]:
    meta: Dict[str, Any] = {
        "translation_source": "hypothesis_intervention_planner",
        "planner": "HypothesisInterventionPlanner",
    }
    if hyp_type is not None:
        meta["hypothesis_type"] = hyp_type
    if hypothesis_id:
        meta["hypothesis_id"] = hypothesis_id
    for key, value in extra.items():
        if value is not None:
            meta[key] = value
    return meta


def _sequence_metadata_from_hyp(hyp: Optional[SemanticFaultHypothesis]) -> Dict[str, Any]:
    if hyp is None:
        return {}
    ev = hyp.evidence or {}
    meta: Dict[str, Any] = {}
    for key in (
        "parent_name",
        "sequence_parent_name",
        "behavior_a",
        "behavior_b",
        "behavior_a_child_index",
        "behavior_b_child_index",
    ):
        if ev.get(key) is not None:
            meta[key] = ev.get(key)
    control_ctx = ev.get("control_context")
    if not control_ctx:
        for v2 in ev.get("v2_dependency_support") or []:
            if not isinstance(v2, Mapping):
                continue
            observed = v2.get("observed_relation") or {}
            if isinstance(observed, Mapping) and observed.get("control_context"):
                control_ctx = observed.get("control_context")
                break
    if control_ctx:
        meta["sequence_control_context"] = dict(control_ctx)
    return meta


@dataclass
class InterventionPlanResult:
    """Minimal planner result wrapping canonical ReplayIntervention proposals."""

    hypothesis_id: Optional[str]
    hypothesis_type: Optional[str]
    proposals: List[ReplayIntervention] = field(default_factory=list)
    planning_status: str = PLAN_STATUS_EMPTY
    reason: str = ""
    symbolic_intervention_type: Optional[str] = None

    @property
    def primary_proposal(self) -> Optional[ReplayIntervention]:
        return self.proposals[0] if self.proposals else None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "hypothesis_id": self.hypothesis_id,
            "hypothesis_type": self.hypothesis_type,
            "proposals": [p.to_dict() for p in self.proposals],
            "planning_status": self.planning_status,
            "reason": self.reason,
            "symbolic_intervention_type": self.symbolic_intervention_type,
        }


@dataclass
class InterventionAdmissibilityResult:
    status: str
    reason: str = ""
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "reason": self.reason,
            "details": dict(self.details),
        }


class HypothesisInterventionPlanner:
    """Deterministic hyp → canonical ReplayIntervention mapping (no search)."""

    def plan(
        self,
        hyp: Optional[SemanticFaultHypothesis] = None,
        *,
        entry: Optional[CausalEvidenceEntry] = None,
        counterfactual: Optional[Any] = None,
        causal_variables: Optional[Sequence[Mapping[str, Any]]] = None,
        counterfactual_by_id: Optional[Mapping[str, Any]] = None,
        hypotheses: Optional[Mapping[str, Any]] = None,
    ) -> InterventionPlanResult:
        """Plan from a hypothesis and/or ledger entry.

        Does not accept planted expected causes or mission/replay outcomes.
        """
        if entry is not None and hyp is None and hypotheses and entry.hypothesis_id:
            hyp = hypotheses.get(entry.hypothesis_id)
        if entry is not None and counterfactual is None and counterfactual_by_id and entry.hypothesis_id:
            counterfactual = counterfactual_by_id.get(entry.hypothesis_id)

        hyp_type = None
        hyp_id = None
        subject = None
        if entry is not None:
            hyp_type = (entry.metadata or {}).get("hypothesis_type")
            hyp_id = entry.hypothesis_id
            subject = entry.subject
            if causal_variables is None:
                causal_variables = list(entry.causal_variables or [])
        if hyp is not None:
            hyp_id = hyp.hypothesis_id or hyp_id
            hyp_type = hyp.hypothesis_type or hyp_type
            if not subject:
                subject = hyp.subject or hyp.related_behavior

        variables = list(causal_variables or [])
        proposal = self._build_proposal(
            hyp=hyp,
            hyp_type=hyp_type,
            hyp_id=hyp_id,
            subject=subject,
            variables=variables,
            cf=counterfactual,
        )
        symbolic = HYP_TO_SYMBOLIC_INTERVENTION_TYPE.get(str(hyp_type)) if hyp_type else None
        if proposal is None:
            return InterventionPlanResult(
                hypothesis_id=hyp_id,
                hypothesis_type=hyp_type,
                proposals=[],
                planning_status=PLAN_STATUS_EMPTY,
                reason="no_proposal",
                symbolic_intervention_type=symbolic,
            )
        status = (
            PLAN_STATUS_UNSUPPORTED
            if proposal.kind == INT_UNSUPPORTED
            else PLAN_STATUS_PLANNED
        )
        reason = "unsupported" if status == PLAN_STATUS_UNSUPPORTED else "planned"
        if proposal.limitations:
            reason = ";".join(proposal.limitations) if status == PLAN_STATUS_UNSUPPORTED else reason
        return InterventionPlanResult(
            hypothesis_id=hyp_id,
            hypothesis_type=hyp_type,
            proposals=[proposal],
            planning_status=status,
            reason=reason,
            symbolic_intervention_type=symbolic,
        )

    def plan_hypothesis(
        self,
        hyp: SemanticFaultHypothesis,
        *,
        causal_variables: Optional[Sequence[Mapping[str, Any]]] = None,
        counterfactual: Optional[Any] = None,
    ) -> InterventionPlanResult:
        return self.plan(
            hyp,
            causal_variables=causal_variables,
            counterfactual=counterfactual,
        )

    def _build_proposal(
        self,
        *,
        hyp: Optional[SemanticFaultHypothesis],
        hyp_type: Optional[str],
        hyp_id: Optional[str],
        subject: Optional[str],
        variables: Sequence[Mapping[str, Any]],
        cf: Optional[Any],
    ) -> Optional[ReplayIntervention]:
        types = {v.get("variable_type") for v in variables}
        insertion_before = _mapping_or_attr(cf, "insertion_before")
        binding = dict(_mapping_or_attr(cf, "counterfactual_binding", {}) or {})
        observed = dict(_mapping_or_attr(cf, "observed_binding", {}) or {})
        related_requirement = None
        source_gap_ids = None
        if hyp is not None:
            if not binding:
                binding = dict(_mapping_or_attr(hyp, "proposed_binding", {}) or {})
            if not subject:
                subject = _mapping_or_attr(hyp, "related_behavior") or _mapping_or_attr(
                    hyp, "subject"
                )
            if hyp_type is None:
                hyp_type = _mapping_or_attr(hyp, "hypothesis_type")
            related_requirement = _mapping_or_attr(hyp, "related_requirement")
            source_gap_ids = list(_mapping_or_attr(hyp, "source_gap_ids", []) or []) or None
            ev = _mapping_or_attr(hyp, "evidence", {}) or {}
            if isinstance(ev, Mapping):
                if not observed:
                    observed = dict(ev.get("observed_binding") or {})
                if not binding:
                    binding = dict(ev.get("alternative_binding") or {})
                if not insertion_before:
                    insertion_before = ev.get("insertion_before") or ev.get("consumer")

        # Prompt-8: ONLY UNEXPECTED_STRUCTURE_CANDIDATE → REMOVE_NODE.
        # Target N is frozen on the hypothesis; planner never searches the tree.
        if hyp_type == HYP_UNEXPECTED_STRUCTURE:
            ev = {}
            if hyp is not None:
                ev = dict(_mapping_or_attr(hyp, "evidence", {}) or {})
            target = (
                ev.get("blocker_node")
                or (hyp.subject if hyp is not None else None)
                or subject
            )
            parent_name = ev.get("parent_name")
            parent_type = ev.get("parent_type")
            child_index = ev.get("child_index")
            node_type = ev.get("blocker_node_type") or "Condition"
            predicate = (
                ev.get("checked_predicate")
                or related_requirement
                or (hyp.related_requirement if hyp is not None else None)
            )
            limitations: List[str] = []
            if not target:
                limitations.append("missing_target_node")
            if not parent_name:
                limitations.append("missing_parent_identity")
            if child_index is None:
                limitations.append("missing_child_index")
            if parent_name is None and (ev.get("sibling_count") is None):
                limitations.append("AMBIGUOUS_STRUCTURAL_TARGET")
            if child_index is None or not parent_name or not target:
                limitations.append("AMBIGUOUS_STRUCTURAL_TARGET")
            kind = INT_REMOVE_NODE
            if "AMBIGUOUS_STRUCTURAL_TARGET" in limitations or not target:
                kind = INT_UNSUPPORTED
                limitations.append("remove_target_provenance_incomplete")
            return ReplayIntervention(
                kind=kind,
                subject=str(target) if target else None,
                consumer=ev.get("blocked_path")
                or (hyp.related_behavior if hyp is not None else None),
                limitations=limitations,
                provenance=[
                    "SEMANTIC_HYPOTHESIS",
                    "UNEXPECTED_STRUCTURE_CANDIDATE",
                    "REMOVE_NODE",
                ],
                metadata=_plan_metadata(
                    hyp_type=hyp_type,
                    hypothesis_id=hyp_id,
                    inferred_not_planted_restore=True,
                    related_requirement=predicate,
                    source_gap_ids=source_gap_ids,
                    target_node=target,
                    target_node_type=node_type,
                    parent_name=parent_name,
                    parent_type=parent_type,
                    child_index=child_index,
                    blocker_predicate=predicate,
                    blocked_path=ev.get("blocked_path"),
                    blocked_actions=list(ev.get("blocked_actions") or []),
                    blocked_siblings=list(ev.get("blocked_siblings") or []),
                    justification_status=ev.get("justification_status"),
                    contract_completeness=ev.get("contract_completeness"),
                    requirement_graph_hit=ev.get("requirement_graph_hit"),
                    causal_relevance=ev.get("causal_relevance"),
                    sibling_count=ev.get("sibling_count"),
                    structural_role=ev.get("structural_role"),
                    no_reference_tree=True,
                    original_world_unchanged=True,
                    original_tree_unchanged=True,
                    node_absent=True,
                    not_force_success=True,
                ),
            )

        # Prompt-6: MID_RUN_STATE_LOSS → ENSURE_STATE_BEFORE_BEHAVIOR (not STATE_INIT).
        # One hyp → ≤1 proposal; consumer/value frozen from evidence; ticks = provenance only.
        if hyp_type == HYP_MID_RUN_STATE_LOSS:
            ev = {}
            if hyp is not None:
                ev = dict(_mapping_or_attr(hyp, "evidence", {}) or {})
            pred_payload = ev.get("predicate") if isinstance(ev.get("predicate"), Mapping) else {}
            q = (
                (pred_payload or {}).get("key")
                or related_requirement
                or (hyp.subject if hyp is not None else None)
                or subject
            )
            consumer = ev.get("consumer") or (
                hyp.related_behavior if hyp is not None else None
            )
            # CF value = previously established TRUE (not enumerated).
            desired = True
            if isinstance(pred_payload, Mapping) and "value" in pred_payload:
                desired = pred_payload.get("value")
                if pred_payload.get("negated"):
                    desired = False if desired is True else desired
            limitations: List[str] = [
                "tests_absence_at_consumer_not_transition_prevention",
                "not_state_initialization_repair",
                "one_shot_before_behavior_only",
            ]
            if not q:
                limitations.append("missing_predicate")
            if not consumer:
                limitations.append("AMBIGUOUS_CONSUMER")
            if ev.get("transition_explained") is True:
                limitations.append("known_committed_delete_explains_loss")
            if ev.get("explaining_behavior"):
                limitations.append("known_committed_delete_explains_loss")
            kind = INT_ENSURE_STATE_BEFORE_BEHAVIOR
            if not q or not consumer or "known_committed_delete_explains_loss" in limitations:
                kind = INT_UNSUPPORTED
                if "known_committed_delete_explains_loss" in limitations:
                    limitations.append("temporal_repair_rejected_for_explained_delete")
                else:
                    limitations.append("mid_run_temporal_incomplete_evidence")
            return ReplayIntervention(
                kind=kind,
                subject=q,
                state_key=str(q) if q else None,
                state_value=desired,
                consumer=str(consumer) if consumer else None,
                limitations=limitations,
                provenance=[
                    "SEMANTIC_HYPOTHESIS",
                    "MID_RUN_STATE_LOSS",
                    "ENSURE_STATE_BEFORE_BEHAVIOR",
                ],
                metadata=_plan_metadata(
                    hyp_type=hyp_type,
                    hypothesis_id=hyp_id,
                    related_requirement=related_requirement,
                    source_gap_ids=source_gap_ids,
                    temporal_anchor=ANCHOR_BEFORE_BEHAVIOR,
                    last_true_tick=ev.get("last_true_tick"),
                    first_false_tick=ev.get("first_false_tick"),
                    loss_interval=ev.get("loss_interval"),
                    establishment_source=ev.get("prior_source"),
                    establishment_behavior=ev.get("establishment_behavior"),
                    transition_source=ev.get("transition_source") or "UNKNOWN",
                    candidate_delete_sources=list(
                        ev.get("candidate_delete_sources") or []
                    ),
                    state_variable_type=ev.get("state_role") or "UNKNOWN",
                    prior_value=True,
                    desired_value=desired,
                    # Raw ticks are provenance only — not the execution schedule.
                    tick_provenance_only=True,
                ),
            )

        # Prompt-4: ONLY BEHAVIOR_SUBSTITUTION_CANDIDATE → REPLACE_BEHAVIOR.
        # B is frozen on the hypothesis; planner never searches for alternatives.
        if hyp_type == HYP_SUBSTITUTION or VAR_BEHAVIOR_SELECTION in types:
            ev = {}
            if hyp is not None:
                ev = dict(_mapping_or_attr(hyp, "evidence", {}) or {})
            existing_a = (
                ev.get("existing_behavior")
                or (hyp.subject if hyp is not None else None)
                or subject
            )
            candidate_b = (
                ev.get("candidate_behavior")
                or (hyp.related_behavior if hyp is not None else None)
            )
            if not binding and hyp is not None:
                binding = dict(_mapping_or_attr(hyp, "proposed_binding", {}) or {})
            role_ev = ev.get("role_evidence") if isinstance(ev.get("role_evidence"), Mapping) else {}
            limitations: List[str] = []
            if not existing_a:
                limitations.append("missing_existing_behavior_A")
            if not candidate_b:
                limitations.append("missing_candidate_behavior_B")
            if existing_a and candidate_b and str(existing_a) == str(candidate_b):
                limitations.append("A_equals_B")
            if not binding:
                limitations.append("ungrounded_behavior_binding")
            # Condition / composite targets are never valid replace subjects.
            a_text = str(existing_a or "")
            if a_text.startswith("precondition:") or a_text.startswith("target:"):
                limitations.append("target_A_is_condition_not_action")
            if role_ev and role_ev.get("node_type") in {"Condition", "Precondition", "Target"}:
                limitations.append("target_A_is_condition_not_action")
            return ReplayIntervention(
                kind=INT_REPLACE_BEHAVIOR,
                subject=existing_a,
                replacement_behavior=str(candidate_b) if candidate_b else None,
                binding=binding,
                producer=existing_a,
                consumer=ev.get("consumer") or (role_ev or {}).get("consumer"),
                limitations=limitations,
                provenance=["SEMANTIC_HYPOTHESIS", "BEHAVIOR_SUBSTITUTION_CANDIDATE"],
                metadata=_plan_metadata(
                    hyp_type=hyp_type or HYP_SUBSTITUTION,
                    hypothesis_id=hyp_id,
                    inferred_not_planted_restore=True,
                    related_requirement=related_requirement or ev.get("required_predicate"),
                    source_gap_ids=source_gap_ids,
                    existing_behavior=existing_a,
                    candidate_behavior=candidate_b,
                    required_predicate=ev.get("required_predicate") or related_requirement,
                    consumer=ev.get("consumer") or (role_ev or {}).get("consumer"),
                    role_evidence=role_ev or None,
                    existing_behavior_schema=ev.get("existing_behavior_schema"),
                    grounding_status=ev.get("grounding_status"),
                    qualification=ev.get("qualification"),
                    diagnostics=ev.get("diagnostics"),
                    parent_name=(role_ev or {}).get("parent_name"),
                    child_index=(role_ev or {}).get("existing_child_index"),
                    existing_child_index=(role_ev or {}).get("existing_child_index"),
                    causal_frontier=ev.get("causal_frontier"),
                    disambiguation=(ev.get("diagnostics") or {}).get("disambiguation")
                    if isinstance(ev.get("diagnostics"), Mapping)
                    else None,
                ),
            )

        if VAR_BEHAVIOR_PRESENCE in types or hyp_type == HYP_MISSING:
            limitations = []
            if not insertion_before:
                limitations.append("ambiguous_insertion_location")
            if not binding:
                limitations.append("ungrounded_behavior_binding")
            return ReplayIntervention(
                kind=INT_INSERT_BEHAVIOR,
                subject=subject,
                binding=binding,
                insertion_before=insertion_before,
                limitations=limitations,
                provenance=["SEMANTIC_HYPOTHESIS", "REQUIREMENT_GRAPH"],
                metadata=_plan_metadata(
                    hyp_type=hyp_type,
                    hypothesis_id=hyp_id,
                    inferred_not_planted_restore=True,
                    related_requirement=related_requirement,
                    source_gap_ids=source_gap_ids,
                    consumer=insertion_before,
                ),
            )
        if VAR_BEHAVIOR_PARAMETER in types or hyp_type == HYP_PARAM:
            params = {
                str(v.get("parameter_name")): v.get("counterfactual_value")
                for v in variables
                if v.get("parameter_name")
            }
            if not params and binding:
                params = dict(binding)
            return ReplayIntervention(
                kind=INT_REBIND_PARAMETER,
                subject=subject,
                parameters=params,
                binding=binding,
                observed_binding=observed,
                provenance=["SEMANTIC_HYPOTHESIS", "PARAMETER_GROUNDING"],
                metadata=_plan_metadata(
                    hyp_type=hyp_type,
                    hypothesis_id=hyp_id,
                    related_requirement=related_requirement,
                    source_gap_ids=source_gap_ids,
                ),
            )
        if VAR_ENVIRONMENT_STATE in types or hyp_type == HYP_ENV:
            key = None
            value = None
            for v in variables:
                if v.get("variable_type") == VAR_ENVIRONMENT_STATE:
                    key = v.get("subject")
                    value = v.get("counterfactual_value")
                    break
            return ReplayIntervention(
                kind=INT_ENV_INIT_REPAIR,
                subject=subject,
                state_key=key or subject,
                state_value=value if value is not None else True,
                provenance=["SEMANTIC_HYPOTHESIS", "ENVIRONMENT_STATE"],
                metadata=_plan_metadata(
                    hyp_type=hyp_type,
                    hypothesis_id=hyp_id,
                    causal_role="ENVIRONMENT",
                    required_predicate=key or subject,
                    related_requirement=related_requirement,
                    source_gap_ids=source_gap_ids,
                ),
            )
        if VAR_STATE_VALUE in types or hyp_type == HYP_STATE:
            key = None
            value = None
            for v in variables:
                if v.get("variable_type") == VAR_STATE_VALUE:
                    key = v.get("subject")
                    value = v.get("counterfactual_value")
                    break
            ev: Dict[str, Any] = {}
            if hyp is not None:
                ev = dict(_mapping_or_attr(hyp, "evidence", {}) or {})
            # Zero producer candidates → orphan requirement: REMOVE_NODE the
            # consumer check. Init-repair only when a real producer exists.
            producers = list(ev.get("producer_candidates") or [])
            no_known = bool(ev.get("no_known_producer")) or (
                "producer_candidates" in ev and len(producers) == 0
            )
            if no_known:
                target = (
                    ev.get("consumer")
                    or (hyp.related_behavior if hyp is not None else None)
                    or subject
                )
                structural_unknown = ev.get("structural_unknown_candidate")
                if structural_unknown and not target:
                    target = structural_unknown
                return ReplayIntervention(
                    kind=INT_REMOVE_NODE,
                    subject=str(target) if target else None,
                    consumer=ev.get("consumer"),
                    limitations=[] if target else ["missing_orphan_precondition_target"],
                    provenance=[
                        "SEMANTIC_HYPOTHESIS",
                        "STATE_REQUIREMENT_FAILURE",
                        "NO_KNOWN_PRODUCER",
                        "REMOVE_NODE",
                    ],
                    metadata=_plan_metadata(
                        hyp_type=hyp_type,
                        hypothesis_id=hyp_id,
                        required_predicate=key or subject or related_requirement,
                        related_requirement=related_requirement,
                        source_gap_ids=source_gap_ids,
                        target_node=target,
                        target_node_type="Condition",
                        blocker_predicate=key or subject or related_requirement,
                        orphan_requirement=True,
                        no_known_producer=True,
                        producer_candidates=producers,
                        structural_unknown_candidate=structural_unknown,
                        original_world_unchanged=True,
                        original_tree_unchanged=True,
                        node_absent=True,
                        not_force_success=True,
                        inferred_not_planted_restore=True,
                    ),
                )
            return ReplayIntervention(
                kind=INT_STATE_INIT_REPAIR,
                subject=subject,
                state_key=key or subject,
                state_value=value if value is not None else True,
                provenance=["SEMANTIC_HYPOTHESIS", "STATE_REPAIR"],
                metadata=_plan_metadata(
                    hyp_type=hyp_type,
                    hypothesis_id=hyp_id,
                    required_predicate=key or subject,
                    related_requirement=related_requirement,
                    source_gap_ids=source_gap_ids,
                    producer_candidates=producers,
                    no_known_producer=False,
                ),
            )
        if VAR_BEHAVIOR_EFFECT_REALIZATION in types or hyp_type == HYP_EFFECT:
            effects = [v.get("effect_key") for v in variables if v.get("effect_key")]
            return ReplayIntervention(
                kind=INT_REMOVE_EFFECT_FAULT,
                subject=subject,
                effect_keys=[str(e) for e in effects if e],
                provenance=["SEMANTIC_HYPOTHESIS", "EFFECT_FAULT"],
                metadata=_plan_metadata(
                    hyp_type=hyp_type,
                    hypothesis_id=hyp_id,
                    related_requirement=related_requirement,
                    source_gap_ids=source_gap_ids,
                ),
            )
        if VAR_BEHAVIOR_OUTCOME in types or hyp_type == HYP_EXECUTION:
            return ReplayIntervention(
                kind=INT_REMOVE_EXECUTION_FAULT,
                subject=subject,
                provenance=["SEMANTIC_HYPOTHESIS", "EXECUTION_FAULT"],
                metadata=_plan_metadata(
                    hyp_type=hyp_type,
                    hypothesis_id=hyp_id,
                    related_requirement=related_requirement,
                    source_gap_ids=source_gap_ids,
                ),
            )
        if (
            VAR_BEHAVIOR_REACHABILITY in types
            or VAR_BEHAVIOR_EXECUTED in types
            or hyp_type == HYP_REACH
        ):
            reach_meta = _plan_metadata(
                hyp_type=hyp_type,
                hypothesis_id=hyp_id,
                related_requirement=related_requirement,
                source_gap_ids=source_gap_ids,
            )
            reach_meta.update(_sequence_metadata_from_hyp(hyp))
            return ReplayIntervention(
                kind=INT_REACHABILITY,
                subject=subject,
                insertion_before=insertion_before,
                limitations=["requires_concrete_structural_control_intervention"],
                provenance=["SEMANTIC_HYPOTHESIS"],
                metadata=reach_meta,
            )
        if VAR_BEHAVIOR_ORDER in types or hyp_type == HYP_ORDER:
            producer = None
            consumer = None
            for v in variables:
                producer = v.get("producer") or producer
                consumer = v.get("consumer") or consumer
            if hyp is not None:
                ev = _mapping_or_attr(hyp, "evidence", {}) or {}
                if isinstance(ev, Mapping):
                    producer = producer or ev.get("producer")
                    consumer = consumer or ev.get("consumer")
            order_meta = _plan_metadata(
                hyp_type=hyp_type,
                hypothesis_id=hyp_id,
                producer=producer,
                consumer=consumer,
                related_requirement=related_requirement,
                source_gap_ids=source_gap_ids,
            )
            order_meta.update(_sequence_metadata_from_hyp(hyp))
            return ReplayIntervention(
                kind=INT_ORDER,
                subject=subject,
                producer=producer,
                consumer=consumer,
                limitations=["AMBIGUOUS_ORDER_REPAIR"] if not (producer and consumer) else [],
                provenance=["SEMANTIC_HYPOTHESIS"],
                metadata=order_meta,
            )
        # Preserve Prompt-1 fallback: unsupported with no executable repair inventing.
        return ReplayIntervention(
            kind=INT_UNSUPPORTED,
            subject=subject,
            limitations=["no_translatable_causal_variable"],
            metadata=_plan_metadata(
                hyp_type=hyp_type,
                hypothesis_id=hyp_id,
                related_requirement=related_requirement,
                source_gap_ids=source_gap_ids,
            ),
        )


class InterventionAdmissibilityEvaluator:
    """Faithfulness of an intervention as a test of a hypothesis (not AC/final cause).

    Distinct from causal_evidence ledger admissibility and from Phase-16 escalation
    timing gates (AC1, symbolic SUCCESS/FAILURE, executor availability).
    """

    def evaluate(
        self,
        hyp: SemanticFaultHypothesis,
        intervention: ReplayIntervention,
        *,
        tick_records: Optional[Sequence[Any]] = None,
        writability_adapter: Optional[Any] = None,
    ) -> InterventionAdmissibilityResult:
        # Import locally to avoid circular import at module load; reuse exact predicates.
        from btrace.shared.counterfactual_escalation import _structural_replacement_required

        if intervention.kind not in SUPPORTED_INTERVENTION_KINDS:
            return InterventionAdmissibilityResult(
                ADM_UNSUPPORTED, "unknown_intervention_kind", {"kind": intervention.kind}
            )
        if intervention.kind == INT_UNSUPPORTED:
            return InterventionAdmissibilityResult(
                ADM_UNSUPPORTED,
                ";".join(intervention.limitations) or "unsupported_intervention",
                {"kind": intervention.kind},
            )
        if intervention.kind in {INT_REACHABILITY, INT_ORDER}:
            from btrace.shared.sequence_order_intervention import has_executable_sequence_plan

            if has_executable_sequence_plan(intervention):
                return InterventionAdmissibilityResult(
                    ADM_ADMISSIBLE,
                    f"kind={intervention.kind} sequence_reorder_plan",
                    {"kind": intervention.kind},
                )
            return InterventionAdmissibilityResult(
                ADM_UNSUPPORTED,
                f"kind={intervention.kind} limitations={intervention.limitations}",
                {"kind": intervention.kind, "limitations": list(intervention.limitations)},
            )
        if any("AMBIGUOUS" in x or "ungrounded" in x for x in (intervention.limitations or [])):
            return InterventionAdmissibilityResult(
                ADM_AMBIGUOUS,
                f"kind={intervention.kind} limitations={intervention.limitations}",
                {"limitations": list(intervention.limitations)},
            )

        if intervention.kind == INT_STATE_INIT_REPAIR:
            tick = (hyp.evidence or {}).get("failure_tick")
            if tick is not None and int(tick) > 0:
                return InterventionAdmissibilityResult(
                    ADM_REJECTED,
                    "REPLAY_INTERVENTION_SEMANTICS_MISMATCH",
                    {"failure_tick": tick},
                )

        if intervention.kind == INT_ENSURE_STATE_BEFORE_BEHAVIOR:
            return self._evaluate_ensure_before_behavior(
                hyp, intervention, writability_adapter=writability_adapter
            )

        if intervention.kind == INT_REMOVE_NODE:
            return self._evaluate_remove_node(hyp, intervention)

        if _structural_replacement_required(hyp, tick_records):
            # Only rejects INSERT-style tests that should have been REPLACE.
            # REPLACE_BEHAVIOR itself is the authorized structural replacement.
            if intervention.kind != INT_REPLACE_BEHAVIOR:
                return InterventionAdmissibilityResult(
                    ADM_REJECTED,
                    "STRUCTURAL_REPLACEMENT_REQUIRED",
                    {"kind": intervention.kind},
                )

        if intervention.kind == INT_REPLACE_BEHAVIOR:
            return self._evaluate_replace(hyp, intervention, tick_records=tick_records)

        return InterventionAdmissibilityResult(ADM_ADMISSIBLE, "faithful_intervention_test")

    def _evaluate_ensure_before_behavior(
        self,
        hyp: SemanticFaultHypothesis,
        intervention: ReplayIntervention,
        *,
        writability_adapter: Optional[Any] = None,
    ) -> InterventionAdmissibilityResult:
        details: Dict[str, Any] = {"kind": INT_ENSURE_STATE_BEFORE_BEHAVIOR}
        if hyp.hypothesis_type != HYP_MID_RUN_STATE_LOSS:
            return InterventionAdmissibilityResult(
                ADM_REJECTED,
                "ensure_before_behavior_requires_MID_RUN_STATE_LOSS",
                {"hypothesis_type": hyp.hypothesis_type},
            )
        ev = dict(hyp.evidence or {})
        meta = dict(intervention.metadata or {})
        q = intervention.state_key or hyp.subject or hyp.related_requirement
        consumer = intervention.consumer or ev.get("consumer") or hyp.related_behavior
        details["predicate"] = q
        details["consumer"] = consumer
        details["temporal_anchor"] = meta.get("temporal_anchor") or ANCHOR_BEFORE_BEHAVIOR
        if not q or not consumer:
            return InterventionAdmissibilityResult(
                ADM_AMBIGUOUS, "missing_predicate_or_consumer", details
            )
        if meta.get("temporal_anchor") not in (None, ANCHOR_BEFORE_BEHAVIOR):
            return InterventionAdmissibilityResult(
                ADM_REJECTED, "unsupported_temporal_anchor", details
            )
        if intervention.state_value is not True and intervention.state_value != ev.get(
            "prior_value", True
        ):
            # Desired must match previously established TRUE.
            if intervention.state_value is False:
                return InterventionAdmissibilityResult(
                    ADM_REJECTED, "desired_value_not_prior_established", details
                )
        if ev.get("transition_explained") is True or ev.get("explaining_behavior"):
            return InterventionAdmissibilityResult(
                ADM_REJECTED, "known_committed_delete_explains_loss", details
            )
        if "known_committed_delete_explains_loss" in (intervention.limitations or []):
            return InterventionAdmissibilityResult(
                ADM_REJECTED, "known_committed_delete_explains_loss", details
            )
        if ev.get("last_true_tick") is None or ev.get("first_false_tick") is None:
            return InterventionAdmissibilityResult(
                ADM_AMBIGUOUS, "missing_loss_interval_provenance", details
            )
        state_type = str(
            meta.get("state_variable_type") or ev.get("state_role") or "UNKNOWN"
        )
        details["state_variable_type"] = state_type
        write = resolve_writability(
            state_variable_type=state_type,
            predicate_key=str(q),
            adapter=writability_adapter,
            explicit_attestation=meta.get("writability_attestation"),
        )
        details["writability_attestation"] = write
        if write == WRITE_DERIVED or state_type == "DERIVED":
            return InterventionAdmissibilityResult(
                ADM_REJECTED, "derived_state_not_directly_intervenable", details
            )
        if write == WRITE_READ_ONLY:
            return InterventionAdmissibilityResult(
                ADM_REJECTED, "observable_cache_only_not_world_writable", details
            )
        if write not in WRITE_ADMISSIBLE:
            return InterventionAdmissibilityResult(
                ADM_REJECTED,
                "unknown_or_unattested_state_writability",
                details,
            )
        if write == "ENVIRONMENTAL_WRITABLE" or state_type == "ENVIRONMENTAL":
            details["classification"] = "ENVIRONMENTAL_COUNTERFACTUAL"
        return InterventionAdmissibilityResult(
            ADM_ADMISSIBLE,
            "faithful_ensure_state_before_behavior_test",
            details,
        )

    def _evaluate_replace(
        self,
        hyp: SemanticFaultHypothesis,
        intervention: ReplayIntervention,
        *,
        tick_records: Optional[Sequence[Any]] = None,
    ) -> InterventionAdmissibilityResult:
        """Is ReplaceBehavior(A,B) a faithful CF test of this substitution hypothesis?"""
        details: Dict[str, Any] = {"kind": INT_REPLACE_BEHAVIOR}
        if hyp.hypothesis_type != HYP_SUBSTITUTION:
            return InterventionAdmissibilityResult(
                ADM_REJECTED,
                "replace_requires_BEHAVIOR_SUBSTITUTION_CANDIDATE",
                {"hypothesis_type": hyp.hypothesis_type},
            )
        a = intervention.subject or (hyp.evidence or {}).get("existing_behavior") or hyp.subject
        b = intervention.replacement_behavior or (hyp.evidence or {}).get("candidate_behavior") or hyp.related_behavior
        details["existing_A"] = a
        details["candidate_B"] = b
        if not a or not b:
            return InterventionAdmissibilityResult(
                ADM_AMBIGUOUS, "incomplete_A_or_B", details
            )
        if str(a) == str(b):
            return InterventionAdmissibilityResult(ADM_REJECTED, "A_equals_B", details)
        a_text = str(a)
        if a_text.startswith("precondition:") or a_text.startswith("target:"):
            return InterventionAdmissibilityResult(
                ADM_REJECTED, "target_A_is_condition_not_action", details
            )
        if any(
            x in (intervention.limitations or [])
            for x in (
                "target_A_is_condition_not_action",
                "A_equals_B",
                "missing_existing_behavior_A",
                "missing_candidate_behavior_B",
            )
        ):
            return InterventionAdmissibilityResult(
                ADM_REJECTED,
                ";".join(intervention.limitations),
                details,
            )
        if any("ungrounded" in x for x in (intervention.limitations or [])):
            return InterventionAdmissibilityResult(
                ADM_AMBIGUOUS,
                "ungrounded_replacement_B",
                details,
            )
        if not intervention.binding:
            return InterventionAdmissibilityResult(
                ADM_AMBIGUOUS, "ungrounded_replacement_B", details
            )
        # Provenance: B must come from the substitution hypothesis, not search.
        ev = hyp.evidence or {}
        hyp_b = ev.get("candidate_behavior") or hyp.related_behavior
        if hyp_b and str(hyp_b) != str(b):
            return InterventionAdmissibilityResult(
                ADM_REJECTED,
                "B_not_from_hypothesis_provenance",
                {**details, "hypothesis_B": hyp_b},
            )
        hyp_a = ev.get("existing_behavior") or hyp.subject
        if hyp_a and str(hyp_a) != str(a):
            return InterventionAdmissibilityResult(
                ADM_REJECTED,
                "A_not_from_hypothesis_provenance",
                {**details, "hypothesis_A": hyp_a},
            )
        # Unique identity: if role evidence marks ambiguity, reject.
        role_ev = ev.get("role_evidence") if isinstance(ev.get("role_evidence"), Mapping) else {}
        if role_ev.get("ambiguous") or role_ev.get("unique") is False:
            return InterventionAdmissibilityResult(
                ADM_AMBIGUOUS, "target_A_not_uniquely_identified", details
            )
        meta = intervention.metadata or {}
        if meta.get("target_ambiguous"):
            return InterventionAdmissibilityResult(
                ADM_AMBIGUOUS, "target_A_not_uniquely_identified", details
            )
        details["role_evidence"] = role_ev or None
        details["inferred_not_planted_restore"] = True
        return InterventionAdmissibilityResult(
            ADM_ADMISSIBLE, "faithful_substitution_replace_test", details
        )

    def _evaluate_remove_node(
        self,
        hyp: SemanticFaultHypothesis,
        intervention: ReplayIntervention,
    ) -> InterventionAdmissibilityResult:
        """Is RemoveNode(N) a faithful CF test of this structural/orphan hyp?"""
        from btrace.shared.structural_constraint import (
            JUSTIFIED_BY_CONTRACT,
            JUSTIFIED_BY_REQUIREMENT_GRAPH,
            NOT_JUSTIFIED_BY_AVAILABLE_COMPLETE_SEMANTICS,
            UNKNOWN_SEMANTIC_JUSTIFICATION,
        )

        details: Dict[str, Any] = {"kind": INT_REMOVE_NODE}
        ev = dict(hyp.evidence or {})
        meta = dict(intervention.metadata or {})
        orphan_state = (
            hyp.hypothesis_type == HYP_STATE
            and (
                bool(ev.get("no_known_producer"))
                or bool(ev.get("orphan_requirement"))
                or bool(meta.get("orphan_requirement"))
                or bool(meta.get("no_known_producer"))
                or (
                    "producer_candidates" in ev
                    and len(list(ev.get("producer_candidates") or [])) == 0
                )
            )
        )
        if hyp.hypothesis_type != HYP_UNEXPECTED_STRUCTURE and not orphan_state:
            return InterventionAdmissibilityResult(
                ADM_REJECTED,
                "remove_requires_UNEXPECTED_STRUCTURE_CANDIDATE",
                {"hypothesis_type": hyp.hypothesis_type},
            )
        target = (
            intervention.subject
            or meta.get("target_node")
            or ev.get("blocker_node")
            or ev.get("consumer")
            or ev.get("structural_unknown_candidate")
            or hyp.related_behavior
            or hyp.subject
        )
        parent_name = meta.get("parent_name") or ev.get("parent_name")
        parent_type = str(meta.get("parent_type") or ev.get("parent_type") or "")
        child_index = meta.get("child_index")
        if child_index is None:
            child_index = ev.get("child_index")
        node_type = str(
            meta.get("target_node_type") or ev.get("blocker_node_type") or ""
        )
        justification = str(
            meta.get("justification_status") or ev.get("justification_status") or ""
        )
        completeness = str(
            meta.get("contract_completeness") or ev.get("contract_completeness") or ""
        )
        rg_hit = meta.get("requirement_graph_hit")
        if rg_hit is None:
            rg_hit = ev.get("requirement_graph_hit")
        relevance = meta.get("causal_relevance") or ev.get("causal_relevance") or {}
        sibling_count = meta.get("sibling_count")
        if sibling_count is None:
            sibling_count = ev.get("sibling_count")

        details.update(
            {
                "target_node": target,
                "parent_name": parent_name,
                "parent_type": parent_type,
                "child_index": child_index,
                "target_node_type": node_type,
                "justification_status": justification,
                "contract_completeness": completeness,
                "requirement_graph_hit": rg_hit,
                "orphan_state_requirement": orphan_state,
            }
        )

        if not target:
            return InterventionAdmissibilityResult(
                ADM_AMBIGUOUS, "missing_target_node", details
            )
        # Orphan STATE_REQUIREMENT with zero producers: subject/consumer name is
        # enough — parent/index provenance is optional (KIOS remove matches name).
        if orphan_state:
            details["inferred_not_planted_restore"] = True
            return InterventionAdmissibilityResult(
                ADM_ADMISSIBLE,
                "faithful_orphan_state_remove_test",
                details,
            )
        if parent_name is None or child_index is None:
            return InterventionAdmissibilityResult(
                ADM_AMBIGUOUS, "target_not_uniquely_specified", details
            )
        if any(
            x in (intervention.limitations or [])
            for x in ("AMBIGUOUS_STRUCTURAL_TARGET", "missing_target_node")
        ):
            return InterventionAdmissibilityResult(
                ADM_AMBIGUOUS, "target_not_uniquely_specified", details
            )

        # Defense-in-depth justification / completeness rejects.
        if justification == JUSTIFIED_BY_CONTRACT:
            return InterventionAdmissibilityResult(
                ADM_REJECTED, "justified_by_contract", details
            )
        if justification == JUSTIFIED_BY_REQUIREMENT_GRAPH or rg_hit is True:
            return InterventionAdmissibilityResult(
                ADM_REJECTED, "justified_by_requirement_graph", details
            )
        if justification == UNKNOWN_SEMANTIC_JUSTIFICATION:
            return InterventionAdmissibilityResult(
                ADM_REJECTED, "unknown_semantic_justification", details
            )
        if justification != NOT_JUSTIFIED_BY_AVAILABLE_COMPLETE_SEMANTICS:
            return InterventionAdmissibilityResult(
                ADM_REJECTED, "justification_not_unjustified_complete", details
            )
        complete_ok = completeness in {
            "COMPLETE",
            "DECLARED_DOMAIN_MODEL",
            "SOURCE_DECLARED",
            "SOURCE_DECLARED_DOMAIN_MODEL",
        } or completeness.upper().startswith("COMPLETE")
        if not complete_ok:
            return InterventionAdmissibilityResult(
                ADM_REJECTED, "contract_completeness_not_complete", details
            )

        # Target / parent structural scope.
        nt_lower = node_type.lower()
        if nt_lower in {"action"} or str(target).startswith("action:"):
            return InterventionAdmissibilityResult(
                ADM_REJECTED, "target_is_action", details
            )
        if nt_lower in {
            "sequence",
            "selector",
            "parallel",
            "decorator",
            "fallback",
        }:
            return InterventionAdmissibilityResult(
                ADM_REJECTED, "target_is_composite", details
            )
        if nt_lower and nt_lower not in {
            "condition",
            "precondition",
            "guard",
            "target",
        }:
            # Missing type with precondition: prefix still allowed.
            if not str(target).startswith("precondition:") and not str(target).startswith(
                "target:"
            ):
                return InterventionAdmissibilityResult(
                    ADM_REJECTED, "target_not_condition", details
                )
        if parent_name is None:
            return InterventionAdmissibilityResult(ADM_REJECTED, "target_is_root", details)
        pt_lower = parent_type.lower()
        if pt_lower and pt_lower not in {"sequence"}:
            return InterventionAdmissibilityResult(
                ADM_REJECTED, "parent_not_sequence", details
            )
        if pt_lower in {"selector", "parallel", "decorator", "fallback"}:
            return InterventionAdmissibilityResult(
                ADM_REJECTED, "parent_not_sequence", details
            )

        # Empty-parent / remaining children.
        if sibling_count is not None and int(sibling_count) < 2:
            return InterventionAdmissibilityResult(
                ADM_REJECTED, "removal_would_leave_empty_parent", details
            )

        # Causal relevance of blocked path.
        if isinstance(relevance, Mapping) and relevance.get("relevant") is False:
            return InterventionAdmissibilityResult(
                ADM_REJECTED, "blocked_path_not_causally_relevant", details
            )
        if not (ev.get("blocked_actions") or meta.get("blocked_actions") or hyp.related_behavior):
            return InterventionAdmissibilityResult(
                ADM_REJECTED, "blocked_path_missing", details
            )

        # Side-effect / mutating condition defense.
        writes = list(ev.get("blackboard_writes") or meta.get("blackboard_writes") or [])
        if writes or ev.get("has_side_effects") or meta.get("has_side_effects"):
            return InterventionAdmissibilityResult(
                ADM_REJECTED, "condition_has_side_effects", details
            )
        if ev.get("writes") or meta.get("writes") or meta.get("mutating_condition"):
            return InterventionAdmissibilityResult(
                ADM_REJECTED, "condition_has_side_effects", details
            )

        # Provenance: intervention target must match hypothesis freeze.
        hyp_target = ev.get("blocker_node") or hyp.subject
        if hyp_target and str(hyp_target) != str(target):
            return InterventionAdmissibilityResult(
                ADM_REJECTED, "target_not_from_hypothesis_provenance", details
            )
        hyp_parent = ev.get("parent_name")
        if hyp_parent and parent_name and str(hyp_parent) != str(parent_name):
            return InterventionAdmissibilityResult(
                ADM_REJECTED, "parent_not_from_hypothesis_provenance", details
            )
        hyp_idx = ev.get("child_index")
        if hyp_idx is not None and child_index is not None and int(hyp_idx) != int(child_index):
            return InterventionAdmissibilityResult(
                ADM_REJECTED, "child_index_not_from_hypothesis_provenance", details
            )

        details["inferred_not_planted_restore"] = True
        details["node_absent"] = True
        details["not_force_success"] = True
        details["executor_must_support_REMOVE_NODE"] = True
        return InterventionAdmissibilityResult(
            ADM_ADMISSIBLE, "faithful_unexpected_structure_remove_test", details
        )


_DEFAULT_PLANNER = HypothesisInterventionPlanner()


def plan_intervention_from_entry(
    entry: CausalEvidenceEntry,
    *,
    hypotheses: Optional[Mapping[str, Any]] = None,
    counterfactual_by_id: Optional[Mapping[str, Any]] = None,
) -> InterventionPlanResult:
    return _DEFAULT_PLANNER.plan(
        entry=entry,
        hypotheses=hypotheses,
        counterfactual_by_id=counterfactual_by_id,
    )


def plan_intervention_from_hypothesis(
    hyp: SemanticFaultHypothesis,
    *,
    causal_variables: Optional[Sequence[Mapping[str, Any]]] = None,
    counterfactual: Optional[Any] = None,
) -> InterventionPlanResult:
    return _DEFAULT_PLANNER.plan_hypothesis(
        hyp, causal_variables=causal_variables, counterfactual=counterfactual
    )
