"""Phase-14 final causal diagnosis synthesis.

Topology-first, deterministic selection over the Phase-12 ledger and Phase-13
replay evidence. Does not rewrite HP/AC truth, does not use planted mutation
labels, and does not apply numeric/weighted ranking.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from btrace.shared.causal_evidence import (
    ADMISSIBLE,
    EVIDENCE_CONTRACT,
    EVIDENCE_DIRECT_EFFECT,
    EVIDENCE_DIRECT_STATE,
    EVIDENCE_EXECUTABLE,
    EVIDENCE_MULTI_STEP_CONTRACT,
    EVIDENCE_STRUCTURAL,
    EVIDENCE_TRACE,
    EXPLANANDUM_EXCLUDED,
    POS_ENV_ROOT,
    POS_INTERMEDIATE,
    POS_PROXIMATE,
    POS_TERMINAL,
    POS_UPSTREAM,
    REC_EQUIVALENT,
    ROLE_CONTROL,
    ROLE_EFFECT,
    ROLE_ENVIRONMENT,
    ROLE_MECHANISM,
    ROLE_OUTCOME,
    ROLE_PARAMETER,
    ROLE_RUNTIME,
    ROLE_STATE,
    ROLE_STRUCTURE,
    SOURCE_LEGACY,
    SOURCE_SEMANTIC,
    CausalEvidenceEntry,
    CausalEvidenceLedger,
    normalize_evidence_method,
)
from btrace.shared.executable_replay import (
    INIT_PARTIAL,
    INIT_VERIFIED,
    VAL_CONFIRMS,
    VAL_CONTRADICTS,
    VAL_INCONCLUSIVE,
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
    VAR_NODE_PRESENCE,
    VAR_STATE_VALUE,
)
from btrace.shared.semantic_fault import SemanticHypothesisAnalysis

ELIGIBLE = "ELIGIBLE"
ELIG_EXPLANANDUM = "EXPLANANDUM_EXCLUDED"
ELIG_REPLAY_CONTRADICTED = "REPLAY_CONTRADICTED"
ELIG_NOT_ACTUAL = "NOT_ACTUAL_CAUSE"
ELIG_INADMISSIBLE = "INADMISSIBLE"
ELIG_MERGED = "MERGED_INTO_EQUIVALENT"
ELIG_SUBSUMED = "SUBSUMED_BY_UPSTREAM_CAUSE"
ELIG_FACTUALLY_INCONSISTENT = "FACTUALLY_INCONSISTENT"
ELIG_COMPENSATORY_REPAIR = "COMPENSATORY_REPAIR_NOT_ROOT"

EXEC_CONFIRMED = "CONFIRMED"
EXEC_CONTRADICTED = "CONTRADICTED"
EXEC_NOT_REQUIRED = "NOT_REQUIRED"
EXEC_NOT_ATTEMPTED = "NOT_ATTEMPTED"
EXEC_INCONCLUSIVE = "INCONCLUSIVE"
EXEC_UNSUPPORTED = "UNSUPPORTED"

CONF_REPLAY = "REPLAY_CONFIRMED"
CONF_STRUCTURAL = "STRUCTURALLY_VALIDATED"
CONF_SYMBOLIC = "SYMBOLICALLY_VALIDATED"
CONF_MULTI = "MULTI_STEP_SYMBOLIC_VALIDATED"
CONF_INCONCLUSIVE = "INCONCLUSIVE"

VALCLASS_REPLAY = "EXECUTABLE_REPLAY_CONFIRMED"
VALCLASS_STRUCTURAL = "STRUCTURAL_COUNTERFACTUAL_VALIDATED"
VALCLASS_SYMBOLIC = "SYMBOLIC_CAUSAL_VALIDATED"
VALCLASS_MULTI = "MULTI_STEP_SYMBOLIC_VALIDATED"
VALCLASS_UNRESOLVED = "UNRESOLVED"

TYPE_BT_STRUCTURE = "BT_STRUCTURE"
TYPE_BT_CONTROL = "BT_CONTROL_FLOW"
TYPE_BEHAVIOR_EXEC = "BEHAVIOR_EXECUTION"
TYPE_BEHAVIOR_EFFECT = "BEHAVIOR_EFFECT"
TYPE_BEHAVIOR_SELECTION = "BEHAVIOR_SELECTION"
TYPE_STATE = "STATE"
TYPE_PARAMETER = "PARAMETER"
TYPE_ENVIRONMENT = "ENVIRONMENT"
TYPE_RUNTIME = "RUNTIME"
TYPE_MULTIPLE = "MULTIPLE"
TYPE_UNKNOWN = "UNKNOWN"
TYPE_CONJUNCTIVE = "CONJUNCTIVE_SET"

PRIMARY_MULTIPLE = "MULTIPLE"
PRIMARY_UNKNOWN = "UNKNOWN"
PRIMARY_NO_REPLAY_ROOT = "NO_REPLAY_CONFIRMED_ROOT"

_EVIDENCE_RANK = {
    EVIDENCE_TRACE: 0,
    EVIDENCE_MULTI_STEP_CONTRACT: 1,
    EVIDENCE_CONTRACT: 2,
    EVIDENCE_DIRECT_STATE: 3,
    EVIDENCE_DIRECT_EFFECT: 4,
    EVIDENCE_STRUCTURAL: 5,
    EVIDENCE_EXECUTABLE: 6,
}


def _evidence_rank(method: Optional[str]) -> int:
    return _EVIDENCE_RANK.get(normalize_evidence_method(method), 0)


def _replay_status(entry: CausalEvidenceEntry) -> Optional[str]:
    return entry.replay_validation or (entry.metadata or {}).get("replay_validation")


def _init_equiv(entry: CausalEvidenceEntry) -> Optional[str]:
    return entry.initial_state_equivalence or (entry.metadata or {}).get("initial_state_equivalence")


def _is_replay_contradicted(entry: CausalEvidenceEntry) -> bool:
    if _replay_status(entry) != VAL_CONTRADICTS and not entry.symbolic_replay_conflict:
        return False
    equiv = _init_equiv(entry)
    return equiv in {INIT_VERIFIED, INIT_PARTIAL}


def _fmt(value: Any) -> str:
    if value is True:
        return "TRUE"
    if value is False:
        return "FALSE"
    if value is None:
        return "NULL"
    return str(value)


def _proposition(entry: CausalEvidenceEntry) -> str:
    variables = list(entry.causal_variables or [])
    if variables:
        parts = []
        for var in variables:
            vtype = var.get("variable_type") or "VAR"
            subject = var.get("subject") or entry.subject or "?"
            actual = var.get("actual_value")
            param = var.get("parameter_name")
            if vtype == VAR_BEHAVIOR_PRESENCE:
                parts.append(f"Present({subject})={_fmt(actual)}")
            elif vtype == VAR_NODE_PRESENCE:
                parts.append(f"NodePresence({subject})={_fmt(actual)}")
            elif vtype == VAR_BEHAVIOR_SELECTION:
                parts.append(f"BehaviorSelection({subject})={_fmt(actual)}")
            elif vtype == VAR_BEHAVIOR_OUTCOME:
                parts.append(f"BehaviorOutcome({subject})={_fmt(actual)}")
            elif vtype == VAR_BEHAVIOR_PARAMETER:
                pname = param or "p"
                parts.append(f"Parameter({subject},{pname})={_fmt(actual)}")
            elif vtype == VAR_STATE_VALUE:
                parts.append(f"State({subject})={_fmt(actual)}")
            elif vtype == VAR_ENVIRONMENT_STATE:
                parts.append(f"EnvironmentState({subject})={_fmt(actual)}")
            elif vtype == VAR_BEHAVIOR_EFFECT_REALIZATION:
                effect = var.get("effect_key") or "e"
                parts.append(f"EffectRealized({subject},{effect})={_fmt(actual)}")
            elif vtype in {VAR_BEHAVIOR_REACHABILITY, VAR_BEHAVIOR_EXECUTED}:
                parts.append(f"Executed({subject})={_fmt(actual)}")
            elif vtype == VAR_BEHAVIOR_ORDER:
                parts.append(f"Order({subject})")
            else:
                parts.append(f"{vtype}({subject})={_fmt(actual)}")
        return " ∧ ".join(parts)
    if entry.node_name:
        return f"NodeOutcome({entry.node_name})=FAILURE"
    return entry.cause_id


def _counterfactual_repair(entry: CausalEvidenceEntry) -> str:
    variables = list(entry.causal_variables or [])
    if not variables:
        return f"intervene {entry.subject or entry.cause_id} to SUCCESS"
    parts = []
    for var in variables:
        vtype = var.get("variable_type")
        subject = var.get("subject") or entry.subject or "?"
        cf = var.get("counterfactual_value")
        if vtype == VAR_BEHAVIOR_PRESENCE:
            parts.append(f"Present({subject})={_fmt(cf if cf is not None else True)}")
        elif vtype == VAR_NODE_PRESENCE:
            parts.append(f"NodePresence({subject})={_fmt(cf if cf is not None else False)}")
        elif vtype == VAR_BEHAVIOR_SELECTION:
            parts.append(f"BehaviorSelection({subject})={_fmt(cf)}")
        elif vtype == VAR_BEHAVIOR_OUTCOME:
            parts.append(f"BehaviorOutcome({subject})={_fmt(cf if cf is not None else 'SUCCESS')}")
        elif vtype == VAR_BEHAVIOR_PARAMETER:
            pname = var.get("parameter_name") or "p"
            parts.append(f"Parameter({subject},{pname})={_fmt(cf)}")
        elif vtype == VAR_STATE_VALUE:
            parts.append(f"State({subject})={_fmt(cf if cf is not None else True)}")
        elif vtype == VAR_ENVIRONMENT_STATE:
            parts.append(f"EnvironmentState({subject})={_fmt(cf if cf is not None else True)}")
        else:
            parts.append(f"{vtype}({subject})={_fmt(cf)}")
    return "; ".join(parts)


def _cause_type(entry: CausalEvidenceEntry) -> str:
    types = {v.get("variable_type") for v in entry.causal_variables or []}
    role = entry.semantic_role
    if entry.minimal_set_id and len(entry.causal_variables or []) > 1:
        return TYPE_CONJUNCTIVE
    if VAR_ENVIRONMENT_STATE in types or role == ROLE_ENVIRONMENT:
        return TYPE_ENVIRONMENT
    if VAR_BEHAVIOR_PARAMETER in types or role == ROLE_PARAMETER:
        return TYPE_PARAMETER
    if VAR_BEHAVIOR_SELECTION in types:
        return TYPE_BEHAVIOR_SELECTION
    if VAR_BEHAVIOR_PRESENCE in types or VAR_NODE_PRESENCE in types or VAR_BEHAVIOR_REACHABILITY in types:
        return TYPE_BT_STRUCTURE
    if VAR_BEHAVIOR_ORDER in types or role == ROLE_CONTROL:
        return TYPE_BT_CONTROL
    if VAR_BEHAVIOR_EFFECT_REALIZATION in types or role == ROLE_EFFECT:
        return TYPE_BEHAVIOR_EFFECT
    if VAR_STATE_VALUE in types or role == ROLE_STATE:
        return TYPE_STATE
    if VAR_BEHAVIOR_OUTCOME in types or role == ROLE_MECHANISM:
        return TYPE_BEHAVIOR_EXEC
    if role == ROLE_RUNTIME:
        return TYPE_RUNTIME
    if role == ROLE_STRUCTURE:
        return TYPE_BT_STRUCTURE
    return TYPE_UNKNOWN


def _execution_validation(entry: CausalEvidenceEntry) -> str:
    status = _replay_status(entry)
    if status == VAL_CONFIRMS:
        return EXEC_CONFIRMED
    if status == VAL_CONTRADICTS or entry.symbolic_replay_conflict:
        return EXEC_CONTRADICTED
    if status == VAL_INCONCLUSIVE:
        return EXEC_INCONCLUSIVE
    if status in {"UNSUPPORTED", "EXECUTION_ERROR"}:
        return EXEC_UNSUPPORTED
    method = normalize_evidence_method(entry.evidence_method)
    if method in {EVIDENCE_STRUCTURAL, EVIDENCE_DIRECT_STATE, EVIDENCE_DIRECT_EFFECT}:
        return EXEC_NOT_REQUIRED
    return EXEC_NOT_ATTEMPTED


def _validation_class(entry: CausalEvidenceEntry) -> str:
    if _execution_validation(entry) == EXEC_CONFIRMED:
        return VALCLASS_REPLAY
    method = normalize_evidence_method(entry.evidence_method)
    if method == EVIDENCE_STRUCTURAL:
        return VALCLASS_STRUCTURAL
    if method in {EVIDENCE_DIRECT_STATE, EVIDENCE_DIRECT_EFFECT, EVIDENCE_CONTRACT}:
        return VALCLASS_SYMBOLIC
    if method == EVIDENCE_MULTI_STEP_CONTRACT:
        return VALCLASS_MULTI
    return VALCLASS_UNRESOLVED


def _confidence(entry: CausalEvidenceEntry) -> str:
    klass = _validation_class(entry)
    return {
        VALCLASS_REPLAY: CONF_REPLAY,
        VALCLASS_STRUCTURAL: CONF_STRUCTURAL,
        VALCLASS_SYMBOLIC: CONF_SYMBOLIC,
        VALCLASS_MULTI: CONF_MULTI,
    }.get(klass, CONF_INCONCLUSIVE)


def _prefer_semantic(entries: Sequence[CausalEvidenceEntry]) -> CausalEvidenceEntry:
    scored: List[Tuple[int, int, CausalEvidenceEntry]] = []
    for entry in entries:
        semantic_bonus = 2 if entry.source == SOURCE_SEMANTIC else 0
        ranked = _evidence_rank(entry.evidence_method)
        if _replay_status(entry) == VAL_CONFIRMS:
            ranked += 10
        scored.append((ranked + semantic_bonus, ranked, entry))
    scored.sort(key=lambda row: (row[0], row[1]), reverse=True)
    return scored[0][2]


@dataclass
class DiagnosedCause:
    cause_id: str
    display: str
    cause_type: str
    actual_proposition: str
    counterfactual_repair: str
    why_it_matters: str
    validation_method: str
    replay_status: Optional[str]
    execution_validation: str
    validation_class: str
    confidence: str
    minimality: str
    responsibility: float
    causal_position: str
    selection_eligibility: str
    member_cause_ids: List[str] = field(default_factory=list)
    provenance: List[str] = field(default_factory=list)
    ancestry: List[str] = field(default_factory=list)
    descendants: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "cause_id": self.cause_id,
            "display": self.display,
            "cause_type": self.cause_type,
            "actual_proposition": self.actual_proposition,
            "counterfactual_repair": self.counterfactual_repair,
            "why_it_matters": self.why_it_matters,
            "validation_method": self.validation_method,
            "replay_status": self.replay_status,
            "execution_validation": self.execution_validation,
            "validation_class": self.validation_class,
            "confidence": self.confidence,
            "minimality": self.minimality,
            "responsibility": self.responsibility,
            "causal_position": self.causal_position,
            "selection_eligibility": self.selection_eligibility,
            "member_cause_ids": list(self.member_cause_ids),
            "provenance": list(self.provenance),
            "ancestry": list(self.ancestry),
            "descendants": list(self.descendants),
            "metadata": dict(self.metadata),
        }


@dataclass
class SelectionTraceEntry:
    cause_id: str
    decision: str
    reason: str
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "cause_id": self.cause_id,
            "decision": self.decision,
            "reason": self.reason,
            "details": dict(self.details),
        }


@dataclass
class FinalCausalDiagnosis:
    analysis_available: bool = True
    primary_root_cause: Optional[Dict[str, Any]] = None
    primary_root_cause_v2: Optional[str] = None
    primary_root_cause_v2_display: Optional[str] = None
    co_root_causes: List[Dict[str, Any]] = field(default_factory=list)
    upstream_causes: List[Dict[str, Any]] = field(default_factory=list)
    intermediate_causes: List[Dict[str, Any]] = field(default_factory=list)
    proximate_causes: List[Dict[str, Any]] = field(default_factory=list)
    alternative_actual_causes: List[Dict[str, Any]] = field(default_factory=list)
    explanandum_excluded: List[Dict[str, Any]] = field(default_factory=list)
    replay_contradicted: List[Dict[str, Any]] = field(default_factory=list)
    inconclusive_causes: List[Dict[str, Any]] = field(default_factory=list)
    causal_chain: List[Dict[str, Any]] = field(default_factory=list)
    evidence_summary: Dict[str, Any] = field(default_factory=dict)
    selection_trace: List[Dict[str, Any]] = field(default_factory=list)
    validation_class: str = VALCLASS_UNRESOLVED
    cause_type: str = TYPE_UNKNOWN
    note: str = (
        "Final causal diagnosis synthesizes Phase-12 ledger + Phase-13 replay. "
        "Does not overwrite MissionExplanation.root_cause or HP truth values."
    )
    consumed_by_legacy_root: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "analysis_available": self.analysis_available,
            "primary_root_cause": self.primary_root_cause,
            "primary_root_cause_v2": self.primary_root_cause_v2,
            "primary_root_cause_v2_display": self.primary_root_cause_v2_display,
            "co_root_causes": list(self.co_root_causes),
            "upstream_causes": list(self.upstream_causes),
            "intermediate_causes": list(self.intermediate_causes),
            "proximate_causes": list(self.proximate_causes),
            "alternative_actual_causes": list(self.alternative_actual_causes),
            "explanandum_excluded": list(self.explanandum_excluded),
            "excluded_causes": list(self.explanandum_excluded),
            "replay_contradicted": list(self.replay_contradicted),
            "inconclusive_causes": list(self.inconclusive_causes),
            "inconclusive": list(self.inconclusive_causes),
            "causal_chain": list(self.causal_chain),
            "evidence_summary": dict(self.evidence_summary),
            "selection_trace": list(self.selection_trace),
            "validation_class": self.validation_class,
            "cause_type": self.cause_type,
            "note": self.note,
            "consumed_by_legacy_root": False,
        }


class FinalCausalDiagnosisSynthesizer:
    """Deterministic topology-first final diagnosis."""

    def synthesize(
        self,
        ledger: CausalEvidenceLedger,
        *,
        hypotheses: Optional[SemanticHypothesisAnalysis] = None,
        mission_failure: bool = True,
        v2_active: bool = False,
    ) -> FinalCausalDiagnosis:
        out = FinalCausalDiagnosis()
        trace: List[SelectionTraceEntry] = []
        entries = list(ledger.entries)
        by_id = {e.cause_id: e for e in entries}

        v2_ctx = None
        if v2_active:
            from btrace.shared.synthesis_eligibility import (
                CAUSAL_CANDIDATE,
                v2_root_eligibility_for_synthesis,
            )

            eligibility, v2_ctx = v2_root_eligibility_for_synthesis(ledger, entries, hypotheses)
            preserved_labels = {CAUSAL_CANDIDATE, ELIG_SUBSUMED, ELIG_FACTUALLY_INCONSISTENT}
        else:
            preserved_labels = set()
            eligibility: Dict[str, str] = {}
            for entry in entries:
                if entry.admissibility == EXPLANANDUM_EXCLUDED:
                    eligibility[entry.cause_id] = ELIG_EXPLANANDUM
                elif not entry.actual_cause:
                    eligibility[entry.cause_id] = ELIG_NOT_ACTUAL
                elif entry.admissibility != ADMISSIBLE:
                    eligibility[entry.cause_id] = ELIG_INADMISSIBLE
                elif _is_replay_contradicted(entry):
                    eligibility[entry.cause_id] = ELIG_REPLAY_CONTRADICTED
                else:
                    eligibility[entry.cause_id] = ELIGIBLE

        def _is_root_competing(status: Optional[str]) -> bool:
            return status == ELIGIBLE

        def _is_preserved_candidate(status: Optional[str]) -> bool:
            return status in preserved_labels or status == ELIGIBLE

        groups: Dict[str, List[CausalEvidenceEntry]] = {}
        for entry in entries:
            if not _is_root_competing(eligibility.get(entry.cause_id)):
                continue
            if entry.group_id and entry.same_underlying_event:
                peers = [
                    e
                    for e in entries
                    if e.group_id == entry.group_id and _is_root_competing(eligibility.get(e.cause_id))
                ]
                if len(peers) > 1:
                    groups.setdefault(entry.group_id, peers)

        for link in ledger.reconciliation or []:
            if link.status != REC_EQUIVALENT:
                continue
            members = [
                by_id[cid]
                for cid in link.cause_ids
                if cid in by_id and _is_root_competing(eligibility.get(cid))
            ]
            if len(members) < 2:
                continue
            gid = link.group_id or f"equiv:{'|'.join(sorted(link.cause_ids))}"
            groups[gid] = members

        used_ids: Set[str] = set()
        logical: List[DiagnosedCause] = []
        preserved: List[DiagnosedCause] = []
        member_to_logical: Dict[str, str] = {}

        for gid, members in groups.items():
            unique_members = []
            seen = set()
            for member in members:
                if member.cause_id in seen:
                    continue
                seen.add(member.cause_id)
                unique_members.append(member)
            if len(unique_members) < 2:
                continue
            canonical = _prefer_semantic(unique_members)
            diagnosed = self._to_diagnosed(canonical, unique_members, ELIGIBLE, v2_ctx=v2_ctx)
            diagnosed.metadata["equivalence_group"] = gid
            logical.append(diagnosed)
            for member in unique_members:
                used_ids.add(member.cause_id)
                member_to_logical[member.cause_id] = diagnosed.cause_id
                if member.cause_id != canonical.cause_id:
                    eligibility[member.cause_id] = ELIG_MERGED
                    trace.append(
                        SelectionTraceEntry(
                            member.cause_id,
                            "merged",
                            "REPRESENTATIONAL_EQUIVALENT with canonical cause",
                            {"canonical": diagnosed.cause_id},
                        )
                    )

        for entry in entries:
            if entry.cause_id in used_ids:
                continue
            status = eligibility.get(entry.cause_id)
            if _is_root_competing(status):
                diagnosed = self._to_diagnosed(entry, [entry], ELIGIBLE, v2_ctx=v2_ctx)
                logical.append(diagnosed)
                member_to_logical[entry.cause_id] = diagnosed.cause_id
                used_ids.add(entry.cause_id)
            elif v2_active and _is_preserved_candidate(status):
                diagnosed = self._to_diagnosed(entry, [entry], status or ELIG_NOT_ACTUAL, v2_ctx=v2_ctx)
                preserved.append(diagnosed)
                member_to_logical[entry.cause_id] = diagnosed.cause_id
                used_ids.add(entry.cause_id)
                trace.append(
                    SelectionTraceEntry(
                        entry.cause_id,
                        "preserved_candidate",
                        "causal candidate retained but excluded from independent root competition",
                        {"selection_eligibility": status},
                    )
                )

        logical_by_id = {c.cause_id: c for c in logical}
        for cause in logical:
            remapped_anc = []
            for anc in cause.ancestry:
                remapped = member_to_logical.get(anc, anc)
                if remapped in logical_by_id and remapped != cause.cause_id and remapped not in remapped_anc:
                    remapped_anc.append(remapped)
            cause.ancestry = remapped_anc
            remapped_desc = []
            for desc in cause.descendants:
                remapped = member_to_logical.get(desc, desc)
                if remapped in logical_by_id and remapped != cause.cause_id and remapped not in remapped_desc:
                    remapped_desc.append(remapped)
            cause.descendants = remapped_desc

        eligible_ids = set(logical_by_id)
        root_candidates: List[DiagnosedCause] = []
        for cause in logical:
            anc_eligible = [a for a in cause.ancestry if a in eligible_ids]
            if not anc_eligible:
                root_candidates.append(cause)
                trace.append(
                    SelectionTraceEntry(
                        cause.cause_id,
                        "root_candidate",
                        "eligible actual cause; admissible; no eligible ancestor",
                        {
                            "replay": cause.replay_status,
                            "execution_validation": cause.execution_validation,
                            "position": cause.causal_position,
                        },
                    )
                )
            else:
                trace.append(
                    SelectionTraceEntry(
                        cause.cause_id,
                        "non_root",
                        "eligible but has eligible ancestor(s)",
                        {"ancestors": anc_eligible, "position": cause.causal_position},
                    )
                )

        disambiguation_by_cause: Dict[str, Any] = {}
        if hypotheses is not None:
            from btrace.shared.causal_intervention_disambiguation import (
                assess_entries,
                select_root_candidates_after_disambiguation,
            )

            eligible_entries = [
                e for e in entries if _is_root_competing(eligibility.get(e.cause_id))
            ]
            disambiguation_by_cause = assess_entries(eligible_entries, hypotheses)
            for cause in logical:
                assess = disambiguation_by_cause.get(cause.cause_id)
                if assess is not None:
                    cause.metadata["causal_disambiguation"] = assess.to_dict()
            if root_candidates and disambiguation_by_cause:
                retained_ids, demoted_ids, _ = select_root_candidates_after_disambiguation(
                    [c.cause_id for c in root_candidates],
                    disambiguation_by_cause,
                )
                if demoted_ids:
                    demoted_set = set(demoted_ids)
                    demoted_causes = [c for c in root_candidates if c.cause_id in demoted_set]
                    root_candidates = [c for c in root_candidates if c.cause_id in retained_ids]
                    root_ids = {c.cause_id for c in root_candidates}
                    for cause in demoted_causes:
                        cause.selection_eligibility = ELIG_COMPENSATORY_REPAIR
                        assess = disambiguation_by_cause.get(cause.cause_id)
                        trace.append(
                            SelectionTraceEntry(
                                cause.cause_id,
                                "compensatory_repair_demoted",
                                (
                                    "replay-confirmed compensatory intervention; "
                                    "retained as repair alternative not diagnostic root"
                                ),
                                {
                                    "intervention_class": (
                                        assess.intervention_class if assess else None
                                    ),
                                    "authority_reason": (
                                        assess.authority_reason if assess else None
                                    ),
                                },
                            )
                        )

        explanandum: List[Dict[str, Any]] = []
        contradicted: List[Dict[str, Any]] = []
        for entry in entries:
            status = eligibility.get(entry.cause_id)
            if status == ELIG_EXPLANANDUM and entry.actual_cause:
                diagnosed = self._to_diagnosed(entry, [entry], ELIG_EXPLANANDUM)
                explanandum.append(diagnosed.to_dict())
                trace.append(
                    SelectionTraceEntry(
                        entry.cause_id,
                        "explanandum_excluded",
                        "OUTCOME / explanandum representation; never primary/co-root",
                        {"admissibility": entry.admissibility},
                    )
                )
            elif status == ELIG_REPLAY_CONTRADICTED:
                diagnosed = self._to_diagnosed(entry, [entry], ELIG_REPLAY_CONTRADICTED)
                contradicted.append(diagnosed.to_dict())
                trace.append(
                    SelectionTraceEntry(
                        entry.cause_id,
                        "replay_contradicted",
                        "symbolic actual cause contradicted by executable replay; not eligible for primary",
                        {
                            "replay_validation": _replay_status(entry),
                            "initial_state_equivalence": _init_equiv(entry),
                        },
                    )
                )

        upstream: List[DiagnosedCause] = []
        intermediate: List[DiagnosedCause] = []
        proximate: List[DiagnosedCause] = []
        root_ids = {c.cause_id for c in root_candidates}
        for cause in logical:
            anc_eligible = [a for a in cause.ancestry if a in eligible_ids]
            if cause.cause_id in root_ids:
                if cause.causal_position in {POS_UPSTREAM, POS_ENV_ROOT}:
                    upstream.append(cause)
                elif cause.causal_position in {POS_PROXIMATE, POS_TERMINAL}:
                    # Sole root may itself be the proximate mechanism.
                    proximate.append(cause)
                elif cause.causal_position == POS_INTERMEDIATE:
                    intermediate.append(cause)
                continue
            if cause.causal_position == POS_INTERMEDIATE or (
                anc_eligible and cause.cause_type in {TYPE_STATE, TYPE_BEHAVIOR_EFFECT}
            ):
                intermediate.append(cause)
                trace.append(
                    SelectionTraceEntry(
                        cause.cause_id,
                        "intermediate",
                        "eligible descendant of root candidate / intermediate position",
                        {"ancestors": anc_eligible},
                    )
                )
            elif cause.causal_position in {POS_PROXIMATE, POS_TERMINAL} or (
                cause.cause_type == TYPE_BEHAVIOR_EXEC and anc_eligible
            ):
                proximate.append(cause)
                trace.append(
                    SelectionTraceEntry(
                        cause.cause_id,
                        "proximate",
                        "nearest validated mechanism/state to mission failure along ancestry",
                        {"ancestors": anc_eligible},
                    )
                )
            elif anc_eligible:
                intermediate.append(cause)
            else:
                proximate.append(cause)

        primary: Optional[DiagnosedCause] = None
        co_roots: List[DiagnosedCause] = []
        primary_key: Optional[str] = None
        primary_display: Optional[str] = None

        if not root_candidates:
            if contradicted and not logical:
                primary_key = PRIMARY_NO_REPLAY_ROOT
                primary_display = PRIMARY_NO_REPLAY_ROOT
                out.validation_class = VALCLASS_UNRESOLVED
                out.cause_type = TYPE_UNKNOWN
                trace.append(
                    SelectionTraceEntry(
                        PRIMARY_NO_REPLAY_ROOT,
                        "primary",
                        "no remaining validated eligible root; contradicted symbolic causes retained separately",
                        {"replay_contradicted": [c["cause_id"] for c in contradicted]},
                    )
                )
            else:
                primary_key = PRIMARY_UNKNOWN
                primary_display = PRIMARY_UNKNOWN
                out.validation_class = VALCLASS_UNRESOLVED
                out.cause_type = TYPE_UNKNOWN
                trace.append(
                    SelectionTraceEntry(
                        PRIMARY_UNKNOWN,
                        "primary",
                        "no eligible validated root candidate",
                        {},
                    )
                )
        elif len(root_candidates) == 1:
            primary = root_candidates[0]
            primary_key = primary.cause_id
            primary_display = primary.display
            out.validation_class = primary.validation_class
            out.cause_type = primary.cause_type
            if primary.causal_position in {POS_UPSTREAM, POS_ENV_ROOT} and all(
                c.cause_id != primary.cause_id for c in upstream
            ):
                upstream = [primary] + upstream
            trace.append(
                SelectionTraceEntry(
                    primary.cause_id,
                    "primary",
                    "unique root candidate",
                    {"validation_class": primary.validation_class},
                )
            )
        else:
            co_roots = list(root_candidates)
            primary_key = PRIMARY_MULTIPLE
            primary_display = PRIMARY_MULTIPLE
            out.cause_type = TYPE_MULTIPLE
            out.validation_class = VALCLASS_UNRESOLVED
            classes = [c.validation_class for c in co_roots]
            for preferred in (VALCLASS_REPLAY, VALCLASS_STRUCTURAL, VALCLASS_SYMBOLIC, VALCLASS_MULTI):
                if preferred in classes:
                    out.validation_class = preferred
                    break
            for root in co_roots:
                if root.causal_position in {POS_UPSTREAM, POS_ENV_ROOT} and all(
                    c.cause_id != root.cause_id for c in upstream
                ):
                    upstream.append(root)
            trace.append(
                SelectionTraceEntry(
                    PRIMARY_MULTIPLE,
                    "primary",
                    "multiple independent eligible root candidates; retained as co-roots",
                    {"co_root_ids": [c.cause_id for c in co_roots]},
                )
            )

        chain_ids: Set[str] = set()
        if primary is not None:
            chain_ids.add(primary.cause_id)
            chain_ids.update(self._descendants_closure(primary.cause_id, logical_by_id))
        elif co_roots:
            for root in co_roots:
                chain_ids.add(root.cause_id)
                chain_ids.update(self._descendants_closure(root.cause_id, logical_by_id))

        alternatives: List[DiagnosedCause] = []
        for cause in logical:
            if cause.cause_id in chain_ids:
                continue
            if cause in co_roots:
                continue
            alternatives.append(cause)
            trace.append(
                SelectionTraceEntry(
                    cause.cause_id,
                    "alternative",
                    "eligible actual cause not on selected primary causal chain",
                    {},
                )
            )

        for cause in preserved:
            if cause.selection_eligibility == ELIG_SUBSUMED:
                intermediate.append(cause)
                trace.append(
                    SelectionTraceEntry(
                        cause.cause_id,
                        "downstream_projection",
                        "causal candidate subsumed by upstream root; retained as intermediate condition",
                        {},
                    )
                )
            elif cause.selection_eligibility == ELIG_FACTUALLY_INCONSISTENT:
                contradicted.append(cause.to_dict())
                trace.append(
                    SelectionTraceEntry(
                        cause.cause_id,
                        "factually_inconsistent",
                        "causal candidate contradicts established execution evidence; not root eligible",
                        {},
                    )
                )
            else:
                alternatives.append(cause)

        inconclusive: List[Dict[str, Any]] = []
        for row in ledger.inconclusive or []:
            inconclusive.append(dict(row) if isinstance(row, Mapping) else {"note": str(row)})
        if hypotheses is not None:
            for hyp in hypotheses.hypotheses or []:
                if any(e.hypothesis_id == hyp.hypothesis_id and e.actual_cause for e in entries):
                    continue
                inconclusive.append(
                    {
                        "cause_id": f"hypothesis:{hyp.hypothesis_id}",
                        "hypothesis_id": hyp.hypothesis_id,
                        "hypothesis_type": hyp.hypothesis_type,
                        "subject": hyp.subject,
                        "causal_status": getattr(hyp, "causal_status", None),
                        "note": "Hypothesis retained; not promoted to final root",
                    }
                )

        chain_seed = primary.cause_id if primary is not None else (
            co_roots[0].cause_id if co_roots else None
        )
        causal_chain = self._build_chain(chain_seed, logical_by_id, mission_failure=mission_failure)

        out.primary_root_cause = (
            primary.to_dict()
            if primary is not None
            else (
                {"cause_id": primary_key, "display": primary_display, "cause_type": out.cause_type}
                if primary_key
                else None
            )
        )
        out.primary_root_cause_v2 = primary_key
        out.primary_root_cause_v2_display = primary_display
        out.co_root_causes = [c.to_dict() for c in co_roots]
        out.upstream_causes = [c.to_dict() for c in upstream]
        out.intermediate_causes = [c.to_dict() for c in intermediate]
        out.proximate_causes = [c.to_dict() for c in proximate]
        out.alternative_actual_causes = [c.to_dict() for c in alternatives]
        out.explanandum_excluded = explanandum
        out.replay_contradicted = contradicted
        out.inconclusive_causes = inconclusive
        out.causal_chain = causal_chain
        out.selection_trace = [t.to_dict() for t in trace]
        out.evidence_summary = {
            "eligible_logical_causes": len(logical),
            "root_candidates": len(root_candidates),
            "explanandum_excluded": len(explanandum),
            "replay_contradicted": len(contradicted),
            "co_roots": len(co_roots),
            "policy": "topology_first_no_numeric_score",
            "evidence_order_for_equivalence_only": [
                "EXECUTABLE_REPLAY",
                "STRUCTURAL_COUNTERFACTUAL",
                "DIRECT_SYMBOLIC_STATE/DIRECT_EFFECT_REPAIR",
                "CONTRACT_SIMULATION",
                "MULTI_STEP_CONTRACT_SIMULATION",
                "TRACE_ONLY",
            ],
        }
        if v2_ctx is not None:
            out.evidence_summary.update(v2_ctx.metrics)
            out.evidence_summary["v2_root_eligibility"] = {
                cid: rec.to_dict() for cid, rec in v2_ctx.records.items()
            }
            out.evidence_summary["v2_hypothesis_relations"] = [
                rel.to_dict() for rel in v2_ctx.relations
            ]
            out.evidence_summary["v2_relation_roles"] = {
                cid: rec.relation_role for cid, rec in v2_ctx.records.items()
            }
            out.evidence_summary["policy"] = "v2_relation_aware_synthesis"
        if disambiguation_by_cause:
            out.evidence_summary["causal_disambiguation"] = {
                cid: assess.to_dict() for cid, assess in disambiguation_by_cause.items()
            }
            out.evidence_summary["policy"] = (
                "v2_relation_aware_synthesis_with_causal_disambiguation"
                if v2_ctx is not None
                else "topology_first_with_causal_disambiguation"
            )
        return out

    def _to_diagnosed(
        self,
        canonical: CausalEvidenceEntry,
        members: Sequence[CausalEvidenceEntry],
        eligibility: str,
        *,
        v2_ctx: Optional[Any] = None,
    ) -> DiagnosedCause:
        prop = _proposition(canonical)
        cause_type = _cause_type(canonical)
        provenance: List[str] = []
        seen: Set[str] = set()
        for member in members:
            for item in list(member.provenance or []) + [member.source, member.evidence_method or ""]:
                if not item or item in seen:
                    continue
                seen.add(item)
                provenance.append(item)
        ancestry: List[str] = []
        descendants: List[str] = []
        for member in members:
            for anc in member.ancestry or []:
                if anc not in ancestry:
                    ancestry.append(anc)
            for desc in member.descendants or []:
                if desc not in descendants:
                    descendants.append(desc)
        meta = {
            "legacy_source": any(m.source == SOURCE_LEGACY for m in members),
            "semantic_source": any(m.source == SOURCE_SEMANTIC for m in members),
            "subject": canonical.subject,
            "hypothesis_id": canonical.hypothesis_id,
            "node_name": canonical.node_name,
        }
        if v2_ctx is not None:
            rec = v2_ctx.records.get(canonical.cause_id)
            if rec is not None:
                meta["v2_root_eligibility"] = rec.to_dict()
                meta["v2_relation_role"] = rec.relation_role
        return DiagnosedCause(
            cause_id=canonical.cause_id,
            display=prop,
            cause_type=cause_type,
            actual_proposition=prop,
            counterfactual_repair=_counterfactual_repair(canonical),
            why_it_matters=self._why(cause_type),
            validation_method=normalize_evidence_method(canonical.evidence_method),
            replay_status=_replay_status(canonical),
            execution_validation=_execution_validation(canonical),
            validation_class=_validation_class(canonical),
            confidence=_confidence(canonical),
            minimality="singleton" if len(canonical.causal_variables or []) <= 1 else "conjunctive_set",
            responsibility=max(float(m.responsibility or 0.0) for m in members),
            causal_position=canonical.causal_position,
            selection_eligibility=eligibility,
            member_cause_ids=[m.cause_id for m in members],
            provenance=provenance,
            ancestry=ancestry,
            descendants=descendants,
            metadata=meta,
        )

    def _why(self, cause_type: str) -> str:
        return {
            TYPE_BT_STRUCTURE: (
                "Upstream structural omission/presence change alters availability of required behavior."
            ),
            TYPE_BEHAVIOR_SELECTION: (
                "Wrong behavior occupies a structural role; replacing it with the "
                "hypothesis-qualified alternative changes mission availability."
            ),
            TYPE_STATE: (
                "Required state was false and carried the failure between upstream mechanism and proximate event."
            ),
            TYPE_BEHAVIOR_EXEC: "Behavior execution failure is a validated mechanism on the path to mission failure.",
            TYPE_BEHAVIOR_EFFECT: "Behavior executed without realizing required effects.",
            TYPE_PARAMETER: "Parameter grounding mismatch changes which world entities the behavior acts on.",
            TYPE_ENVIRONMENT: "Environmental/exogenous state accounts for failure without requiring a BT fault.",
            TYPE_BT_CONTROL: "Control-flow/ordering prevents a necessary producer from enabling a consumer.",
        }.get(cause_type, "Validated admissible actual cause under the current evidence ledger.")

    def _descendants_closure(self, root_id: str, by_id: Mapping[str, DiagnosedCause]) -> Set[str]:
        out: Set[str] = set()
        stack = list(by_id[root_id].descendants) if root_id in by_id else []
        while stack:
            cid = stack.pop()
            if cid in out or cid not in by_id:
                continue
            out.add(cid)
            stack.extend(by_id[cid].descendants)
        for cid, cause in by_id.items():
            if root_id in cause.ancestry:
                out.add(cid)
        return out

    def _build_chain(
        self,
        seed_id: Optional[str],
        by_id: Mapping[str, DiagnosedCause],
        *,
        mission_failure: bool,
    ) -> List[Dict[str, Any]]:
        if not seed_id or seed_id not in by_id:
            return []
        ordered: List[DiagnosedCause] = [by_id[seed_id]]
        visited = {seed_id}
        frontier = [seed_id]
        rank = {
            POS_UPSTREAM: 0,
            POS_ENV_ROOT: 0,
            POS_INTERMEDIATE: 1,
            POS_PROXIMATE: 2,
            POS_TERMINAL: 3,
        }
        while frontier:
            current = frontier.pop(0)
            children = []
            for cid, cause in by_id.items():
                if cid in visited:
                    continue
                if current in cause.ancestry or cid in by_id[current].descendants:
                    children.append(cause)
            children.sort(key=lambda c: (rank.get(c.causal_position, 9), c.cause_id))
            for child in children:
                visited.add(child.cause_id)
                ordered.append(child)
                frontier.append(child.cause_id)

        chain: List[Dict[str, Any]] = []
        for index, cause in enumerate(ordered):
            if index > 0:
                prev = ordered[index - 1]
                linked = cause.cause_id in prev.descendants or prev.cause_id in cause.ancestry
                chain.append(
                    {
                        "link": "CAUSES" if linked else "UNKNOWN_LINK",
                        "from": prev.cause_id,
                        "to": cause.cause_id,
                    }
                )
            chain.append(
                {
                    "cause_id": cause.cause_id,
                    "display": cause.display,
                    "cause_type": cause.cause_type,
                    "causal_position": cause.causal_position,
                }
            )
        if mission_failure and ordered:
            chain.append({"link": "CAUSES", "from": ordered[-1].cause_id, "to": "MissionFailure"})
            chain.append({"cause_id": "MissionFailure", "display": "MissionFailure", "cause_type": "OUTCOME"})
        return chain


def build_v2_explanation(diagnosis: FinalCausalDiagnosis | Mapping[str, Any]) -> str:
    """Deterministic text explanation from an already-selected diagnosis.

    Does not re-rank or invent causes. Safe for later LLM verbalization of
    the fixed selection only.
    """
    payload = diagnosis.to_dict() if isinstance(diagnosis, FinalCausalDiagnosis) else dict(diagnosis)
    lines = [
        "BTRACE Final Causal Diagnosis (v2)",
        f"Primary root: {payload.get('primary_root_cause_v2_display') or payload.get('primary_root_cause_v2')}",
        f"Cause type: {payload.get('cause_type')}",
        f"Validation: {payload.get('validation_class')}",
    ]
    primary = payload.get("primary_root_cause") or {}
    if isinstance(primary, Mapping) and primary.get("why_it_matters"):
        lines.append(f"Why it matters: {primary.get('why_it_matters')}")
    if isinstance(primary, Mapping) and primary.get("replay_status"):
        lines.append(f"Replay: {primary.get('replay_status')}")
    for label, key in (
        ("Upstream", "upstream_causes"),
        ("Intermediate", "intermediate_causes"),
        ("Proximate", "proximate_causes"),
        ("Co-roots", "co_root_causes"),
        ("Alternatives", "alternative_actual_causes"),
        ("Excluded outcome", "explanandum_excluded"),
        ("Replay contradicted", "replay_contradicted"),
    ):
        items = payload.get(key) or []
        if not items:
            continue
        rendered = ", ".join(
            str(item.get("display") or item.get("cause_id")) for item in items if isinstance(item, Mapping)
        )
        lines.append(f"{label}: {rendered}")
    chain = payload.get("causal_chain") or []
    if chain:
        displays = []
        for item in chain:
            if not isinstance(item, Mapping):
                continue
            if item.get("link"):
                displays.append("↓" if item.get("link") == "CAUSES" else f"↓[{item.get('link')}]")
            else:
                displays.append(str(item.get("display") or item.get("cause_id")))
        lines.append("Causal chain: " + " ".join(displays))
    why = [
        t
        for t in (payload.get("selection_trace") or [])
        if isinstance(t, Mapping) and t.get("decision") == "primary"
    ]
    if why:
        lines.append(f"Why selected: {why[0].get('reason')}")
    return "\n".join(lines) + "\n"
