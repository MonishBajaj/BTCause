"""Relation-aware root eligibility for V2 final causal synthesis (Phase 9.3).

General causal-synthesis principles only — no benchmark-specific logic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from btrace.shared.causal_state_consistency import CONFIDENCE_GROUNDED, CONFIDENCE_INSUFFICIENT
from btrace.shared.causal_evidence import (
    ADMISSIBLE,
    EXPLANANDUM_EXCLUDED,
    CausalEvidenceEntry,
    CausalEvidenceLedger,
    CausalRelation,
)
from btrace.shared.executable_replay import VAL_CONTRADICTS
from btrace.shared.final_causal_diagnosis import (
    ELIG_EXPLANANDUM,
    ELIG_INADMISSIBLE,
    ELIG_NOT_ACTUAL,
    ELIG_REPLAY_CONTRADICTED,
)
from btrace.shared.replay_validation_semantics import (
    AUTHORITY_NEGATIVE,
    AUTHORITY_NONE,
    AUTHORITY_POSITIVE,
)
from btrace.shared.semantic_causality import (
    VAR_BEHAVIOR_EFFECT_REALIZATION,
    VAR_BEHAVIOR_EXECUTED,
    VAR_BEHAVIOR_OUTCOME,
    VAR_STATE_VALUE,
)
from btrace.shared.semantic_fault import (
    HYP_EFFECT,
    HYP_EXECUTION,
    HYP_STATE,
    HYP_UNEXPECTED_STRUCTURE,
    SemanticHypothesisAnalysis,
)

# Candidate vs root-eligibility distinction (Phase 9.3).
CAUSAL_CANDIDATE = "CAUSAL_CANDIDATE"
ROOT_ELIGIBLE = "ROOT_ELIGIBLE"

# Hypothesis relation labels.
REL_SAME_CHAIN = "SAME_CAUSAL_CHAIN"
REL_UPSTREAM = "UPSTREAM_OF"
REL_DOWNSTREAM = "DOWNSTREAM_OF"
REL_SAME_PROPOSITION = "SAME_PROPOSITION"
REL_INDEPENDENT = "INDEPENDENT"
REL_UNKNOWN = "UNKNOWN_RELATION"

# Relation roles in the synthesized diagnosis package.
ROLE_ROOT = "ROOT_CAUSAL_EXPLANATION"
ROLE_INTERMEDIATE = "INTERMEDIATE_CAUSAL_CONDITION"
ROLE_DOWNSTREAM = "DOWNSTREAM_CAUSAL_PROJECTION"
ROLE_UNKNOWN = "UNKNOWN_RELATION_ROLE"

# Root exclusion reasons (non-oracle).
EXCL_REPLAY_CONTRADICTED = "REPLAY_CONTRADICTED"
EXCL_FACTUALLY_INCONSISTENT = "FACTUALLY_INCONSISTENT"
EXCL_SUBSUMED = "SUBSUMED_BY_UPSTREAM_CAUSE"
EXCL_NOT_ACTUAL = "NOT_ACTUAL_CAUSE"
EXCL_NOT_ADMISSIBLE = "NOT_ADMISSIBLE"
EXCL_EXPLANANDUM = "EXPLANANDUM_EXCLUDED"

ELIG_SUBSUMED = "SUBSUMED_BY_UPSTREAM_CAUSE"
ELIG_FACTUALLY_INCONSISTENT = "FACTUALLY_INCONSISTENT"

FACT_CONSISTENT = "CONSISTENT"
FACT_INCONSISTENT = "INCONSISTENT"
FACT_UNKNOWN = "UNKNOWN"

_STRUCTURE_UPSTREAM_TYPES = frozenset(
    {
        HYP_UNEXPECTED_STRUCTURE,
        "MISSING_BEHAVIOR_CANDIDATE",
        "BEHAVIOR_SELECTION_FAILURE",
        "ORDERING_FAILURE",
    }
)


@dataclass
class HypothesisRelation:
    source_id: str
    target_id: str
    relation: str
    evidence: str
    grounded: bool = True
    confidence_class: str = CONFIDENCE_GROUNDED

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_id": self.source_id,
            "target_id": self.target_id,
            "relation": self.relation,
            "evidence": self.evidence,
            "grounded": self.grounded,
            "confidence_class": self.confidence_class,
            "evidence_source": self.evidence,
        }


@dataclass
class RootEligibilityRecord:
    hypothesis_id: str
    actual_cause: bool
    causal_candidate: bool
    admissible: bool
    replay_status: Optional[str]
    executable_validation_authority: str
    factual_consistency: str
    relation_role: str
    root_eligible: bool
    exclusion_reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "hypothesis_id": self.hypothesis_id,
            "actual_cause": self.actual_cause,
            "causal_candidate": self.causal_candidate,
            "admissible": self.admissible,
            "replay_status": self.replay_status,
            "executable_validation_authority": self.executable_validation_authority,
            "factual_consistency": self.factual_consistency,
            "relation_role": self.relation_role,
            "root_eligible": self.root_eligible,
            "exclusion_reason": self.exclusion_reason,
        }


@dataclass
class V2SynthesisContext:
    records: Dict[str, RootEligibilityRecord] = field(default_factory=dict)
    relations: List[HypothesisRelation] = field(default_factory=list)
    eligibility: Dict[str, str] = field(default_factory=dict)
    metrics: Dict[str, Any] = field(default_factory=dict)


def _replay_status(entry: CausalEvidenceEntry) -> Optional[str]:
    return entry.replay_validation or (entry.metadata or {}).get("replay_validation")


def _init_equiv(entry: CausalEvidenceEntry) -> Optional[str]:
    return entry.initial_state_equivalence or (entry.metadata or {}).get("initial_state_equivalence")


def _is_replay_contradicted(entry: CausalEvidenceEntry) -> bool:
    from btrace.shared.executable_replay import INIT_PARTIAL, INIT_VERIFIED

    if _replay_status(entry) != VAL_CONTRADICTS and not entry.symbolic_replay_conflict:
        return False
    equiv = _init_equiv(entry)
    return equiv in {INIT_VERIFIED, INIT_PARTIAL}


def _executable_authority(entry: CausalEvidenceEntry) -> str:
    meta = entry.metadata or {}
    v2 = meta.get("v2_replay_validation_integrity") or {}
    auth = v2.get("executable_validation_authority")
    if auth:
        return str(auth)
    replay = meta.get("replay") or {}
    auth = replay.get("executable_validation_authority")
    if auth:
        return str(auth)
    return AUTHORITY_NONE


def _hypothesis_type(entry: CausalEvidenceEntry, hyp_by_id: Mapping[str, Any]) -> Optional[str]:
    meta = entry.metadata or {}
    ht = meta.get("hypothesis_type")
    if ht:
        return str(ht)
    hid = entry.hypothesis_id or ""
    hyp = hyp_by_id.get(hid)
    if hyp is not None:
        return str(getattr(hyp, "hypothesis_type", None) or "")
    return None


def _requirement_key(entry: CausalEvidenceEntry, hyp_by_id: Mapping[str, Any]) -> Optional[str]:
    hid = entry.hypothesis_id or ""
    hyp = hyp_by_id.get(hid)
    if hyp is not None:
        req = getattr(hyp, "related_requirement", None) or getattr(hyp, "subject", None)
        if req:
            return str(req)
    subj = entry.subject
    return str(subj) if subj else None


def _behavior_subject(entry: CausalEvidenceEntry) -> Optional[str]:
    for var in entry.causal_variables or []:
        if var.get("variable_type") in {VAR_BEHAVIOR_OUTCOME, VAR_BEHAVIOR_EFFECT_REALIZATION, VAR_BEHAVIOR_EXECUTED}:
            subj = var.get("subject")
            if subj:
                return str(subj)
    return str(entry.subject) if entry.subject else None


def _variable_types(entry: CausalEvidenceEntry) -> Set[str]:
    return {str(v.get("variable_type") or "") for v in entry.causal_variables or []}


def _shared_requirement(
    up: CausalEvidenceEntry,
    down: CausalEvidenceEntry,
    hyp_by_id: Mapping[str, Any],
) -> bool:
    up_req = _requirement_key(up, hyp_by_id)
    down_req = _requirement_key(down, hyp_by_id)
    if up_req and down_req and up_req == down_req:
        return True
    up_hyp = hyp_by_id.get(up.hypothesis_id or "")
    down_hyp = hyp_by_id.get(down.hypothesis_id or "")
    if up_hyp is None or down_hyp is None:
        return False
    up_ev = getattr(up_hyp, "evidence", None) or {}
    down_ev = getattr(down_hyp, "evidence", None) or {}
    checked = up_ev.get("checked_predicate") or up_ev.get("blocker_node")
    req = down_ev.get("consumer") or down_req
    if checked and req and str(checked) == str(req):
        return True
    return False


def _behavior_executed_successfully(
    entry: CausalEvidenceEntry,
    hyp_by_id: Mapping[str, Any],
) -> Optional[bool]:
    """Return True/False when execution status is explicit; None if ambiguous."""
    for var in entry.causal_variables or []:
        vtype = var.get("variable_type")
        if vtype == VAR_BEHAVIOR_OUTCOME:
            actual = var.get("actual_value")
            if actual == "SUCCESS":
                return True
            if actual == "FAILURE":
                return False
        if vtype == VAR_BEHAVIOR_EXECUTED:
            actual = var.get("actual_value")
            if actual is True:
                return True
            if actual is False:
                return False
    hid = entry.hypothesis_id or ""
    hyp = hyp_by_id.get(hid)
    if hyp is not None:
        ev = getattr(hyp, "evidence", None) or {}
        status = ev.get("status")
        if status == "SUCCESS":
            return True
        if status == "FAILURE":
            return False
        for key in ("executed", "executed_in_trace", "existing_executed"):
            if key in ev:
                val = ev[key]
                if val is True:
                    return True
                if val is False:
                    return False
    meta = entry.metadata or {}
    for key in ("executed", "executed_in_trace", "status"):
        if key in meta:
            val = meta[key]
            if val in {"SUCCESS", True}:
                return True
            if val in {"FAILURE", False}:
                return False
    return None


def _effect_missing_supported(entry: CausalEvidenceEntry) -> bool:
    types = _variable_types(entry)
    if VAR_BEHAVIOR_EFFECT_REALIZATION not in types:
        return False
    for var in entry.causal_variables or []:
        if var.get("variable_type") != VAR_BEHAVIOR_EFFECT_REALIZATION:
            continue
        if var.get("actual_value") is False:
            return True
        if var.get("ac1_supported") is True:
            return True
    return False


def assess_factual_consistency(
    entry: CausalEvidenceEntry,
    *,
    hyp_by_id: Mapping[str, Any],
) -> str:
    """Synthesis-time factual consistency — not oracle reasoning."""
    ht = _hypothesis_type(entry, hyp_by_id)
    executed = _behavior_executed_successfully(entry, hyp_by_id)
    if ht == HYP_EXECUTION and executed is True:
        return FACT_INCONSISTENT
    if ht == HYP_EXECUTION:
        for var in entry.causal_variables or []:
            if var.get("variable_type") == VAR_BEHAVIOR_OUTCOME and var.get("actual_value") == "SUCCESS":
                return FACT_INCONSISTENT
    if ht == HYP_EFFECT and executed is False:
        return FACT_INCONSISTENT
    return FACT_CONSISTENT if executed is not None else FACT_UNKNOWN


def _structure_upstream_confidence(
    up: CausalEvidenceEntry,
    down: CausalEvidenceEntry,
    hyp_by_id: Mapping[str, Any],
) -> str:
    """Require concrete structural blocking evidence — not requirement string alone."""
    up_hyp = hyp_by_id.get(up.hypothesis_id or "")
    if up_hyp is None:
        return CONFIDENCE_INSUFFICIENT
    up_ev = getattr(up_hyp, "evidence", None) or {}
    up_type = _hypothesis_type(up, hyp_by_id)
    if up_type == HYP_UNEXPECTED_STRUCTURE:
        blocker = up_ev.get("blocker_node") or up_ev.get("checked_predicate")
        blocked = up_ev.get("blocked_path") or up_ev.get("blocked_actions")
        if blocker and blocked and _shared_requirement(up, down, hyp_by_id):
            return CONFIDENCE_GROUNDED
        if blocker and _shared_requirement(up, down, hyp_by_id) and up_ev.get("blocker_status"):
            return CONFIDENCE_GROUNDED
        return CONFIDENCE_INSUFFICIENT
    if up_type in _STRUCTURE_UPSTREAM_TYPES:
        if _shared_requirement(up, down, hyp_by_id) and up_ev.get("executed_in_trace") is False:
            return CONFIDENCE_GROUNDED
        return CONFIDENCE_INSUFFICIENT
    return CONFIDENCE_INSUFFICIENT


def _add_relation(
    out: List[HypothesisRelation],
    seen: Set[Tuple[str, str, str]],
    source_id: str,
    target_id: str,
    relation: str,
    evidence: str,
    *,
    grounded: bool = True,
    confidence_class: str = CONFIDENCE_GROUNDED,
) -> None:
    if source_id == target_id:
        return
    token = (source_id, target_id, relation)
    if token in seen:
        return
    seen.add(token)
    out.append(
        HypothesisRelation(
            source_id=source_id,
            target_id=target_id,
            relation=relation,
            evidence=evidence,
            grounded=grounded and confidence_class == CONFIDENCE_GROUNDED,
            confidence_class=confidence_class,
        )
    )


def build_hypothesis_relations(
    ledger: CausalEvidenceLedger,
    entries: Sequence[CausalEvidenceEntry],
    hypotheses: Optional[SemanticHypothesisAnalysis],
) -> List[HypothesisRelation]:
    """Construct synthesis-time relation graph from existing BTRACE evidence."""
    hyp_by_id = {h.hypothesis_id: h for h in (hypotheses.hypotheses if hypotheses else [])}
    actual = [e for e in entries if e.actual_cause and e.admissibility == ADMISSIBLE]
    by_id = {e.cause_id: e for e in actual}
    out: List[HypothesisRelation] = []
    seen: Set[Tuple[str, str, str]] = set()

    for rel in ledger.relations or []:
        src = rel.source_id
        dst = rel.target_id
        if src not in by_id or dst not in by_id:
            continue
        if rel.relation in {"produces", "produces_state"}:
            _add_relation(out, seen, src, dst, REL_UPSTREAM, rel.evidence, grounded=True)
            _add_relation(out, seen, dst, src, REL_DOWNSTREAM, rel.evidence, grounded=True)
        elif rel.relation == "control_parent":
            _add_relation(out, seen, src, dst, REL_SAME_CHAIN, rel.evidence, grounded=False)

    for entry in actual:
        for anc in entry.ancestry or []:
            if anc in by_id:
                _add_relation(out, seen, anc, entry.cause_id, REL_UPSTREAM, "ledger_ancestry", grounded=True)
                _add_relation(out, seen, entry.cause_id, anc, REL_DOWNSTREAM, "ledger_ancestry", grounded=True)

    for i, first in enumerate(actual):
        first_type = _hypothesis_type(first, hyp_by_id)
        for second in actual[i + 1 :]:
            second_type = _hypothesis_type(second, hyp_by_id)
            pairs = (
                (first, second, first_type, second_type),
                (second, first, second_type, first_type),
            )
            for up, down, up_type, down_type in pairs:
                if up_type == HYP_UNEXPECTED_STRUCTURE and down_type == HYP_STATE:
                    conf = _structure_upstream_confidence(up, down, hyp_by_id)
                    if _shared_requirement(up, down, hyp_by_id):
                        _add_relation(
                            out,
                            seen,
                            up.cause_id,
                            down.cause_id,
                            REL_UPSTREAM,
                            "structure_blocks_requirement_state",
                            grounded=conf == CONFIDENCE_GROUNDED,
                            confidence_class=conf,
                        )
                        _add_relation(
                            out,
                            seen,
                            down.cause_id,
                            up.cause_id,
                            REL_DOWNSTREAM,
                            "structure_blocks_requirement_state",
                            grounded=conf == CONFIDENCE_GROUNDED,
                            confidence_class=conf,
                        )
                if up_type in _STRUCTURE_UPSTREAM_TYPES and down_type == HYP_STATE:
                    conf = _structure_upstream_confidence(up, down, hyp_by_id)
                    if _shared_requirement(up, down, hyp_by_id):
                        _add_relation(
                            out,
                            seen,
                            up.cause_id,
                            down.cause_id,
                            REL_UPSTREAM,
                            "producer_structure_to_state",
                            grounded=conf == CONFIDENCE_GROUNDED,
                            confidence_class=conf,
                        )
            up_beh = _behavior_subject(first)
            down_beh = _behavior_subject(second)
            if (
                first_type == HYP_EXECUTION
                and second_type == HYP_EFFECT
                and up_beh
                and down_beh
                and up_beh == down_beh
            ):
                _add_relation(
                    out,
                    seen,
                    first.cause_id,
                    second.cause_id,
                    REL_SAME_CHAIN,
                    "same_behavior_execution_effect_proposition",
                    grounded=False,
                )

    return out


def _initial_record(
    entry: CausalEvidenceEntry,
    *,
    hyp_by_id: Mapping[str, Any],
) -> RootEligibilityRecord:
    actual = bool(entry.actual_cause)
    admissible = entry.admissibility == ADMISSIBLE
    explanandum = entry.admissibility == EXPLANANDUM_EXCLUDED
    causal_candidate = actual and admissible and not explanandum
    authority = _executable_authority(entry)
    factual = assess_factual_consistency(entry, hyp_by_id=hyp_by_id)
    replay = _replay_status(entry)

    root_eligible = causal_candidate
    exclusion: Optional[str] = None
    if explanandum:
        root_eligible = False
        exclusion = EXCL_EXPLANANDUM
    elif not actual:
        root_eligible = False
        exclusion = EXCL_NOT_ACTUAL
    elif not admissible:
        root_eligible = False
        exclusion = EXCL_NOT_ADMISSIBLE
    elif _is_replay_contradicted(entry) or authority == AUTHORITY_NEGATIVE:
        root_eligible = False
        exclusion = EXCL_REPLAY_CONTRADICTED
    elif factual == FACT_INCONSISTENT:
        root_eligible = False
        exclusion = EXCL_FACTUALLY_INCONSISTENT

    return RootEligibilityRecord(
        hypothesis_id=entry.cause_id,
        actual_cause=actual,
        causal_candidate=causal_candidate,
        admissible=admissible,
        replay_status=replay,
        executable_validation_authority=authority,
        factual_consistency=factual,
        relation_role=ROLE_UNKNOWN,
        root_eligible=root_eligible,
        exclusion_reason=exclusion,
    )


def _apply_subsumption(
    records: Dict[str, RootEligibilityRecord],
    relations: Sequence[HypothesisRelation],
) -> None:
    """Prevent downstream projections from competing as independent roots."""
    upstream_targets: Dict[str, List[Tuple[str, str]]] = {}
    for rel in relations:
        if rel.confidence_class != CONFIDENCE_GROUNDED:
            continue
        if not rel.grounded:
            continue
        if rel.relation not in {REL_UPSTREAM, REL_SAME_CHAIN}:
            continue
        upstream_targets.setdefault(rel.target_id, []).append((rel.source_id, rel.evidence))

    for down_id, upstreams in upstream_targets.items():
        down = records.get(down_id)
        if down is None or not down.root_eligible:
            continue
        for up_id, evidence in upstreams:
            up = records.get(up_id)
            if up is None or not up.root_eligible or not up.causal_candidate:
                continue
            if up.exclusion_reason or down.exclusion_reason:
                continue
            down.root_eligible = False
            down.exclusion_reason = EXCL_SUBSUMED
            down.relation_role = ROLE_DOWNSTREAM
            if up.relation_role == ROLE_UNKNOWN:
                up.relation_role = ROLE_ROOT


def _assign_relation_roles(records: Dict[str, RootEligibilityRecord]) -> None:
    for rec in records.values():
        if not rec.causal_candidate:
            continue
        if rec.root_eligible and rec.relation_role == ROLE_UNKNOWN:
            rec.relation_role = ROLE_ROOT
        elif not rec.root_eligible and rec.exclusion_reason == EXCL_SUBSUMED:
            rec.relation_role = ROLE_DOWNSTREAM
        elif not rec.root_eligible and rec.relation_role == ROLE_UNKNOWN:
            rec.relation_role = ROLE_INTERMEDIATE


def _eligibility_label(rec: RootEligibilityRecord) -> str:
    if rec.exclusion_reason == EXCL_EXPLANANDUM:
        return ELIG_EXPLANANDUM
    if rec.exclusion_reason == EXCL_NOT_ACTUAL:
        return ELIG_NOT_ACTUAL
    if rec.exclusion_reason == EXCL_NOT_ADMISSIBLE:
        return ELIG_INADMISSIBLE
    if rec.exclusion_reason == EXCL_REPLAY_CONTRADICTED:
        return ELIG_REPLAY_CONTRADICTED
    if rec.exclusion_reason == EXCL_FACTUALLY_INCONSISTENT:
        return ELIG_FACTUALLY_INCONSISTENT
    if rec.exclusion_reason == EXCL_SUBSUMED:
        return ELIG_SUBSUMED
    if rec.root_eligible:
        return ROOT_ELIGIBLE
    if rec.causal_candidate:
        return CAUSAL_CANDIDATE
    return ELIG_NOT_ACTUAL


def resolve_v2_synthesis_context(
    ledger: CausalEvidenceLedger,
    entries: Sequence[CausalEvidenceEntry],
    hypotheses: Optional[SemanticHypothesisAnalysis],
) -> V2SynthesisContext:
    """Compute relation-aware root eligibility for V2 ACTIVE synthesis."""
    hyp_by_id = {h.hypothesis_id: h for h in (hypotheses.hypotheses if hypotheses else [])}
    records = {e.cause_id: _initial_record(e, hyp_by_id=hyp_by_id) for e in entries}
    relations = build_hypothesis_relations(ledger, entries, hypotheses)
    _apply_subsumption(records, relations)
    _assign_relation_roles(records)

    eligibility = {cid: _eligibility_label(rec) for cid, rec in records.items()}

    preserved = sum(1 for r in records.values() if r.causal_candidate)
    root_eligible = sum(1 for r in records.values() if r.root_eligible)
    projection = sum(1 for r in records.values() if r.exclusion_reason == EXCL_SUBSUMED)
    factual_bad = sum(1 for r in records.values() if r.exclusion_reason == EXCL_FACTUALLY_INCONSISTENT)
    replay_bad = sum(1 for r in records.values() if r.exclusion_reason == EXCL_REPLAY_CONTRADICTED)

    metrics = {
        "v2_hypotheses_preserved": preserved,
        "v2_root_eligible": root_eligible,
        "v2_excluded_projection": projection,
        "v2_factually_inconsistent": factual_bad,
        "v2_replay_contradicted": replay_bad,
    }

    return V2SynthesisContext(
        records=records,
        relations=relations,
        eligibility=eligibility,
        metrics=metrics,
    )


def v2_root_eligibility_for_synthesis(
    ledger: CausalEvidenceLedger,
    entries: Sequence[CausalEvidenceEntry],
    hypotheses: Optional[SemanticHypothesisAnalysis],
) -> Tuple[Dict[str, str], V2SynthesisContext]:
    """Entry point: map cause_id → selection_eligibility for synthesizer."""
    ctx = resolve_v2_synthesis_context(ledger, entries, hypotheses)
    # Synthesizer treats ROOT_ELIGIBLE like legacy ELIGIBLE for grouping/root competition.
    mapped = {}
    for cid, label in ctx.eligibility.items():
        mapped[cid] = "ELIGIBLE" if label == ROOT_ELIGIBLE else label
    return mapped, ctx
