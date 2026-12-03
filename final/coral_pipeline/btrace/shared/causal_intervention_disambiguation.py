"""Phase-2 causal intervention disambiguation (oracle-free).

Distinguishes root-causal corrections from compensatory successful repairs when
executable replay confirms counterfactual dependence. Does not weaken AC2 or
disable replay; augments synthesis authority only.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from btrace.integrations.kios.naming import parse_kios_name
from btrace.shared.causal_evidence import CausalEvidenceEntry
from btrace.shared.executable_replay import (
    INT_ORDER,
    INT_REBIND_PARAMETER,
    INT_REPLACE_BEHAVIOR,
    VAL_CONFIRMS,
    ReplayIntervention,
    translate_entry_to_intervention,
)
from btrace.shared.semantic_causality import VAR_BEHAVIOR_ORDER, VAR_BEHAVIOR_PARAMETER
from btrace.shared.semantic_fault import (
    HYP_ORDER,
    HYP_PARAM,
    HYP_SUBSTITUTION,
    SemanticFaultHypothesis,
    SemanticHypothesisAnalysis,
)

# Intervention authority classes (Phase 2).
ROOT_CAUSAL_INTERVENTION = "ROOT_CAUSAL_INTERVENTION"
COMPENSATORY_INTERVENTION = "COMPENSATORY_INTERVENTION"
UNRELATED_INTERVENTION = "UNRELATED_INTERVENTION"
DISAMBIGUATION_NOT_APPLICABLE = "DISAMBIGUATION_NOT_APPLICABLE"

# Causal correspondence (hypothesis vs original failed trace).
CAUSAL_DIRECT = "DIRECT"
CAUSAL_INDIRECT = "INDIRECT"
CAUSAL_NONE = "NONE"

# Intervention target correspondence (hypothesis claim vs applied intervention).
TARGET_DIRECT = "DIRECT"
TARGET_INDIRECT = "INDIRECT"
TARGET_NONE = "NONE"

# Original-trace evidence strength (ordinal, not a weighted score).
_TRACE_RANK = {
    "consumer_induced_requirement": 3,
    "consumer_induced_ambiguous": 2,
    "producer_executed_grounding": 1,
    "producer_executed_grounding_ambiguous": 1,
}
_DEFAULT_TRACE_RANK = 2

LOCALIZATION_CONSUMER = "consumer_induced_requirement"
LOCALIZATION_PRODUCER = "producer_executed_grounding"

ELIG_COMPENSATORY_REPAIR = "COMPENSATORY_REPAIR_NOT_ROOT"

_REPLAY_CONFIRMED_CLASSES = frozenset(
    {ROOT_CAUSAL_INTERVENTION, COMPENSATORY_INTERVENTION}
)


def is_replay_confirmed(entry: CausalEvidenceEntry) -> bool:
    """True when executable replay supplies CONFIRMS_SYMBOLIC_CAUSE."""
    return (entry.replay_validation or "") == VAL_CONFIRMS


def is_compensation_analysis_eligible(entry: CausalEvidenceEntry) -> bool:
    """Compensation demotion requires replay-confirmed counterfactual success."""
    return is_replay_confirmed(entry)


def is_disambiguation_applicable(assessment: "InterventionAssessment") -> bool:
    """Disambiguation may affect root authority only for replay-confirmed classes."""
    return assessment.intervention_class in _REPLAY_CONFIRMED_CLASSES


@dataclass
class BindingMismatchEvidence:
    hypothesis_id: str
    behavior_schema: str
    parameter_name: str
    observed_value: str
    required_value: str
    localization: str
    behavior_instance: str
    shared_predicate: Optional[str] = None
    ambiguity_group_id: Optional[str] = None

    @property
    def trace_rank(self) -> int:
        return _TRACE_RANK.get(self.localization, _DEFAULT_TRACE_RANK)


@dataclass
class InterventionAssessment:
    hypothesis_id: str
    cause_id: str
    intervention_class: str
    causal_correspondence: str
    intervention_target_correspondence: str
    self_abnormality_removed: Optional[bool]
    peer_abnormality_persists: bool
    stronger_peer_persists: bool
    root_authority: str
    authority_reason: str
    trace_evidence: List[str] = field(default_factory=list)
    replay_evidence: Dict[str, Any] = field(default_factory=dict)
    projection_relationship: str = "INDEPENDENT"
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "hypothesis_id": self.hypothesis_id,
            "cause_id": self.cause_id,
            "intervention_class": self.intervention_class,
            "causal_correspondence": self.causal_correspondence,
            "intervention_target_correspondence": self.intervention_target_correspondence,
            "self_abnormality_removed": self.self_abnormality_removed,
            "peer_abnormality_persists": self.peer_abnormality_persists,
            "stronger_peer_persists": self.stronger_peer_persists,
            "root_authority": self.root_authority,
            "authority_reason": self.authority_reason,
            "trace_evidence": list(self.trace_evidence),
            "replay_evidence": dict(self.replay_evidence),
            "projection_relationship": self.projection_relationship,
            "metadata": dict(self.metadata),
        }


def _action_schema(name: str) -> Optional[str]:
    parsed = parse_kios_name(name)
    if parsed is not None:
        if parsed.node_type == "action":
            return str(parsed.predicate or "")
        return None
    m = re.match(r"action:\s*(\w+)", str(name))
    return m.group(1) if m else None


def _extract_binding_mismatch(hyp: SemanticFaultHypothesis) -> Optional[BindingMismatchEvidence]:
    if hyp.hypothesis_type != HYP_PARAM:
        return None
    ev = hyp.evidence if isinstance(hyp.evidence, Mapping) else {}
    obs = ev.get("observed_binding") if isinstance(ev.get("observed_binding"), Mapping) else {}
    req = ev.get("required_binding") if isinstance(ev.get("required_binding"), Mapping) else {}
    param = str(ev.get("parameter_name") or "")
    if not param or not obs or not req:
        return None
    observed = obs.get(param)
    required = req.get(param)
    if observed is None or required is None or str(observed) == str(required):
        return None
    schema = str(ev.get("behavior_schema") or hyp.related_behavior or "")
    return BindingMismatchEvidence(
        hypothesis_id=hyp.hypothesis_id,
        behavior_schema=schema,
        parameter_name=param,
        observed_value=str(observed),
        required_value=str(required),
        localization=str(ev.get("localization") or ""),
        behavior_instance=str(ev.get("behavior_instance") or hyp.subject or ""),
        shared_predicate=ev.get("shared_predicate") or hyp.related_requirement,
        ambiguity_group_id=ev.get("ambiguity_group_id"),
    )


def _intervention_for_entry(
    entry: CausalEvidenceEntry,
    hypotheses: Mapping[str, SemanticFaultHypothesis],
) -> Optional[ReplayIntervention]:
    try:
        return translate_entry_to_intervention(entry, hypotheses=hypotheses)
    except Exception:
        return None


def _intervention_target_schema(intervention: ReplayIntervention) -> Optional[str]:
    subject = str(intervention.subject or "")
    schema = _action_schema(subject)
    if schema:
        return schema
    meta = intervention.metadata if isinstance(intervention.metadata, Mapping) else {}
    consumer = meta.get("consumer")
    if consumer:
        return _action_schema(str(consumer))
    return None


def assess_causal_correspondence(
    hyp: SemanticFaultHypothesis,
    *,
    binding: Optional[BindingMismatchEvidence] = None,
) -> str:
    """Does the hypothesis explain an observed inconsistency in the failed trace?"""
    if hyp.hypothesis_type == HYP_PARAM:
        bind = binding or _extract_binding_mismatch(hyp)
        if bind is None:
            return CAUSAL_NONE
        loc = bind.localization
        if loc == LOCALIZATION_CONSUMER:
            return CAUSAL_DIRECT
        if loc == LOCALIZATION_PRODUCER:
            return CAUSAL_INDIRECT
        return CAUSAL_DIRECT if bind.behavior_instance else CAUSAL_INDIRECT
    if hyp.hypothesis_type in {HYP_ORDER, HYP_SUBSTITUTION}:
        ev = hyp.evidence if isinstance(hyp.evidence, Mapping) else {}
        if ev.get("behavior_instance") or ev.get("ordering_violation") or hyp.subject:
            return CAUSAL_DIRECT
        return CAUSAL_INDIRECT
    ev = hyp.evidence if isinstance(hyp.evidence, Mapping) else {}
    if ev.get("source_gap_ids") or hyp.source_gap_ids:
        return CAUSAL_INDIRECT
    return CAUSAL_NONE


def assess_intervention_target_correspondence(
    hyp: SemanticFaultHypothesis,
    entry: CausalEvidenceEntry,
    intervention: Optional[ReplayIntervention],
    *,
    binding: Optional[BindingMismatchEvidence] = None,
) -> str:
    if intervention is None:
        return TARGET_NONE
    bind = binding or _extract_binding_mismatch(hyp)
    if hyp.hypothesis_type == HYP_PARAM and bind is not None:
        target_schema = _intervention_target_schema(intervention)
        if target_schema != bind.behavior_schema:
            return TARGET_INDIRECT
        params = intervention.parameters or {}
        if bind.parameter_name in params:
            return TARGET_DIRECT
        return TARGET_INDIRECT
    if hyp.hypothesis_type == HYP_ORDER:
        if intervention.kind == INT_ORDER:
            return TARGET_DIRECT
        return TARGET_INDIRECT
    if hyp.hypothesis_type == HYP_SUBSTITUTION:
        if intervention.kind == INT_REPLACE_BEHAVIOR:
            return TARGET_DIRECT
        return TARGET_INDIRECT
    # Generic: subject alignment.
    if hyp.subject and intervention.subject and hyp.subject == intervention.subject:
        return TARGET_DIRECT
    return TARGET_INDIRECT


def _mismatch_removed_by_intervention(
    bind: BindingMismatchEvidence,
    intervention: ReplayIntervention,
) -> bool:
    target_schema = _intervention_target_schema(intervention)
    if target_schema != bind.behavior_schema:
        return False
    params = intervention.parameters or {}
    new_val = params.get(bind.parameter_name)
    if new_val is None:
        return False
    return str(new_val) == bind.required_value


def _peer_mismatches_persisting(
    bind: BindingMismatchEvidence,
    intervention: ReplayIntervention,
    peers: Sequence[BindingMismatchEvidence],
) -> List[BindingMismatchEvidence]:
    out: List[BindingMismatchEvidence] = []
    for peer in peers:
        if peer.hypothesis_id == bind.hypothesis_id:
            continue
        if not _mismatch_removed_by_intervention(peer, intervention):
            out.append(peer)
    return out


def _collect_ambiguity_peers(
    hyp: SemanticFaultHypothesis,
    hypotheses: Mapping[str, SemanticFaultHypothesis],
) -> List[SemanticFaultHypothesis]:
    ev = hyp.evidence if isinstance(hyp.evidence, Mapping) else {}
    group = ev.get("ambiguity_group_id")
    alt_ids = list(ev.get("alternative_hypothesis_ids") or [])
    peers: List[SemanticFaultHypothesis] = []
    seen = {hyp.hypothesis_id}
    for hid in alt_ids:
        if hid in seen:
            continue
        peer = hypotheses.get(hid)
        if peer is not None:
            peers.append(peer)
            seen.add(hid)
    if group:
        for other in hypotheses.values():
            if other.hypothesis_id in seen:
                continue
            oev = other.evidence if isinstance(other.evidence, Mapping) else {}
            if oev.get("ambiguity_group_id") == group:
                peers.append(other)
                seen.add(other.hypothesis_id)
    return peers


def _original_trace_evidence_lines(
    hyp: SemanticFaultHypothesis,
    bind: Optional[BindingMismatchEvidence],
) -> List[str]:
    lines: List[str] = []
    if bind is not None:
        lines.append(
            f"behavior {bind.behavior_instance} binds {bind.parameter_name}="
            f"{bind.observed_value} while requirement expects {bind.required_value}"
        )
        if bind.shared_predicate:
            lines.append(f"shared failed predicate {bind.shared_predicate}")
        if bind.localization:
            lines.append(f"localization={bind.localization}")
    ev = hyp.evidence if isinstance(hyp.evidence, Mapping) else {}
    for gid in hyp.source_gap_ids or ev.get("source_gap_ids") or []:
        lines.append(f"causal_gap={gid}")
    for src in hyp.provenance or []:
        if src in {"TRACE", "OBSERVED_STATE", "REQUIREMENT_GRAPH"}:
            lines.append(f"provenance={src}")
    return lines


def classify_intervention(
    entry: CausalEvidenceEntry,
    hyp: SemanticFaultHypothesis,
    hypotheses: Mapping[str, SemanticFaultHypothesis],
    *,
    replay_confirms: bool,
) -> InterventionAssessment:
    binding = _extract_binding_mismatch(hyp)
    intervention = _intervention_for_entry(entry, hypotheses)
    causal_corr = assess_causal_correspondence(hyp, binding=binding)
    target_corr = assess_intervention_target_correspondence(
        hyp, entry, intervention, binding=binding
    )
    trace_lines = _original_trace_evidence_lines(hyp, binding)

    self_removed: Optional[bool] = None
    peer_persists = False
    stronger_peer_persists = False
    projection = "INDEPENDENT"

    peer_bindings: List[BindingMismatchEvidence] = []
    for peer in _collect_ambiguity_peers(hyp, hypotheses):
        pb = _extract_binding_mismatch(peer)
        if pb is not None:
            peer_bindings.append(pb)

    if binding is not None and intervention is not None:
        self_removed = _mismatch_removed_by_intervention(binding, intervention)
        persisting = _peer_mismatches_persisting(binding, intervention, peer_bindings)
        peer_persists = bool(persisting)
        for peer in persisting:
            if peer.trace_rank > binding.trace_rank:
                stronger_peer_persists = True
        if peer_bindings:
            projection = "PRODUCER_CONSUMER_PROJECTION" if len(peer_bindings) >= 1 else projection

    replay_evidence = {
        "replay_validation": entry.replay_validation,
        "replay_outcome": entry.replay_outcome,
        "intervention_kind": (intervention.kind if intervention else None),
    }

    if not replay_confirms:
        return InterventionAssessment(
            hypothesis_id=hyp.hypothesis_id,
            cause_id=entry.cause_id,
            intervention_class=DISAMBIGUATION_NOT_APPLICABLE,
            causal_correspondence=causal_corr,
            intervention_target_correspondence=target_corr,
            self_abnormality_removed=self_removed,
            peer_abnormality_persists=peer_persists,
            stronger_peer_persists=stronger_peer_persists,
            root_authority="NONE",
            authority_reason="replay_not_confirmed_disambiguation_not_applicable",
            trace_evidence=trace_lines,
            replay_evidence=replay_evidence,
            projection_relationship=projection,
        )

    if causal_corr == CAUSAL_NONE or target_corr == TARGET_NONE:
        return InterventionAssessment(
            hypothesis_id=hyp.hypothesis_id,
            cause_id=entry.cause_id,
            intervention_class=UNRELATED_INTERVENTION,
            causal_correspondence=causal_corr,
            intervention_target_correspondence=target_corr,
            self_abnormality_removed=self_removed,
            peer_abnormality_persists=peer_persists,
            stronger_peer_persists=stronger_peer_persists,
            root_authority="NONE",
            authority_reason="insufficient_original_trace_correspondence",
            trace_evidence=trace_lines,
            replay_evidence=replay_evidence,
            projection_relationship=projection,
        )

    if stronger_peer_persists:
        return InterventionAssessment(
            hypothesis_id=hyp.hypothesis_id,
            cause_id=entry.cause_id,
            intervention_class=COMPENSATORY_INTERVENTION,
            causal_correspondence=causal_corr,
            intervention_target_correspondence=target_corr,
            self_abnormality_removed=self_removed,
            peer_abnormality_persists=peer_persists,
            stronger_peer_persists=True,
            root_authority="REPAIR_ONLY",
            authority_reason=(
                "replay_success_but_stronger_peer_abnormality_persists_in_bt_structure"
            ),
            trace_evidence=trace_lines,
            replay_evidence=replay_evidence,
            projection_relationship=projection,
        )

    if (
        causal_corr == CAUSAL_DIRECT
        and target_corr == TARGET_DIRECT
        and self_removed is not False
    ):
        return InterventionAssessment(
            hypothesis_id=hyp.hypothesis_id,
            cause_id=entry.cause_id,
            intervention_class=ROOT_CAUSAL_INTERVENTION,
            causal_correspondence=causal_corr,
            intervention_target_correspondence=target_corr,
            self_abnormality_removed=self_removed,
            peer_abnormality_persists=peer_persists,
            stronger_peer_persists=False,
            root_authority="ROOT",
            authority_reason="direct_trace_correspondence_intervention_removes_claimed_abnormality",
            trace_evidence=trace_lines,
            replay_evidence=replay_evidence,
            projection_relationship=projection,
        )

    if peer_bindings and (
        causal_corr == CAUSAL_INDIRECT or target_corr == TARGET_INDIRECT
    ):
        return InterventionAssessment(
            hypothesis_id=hyp.hypothesis_id,
            cause_id=entry.cause_id,
            intervention_class=COMPENSATORY_INTERVENTION,
            causal_correspondence=causal_corr,
            intervention_target_correspondence=target_corr,
            self_abnormality_removed=self_removed,
            peer_abnormality_persists=peer_persists,
            stronger_peer_persists=False,
            root_authority="REPAIR_ONLY",
            authority_reason="ambiguous_pair_indirect_correspondence",
            trace_evidence=trace_lines,
            replay_evidence=replay_evidence,
            projection_relationship=projection,
        )

    return InterventionAssessment(
        hypothesis_id=hyp.hypothesis_id,
        cause_id=entry.cause_id,
        intervention_class=ROOT_CAUSAL_INTERVENTION,
        causal_correspondence=causal_corr,
        intervention_target_correspondence=target_corr,
        self_abnormality_removed=self_removed,
        peer_abnormality_persists=peer_persists,
        stronger_peer_persists=False,
        root_authority="ROOT",
        authority_reason="replay_confirmed_with_trace_support",
        trace_evidence=trace_lines,
        replay_evidence=replay_evidence,
        projection_relationship=projection,
    )


def assess_entries(
    entries: Sequence[CausalEvidenceEntry],
    hypotheses: Optional[SemanticHypothesisAnalysis],
) -> Dict[str, InterventionAssessment]:
    if hypotheses is None:
        return {}
    hyp_map = {h.hypothesis_id: h for h in hypotheses.hypotheses or []}
    out: Dict[str, InterventionAssessment] = {}
    for entry in entries:
        hid = entry.hypothesis_id
        if not hid or hid not in hyp_map:
            continue
        replay_confirms = is_replay_confirmed(entry)
        out[entry.cause_id] = classify_intervention(
            entry,
            hyp_map[hid],
            hyp_map,
            replay_confirms=replay_confirms,
        )
    return out


def partition_root_authority(
    assessments: Mapping[str, InterventionAssessment],
) -> Tuple[Set[str], Set[str], Set[str]]:
    """Return (root_competing_ids, repair_only_ids, not_applicable_ids)."""
    root: Set[str] = set()
    repair: Set[str] = set()
    not_applicable: Set[str] = set()
    for cause_id, assess in assessments.items():
        if not is_disambiguation_applicable(assess):
            not_applicable.add(cause_id)
            continue
        if assess.intervention_class == COMPENSATORY_INTERVENTION:
            repair.add(cause_id)
        elif assess.intervention_class == ROOT_CAUSAL_INTERVENTION and assess.root_authority == "ROOT":
            root.add(cause_id)
        elif assess.root_authority == "ROOT":
            root.add(cause_id)
        elif assess.intervention_class == UNRELATED_INTERVENTION:
            not_applicable.add(cause_id)
        else:
            not_applicable.add(cause_id)
    return root, repair, not_applicable


def select_root_candidates_after_disambiguation(
    root_candidate_ids: Sequence[str],
    assessments: Mapping[str, InterventionAssessment],
) -> Tuple[List[str], List[str], List[InterventionAssessment]]:
    """Filter root candidates; demote replay-confirmed compensatory repairs only.

    Symbolic-only or replay-unconfirmed hypotheses are never demoted as
    compensatory successful repairs.

    Returns (retained_root_ids, demoted_repair_ids, assessment_list).
    """
    _, repair_ids, _ = partition_root_authority(assessments)
    retained: List[str] = []
    demoted: List[str] = []
    for cid in root_candidate_ids:
        assess = assessments.get(cid)
        if assess is None:
            retained.append(cid)
            continue
        if (
            assess.intervention_class == COMPENSATORY_INTERVENTION
            or (assess.root_authority == "REPAIR_ONLY" and is_disambiguation_applicable(assess))
        ) and cid in repair_ids:
            demoted.append(cid)
        else:
            retained.append(cid)

    ordered_assess = [assessments[cid] for cid in root_candidate_ids if cid in assessments]
    return retained, demoted, ordered_assess
