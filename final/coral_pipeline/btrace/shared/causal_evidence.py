"""Phase-12 causal evidence ledger.

Reconciles legacy Step-4 HP and Phase-11 semantic actual causes into one
explanatory view. Does not select a final root cause, does not rewrite HP or
semantic truth values, and does not run executable replay.

The ledger answers: which actual causes are known, what semantic role each
plays, how they relate, and under which evidence/assumptions they were
validated. It does not answer which single cause BTRACE should return.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from btrace.shared.behavior_contract import BehaviorContract
from btrace.shared.causal_gap import CausalGapAnalysis
from btrace.shared.data_types import CausalityResult, FailureNode
from btrace.shared.requirement_graph import RequirementGraphForest
from btrace.shared.semantic_causality import (
    EVIDENCE_CONTRACT,
    EVIDENCE_MULTI_STEP,
    EVIDENCE_STRUCTURAL,
    EVIDENCE_SYMBOLIC,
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
    SemanticActualCauseAnalysis,
    SemanticActualCauseResult,
)
from btrace.shared.semantic_fault import SemanticFaultHypothesis, SemanticHypothesisAnalysis
from btrace.shared.state_model import (
    ROLE_ENVIRONMENT,
    ROLE_MECHANISM,
    ROLE_OUTCOME,
    ROLE_STATE_REQUIREMENT,
)
from btrace.shared.status_lookup import COMPOSITE_NODE_TYPES

SOURCE_LEGACY = "LEGACY_HP"
SOURCE_SEMANTIC = "SEMANTIC_HP"
SOURCE_REPLAY = "EXECUTABLE_REPLAY_VALIDATED"

ROLE_STRUCTURE = "STRUCTURE"
ROLE_CONTROL = "CONTROL"
ROLE_PARAMETER = "PARAMETER"
ROLE_RUNTIME = "RUNTIME"
ROLE_UNKNOWN = "UNKNOWN"
ROLE_EFFECT = "EFFECT"
ROLE_STATE = "STATE"

ADMISSIBLE = "ADMISSIBLE"
EXPLANANDUM_EXCLUDED = "EXPLANANDUM_EXCLUDED"
REDUNDANT_REPRESENTATION = "REDUNDANT_REPRESENTATION"
INSUFFICIENT_SEMANTICS = "INSUFFICIENT_SEMANTICS"
ADMISSIBILITY_UNKNOWN = "UNKNOWN"

POS_UPSTREAM = "UPSTREAM"
POS_INTERMEDIATE = "INTERMEDIATE"
POS_PROXIMATE = "PROXIMATE"
POS_TERMINAL = "TERMINAL_MECHANISM"
POS_ENV_ROOT = "ENVIRONMENTAL_ROOT"
POS_OUTCOME = "OUTCOME"
POS_UNKNOWN = "UNKNOWN"

REC_AGREE = "AGREE"
REC_LEGACY_ONLY = "LEGACY_ONLY"
REC_SEMANTIC_ONLY = "SEMANTIC_ONLY"
REC_EQUIVALENT = "REPRESENTATIONAL_EQUIVALENT"
REC_CONFLICT = "CONFLICT"

EVIDENCE_TRACE = "TRACE_ONLY"
EVIDENCE_DIRECT_STATE = "DIRECT_SYMBOLIC_STATE"
EVIDENCE_DIRECT_EFFECT = "DIRECT_EFFECT_REPAIR"
EVIDENCE_MULTI_STEP_CONTRACT = "MULTI_STEP_CONTRACT_SIMULATION"
EVIDENCE_EXECUTABLE = "EXECUTABLE_REPLAY"

EVIDENCE_STRENGTH_PARTIAL_ORDER = (
    EVIDENCE_TRACE,
    EVIDENCE_CONTRACT,
    EVIDENCE_MULTI_STEP_CONTRACT,
    EVIDENCE_DIRECT_STATE,
    EVIDENCE_DIRECT_EFFECT,
    EVIDENCE_STRUCTURAL,
    EVIDENCE_EXECUTABLE,
)

ASSUME_NO_REPLAY = "NO_PHYSICAL_REPLAY"
ASSUME_SYMBOLIC_EFFECT = "SYMBOLIC_EFFECT_APPLICATION"
ASSUME_STATE_REPAIR = "STATE_REPAIR"
ASSUME_CONTRACT = "SUCCESSFUL_CONTRACT_EXECUTION"


def normalize_evidence_method(raw: Optional[str]) -> str:
    text = str(raw or "")
    if text in {
        EVIDENCE_EXECUTABLE,
        "EXECUTABLE_REPLAY",
        "EXECUTABLE_REPLAY_RESOLVED_UNKNOWN",
    }:
        return EVIDENCE_EXECUTABLE if text != "EXECUTABLE_REPLAY_RESOLVED_UNKNOWN" else text
    if text in {EVIDENCE_MULTI_STEP, EVIDENCE_MULTI_STEP_CONTRACT, "MULTI_STEP_SIMULATION"}:
        return EVIDENCE_MULTI_STEP_CONTRACT
    if text in {EVIDENCE_CONTRACT, "CONTRACT_SIMULATION"}:
        return EVIDENCE_CONTRACT
    if "EFFECT" in text:
        return EVIDENCE_DIRECT_EFFECT
    if text in {EVIDENCE_SYMBOLIC, EVIDENCE_DIRECT_STATE, "DIRECT_STATE_REPAIR", "SYMBOLIC_STATE"}:
        return EVIDENCE_DIRECT_STATE
    if "STRUCTURAL" in text or text == EVIDENCE_STRUCTURAL:
        return EVIDENCE_STRUCTURAL
    if not text:
        return EVIDENCE_TRACE
    return text


def needs_replay(method: str) -> bool:
    # Phase-16 replay-resolved causes already used executable replay for AC2.
    if method in {"EXECUTABLE_REPLAY_RESOLVED_UNKNOWN", EVIDENCE_EXECUTABLE}:
        return False
    return method in {EVIDENCE_CONTRACT, EVIDENCE_MULTI_STEP_CONTRACT}


@dataclass
class CausalEvidenceEntry:
    cause_id: str
    source: str
    causal_variables: List[Dict[str, Any]] = field(default_factory=list)
    actual_cause: bool = False
    ac1: bool = False
    ac2: bool = False
    ac3: bool = False
    responsibility: float = 0.0
    semantic_role: str = ROLE_UNKNOWN
    causal_position: str = POS_UNKNOWN
    admissibility: str = ADMISSIBILITY_UNKNOWN
    evidence_method: str = EVIDENCE_TRACE
    assumptions: List[str] = field(default_factory=list)
    ancestry: List[str] = field(default_factory=list)
    descendants: List[str] = field(default_factory=list)
    alternatives: List[str] = field(default_factory=list)
    provenance: List[str] = field(default_factory=list)
    subject: Optional[str] = None
    stable_identity: Optional[str] = None
    group_id: Optional[str] = None
    same_underlying_event: bool = False
    minimal_set_id: Optional[str] = None
    hypothesis_id: Optional[str] = None
    node_name: Optional[str] = None
    needs_stronger_validation: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)
    replay_validation: Optional[str] = None
    replay_outcome: Optional[str] = None
    initial_state_equivalence: Optional[str] = None
    replay_trace_reference: Optional[str] = None
    symbolic_replay_conflict: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "cause_id": self.cause_id,
            "source": self.source,
            "causal_variables": list(self.causal_variables),
            "actual_cause": self.actual_cause,
            "ac1": self.ac1,
            "ac2": self.ac2,
            "ac3": self.ac3,
            "responsibility": self.responsibility,
            "semantic_role": self.semantic_role,
            "causal_position": self.causal_position,
            "admissibility": self.admissibility,
            "evidence_method": self.evidence_method,
            "assumptions": list(self.assumptions),
            "ancestry": list(self.ancestry),
            "descendants": list(self.descendants),
            "alternatives": list(self.alternatives),
            "provenance": list(self.provenance),
            "subject": self.subject,
            "stable_identity": self.stable_identity,
            "group_id": self.group_id,
            "same_underlying_event": self.same_underlying_event,
            "minimal_set_id": self.minimal_set_id,
            "hypothesis_id": self.hypothesis_id,
            "node_name": self.node_name,
            "needs_stronger_validation": self.needs_stronger_validation,
            "metadata": dict(self.metadata),
            "replay_validation": self.replay_validation,
            "replay_outcome": self.replay_outcome,
            "initial_state_equivalence": self.initial_state_equivalence,
            "replay_trace_reference": self.replay_trace_reference,
            "symbolic_replay_conflict": self.symbolic_replay_conflict,
        }


@dataclass
class ReconciliationLink:
    status: str
    cause_ids: List[str]
    group_id: Optional[str] = None
    same_underlying_event: bool = False
    legacy_model: Optional[str] = None
    semantic_model: Optional[str] = None
    evidence_methods: List[str] = field(default_factory=list)
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "cause_ids": list(self.cause_ids),
            "group_id": self.group_id,
            "same_underlying_event": self.same_underlying_event,
            "legacy_model": self.legacy_model,
            "semantic_model": self.semantic_model,
            "evidence_methods": list(self.evidence_methods),
            "note": self.note,
        }


@dataclass
class CausalRelation:
    source_id: str
    target_id: str
    relation: str
    evidence: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_id": self.source_id,
            "target_id": self.target_id,
            "relation": self.relation,
            "evidence": self.evidence,
        }


@dataclass
class CausalEvidenceLedger:
    analysis_available: bool = True
    note: str = (
        "Causal evidence ledger. Does not select MissionExplanation.root_cause. "
        "actual_cause and admissibility are independent dimensions."
    )
    entries: List[CausalEvidenceEntry] = field(default_factory=list)
    inconclusive: List[Dict[str, Any]] = field(default_factory=list)
    relations: List[CausalRelation] = field(default_factory=list)
    reconciliation: List[ReconciliationLink] = field(default_factory=list)
    minimal_sets: List[Dict[str, Any]] = field(default_factory=list)
    admissible_actual_causes: List[str] = field(default_factory=list)
    explanandum_excluded_actual_causes: List[str] = field(default_factory=list)
    upstream_actual_causes: List[str] = field(default_factory=list)
    intermediate_actual_causes: List[str] = field(default_factory=list)
    proximate_actual_causes: List[str] = field(default_factory=list)
    needs_stronger_validation: List[str] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)
    evidence_strength_partial_order: Tuple[str, ...] = EVIDENCE_STRENGTH_PARTIAL_ORDER
    consumed_by_root_selection: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "analysis_available": self.analysis_available,
            "note": self.note,
            "entries": [e.to_dict() for e in self.entries],
            "inconclusive": list(self.inconclusive),
            "relations": [r.to_dict() for r in self.relations],
            "reconciliation": [r.to_dict() for r in self.reconciliation],
            "minimal_sets": list(self.minimal_sets),
            "admissible_actual_causes": list(self.admissible_actual_causes),
            "explanandum_excluded_actual_causes": list(self.explanandum_excluded_actual_causes),
            "upstream_actual_causes": list(self.upstream_actual_causes),
            "intermediate_actual_causes": list(self.intermediate_actual_causes),
            "proximate_actual_causes": list(self.proximate_actual_causes),
            "needs_stronger_validation": list(self.needs_stronger_validation),
            "metrics": dict(self.metrics),
            "evidence_strength_partial_order": list(self.evidence_strength_partial_order),
            "consumed_by_root_selection": False,
        }


class CausalEvidenceReconciler:
    def __init__(
        self,
        *,
        structure_map: Optional[Mapping[str, FailureNode]] = None,
        contracts: Optional[Sequence[BehaviorContract]] = None,
        requirement_graph: Optional[RequirementGraphForest] = None,
        gap_analysis: Optional[CausalGapAnalysis] = None,
        hypotheses: Optional[SemanticHypothesisAnalysis] = None,
    ) -> None:
        self.structure_map = dict(structure_map or {})
        self.contracts = {c.behavior_id: c for c in (contracts or [])}
        self.requirement_graph = requirement_graph
        self.gap_analysis = gap_analysis
        self.hypotheses = {h.hypothesis_id: h for h in (hypotheses.hypotheses if hypotheses else [])}

    def build(
        self,
        causality_results: Sequence[CausalityResult],
        semantic: SemanticActualCauseAnalysis,
    ) -> CausalEvidenceLedger:
        ledger = CausalEvidenceLedger()
        entries: List[CausalEvidenceEntry] = []
        for row in causality_results:
            entries.append(self._from_legacy(row))
        for row in semantic.results:
            if row.is_actual_cause and row.ac1_passed and row.ac2_passed and row.ac3_passed:
                entries.append(self._from_semantic(row))
            else:
                ledger.inconclusive.append(
                    {
                        "hypothesis_id": row.hypothesis_id,
                        "hypothesis_type": row.hypothesis_type,
                        "causal_status": row.causal_status,
                        "actual_cause": row.is_actual_cause,
                        "ac1": row.ac1_passed,
                        "ac2": row.ac2_passed,
                        "ac3": row.ac3_passed,
                        "eligibility": row.eligibility,
                        "evidence_method": normalize_evidence_method(row.evidence_method),
                    }
                )
        self._link_equivalence(entries)
        relations = self._relations(entries, semantic)
        self._apply_graph(entries, relations)
        self._positions(entries)
        ledger.entries = entries
        ledger.relations = relations
        ledger.reconciliation = self._reconciliation(entries, causality_results)
        ledger.minimal_sets = self._minimal_sets(entries, semantic)
        self._pools(ledger)
        ledger.metrics = self._metrics(ledger, causality_results, semantic)
        return ledger

    def _contract_role(self, name: Optional[str]) -> Optional[str]:
        if not name:
            return None
        contract = self.contracts.get(name)
        if contract is None:
            return None
        meta = contract.metadata or {}
        role = meta.get("semantic_role")
        if role:
            return str(role)
        for pred in contract.requires:
            pred_role = (pred.metadata or {}).get("semantic_role")
            if pred_role:
                return str(pred_role)
        return None

    def _gap_role(self, name: Optional[str]) -> Optional[str]:
        if not name or self.gap_analysis is None:
            return None
        for gap in self.gap_analysis.gaps:
            if gap.consumer_behavior == name and gap.semantic_role:
                return str(gap.semantic_role)
        return None

    def _from_legacy(self, row: CausalityResult) -> CausalEvidenceEntry:
        name = row.node_name
        node = self.structure_map.get(name)
        role_meta = self._contract_role(name) or self._gap_role(name)
        node_type = None if node is None else node.node_type
        if role_meta == ROLE_OUTCOME:
            semantic_role = ROLE_OUTCOME
            admissibility = EXPLANANDUM_EXCLUDED
        elif role_meta == ROLE_ENVIRONMENT:
            semantic_role = ROLE_ENVIRONMENT
            admissibility = ADMISSIBLE if row.is_actual_cause else ADMISSIBILITY_UNKNOWN
        elif role_meta in {ROLE_STATE_REQUIREMENT, ROLE_STATE}:
            semantic_role = ROLE_STATE
            admissibility = ADMISSIBLE
        elif role_meta == ROLE_MECHANISM:
            semantic_role = ROLE_MECHANISM
            admissibility = ADMISSIBLE
        elif node_type in COMPOSITE_NODE_TYPES:
            semantic_role = ROLE_CONTROL
            admissibility = ADMISSIBLE if row.is_actual_cause else ADMISSIBILITY_UNKNOWN
        elif node_type == "Action":
            semantic_role = ROLE_MECHANISM
            admissibility = ADMISSIBLE
        elif node_type == "Condition":
            semantic_role = ROLE_STATE
            admissibility = ADMISSIBLE
        else:
            semantic_role = ROLE_UNKNOWN
            admissibility = INSUFFICIENT_SEMANTICS if row.is_actual_cause else ADMISSIBILITY_UNKNOWN
        method = normalize_evidence_method(row.counterfactual_method or EVIDENCE_STRUCTURAL)
        assumptions = [ASSUME_NO_REPLAY]
        if method == EVIDENCE_STRUCTURAL:
            assumptions.append("STRUCTURAL_NODE_INTERVENTION")
        return CausalEvidenceEntry(
            cause_id=f"legacy:{name}",
            source=SOURCE_LEGACY,
            causal_variables=[
                {
                    "variable_id": f"NodeOutcome({name})",
                    "variable_type": VAR_BEHAVIOR_OUTCOME if node_type == "Action" else "NODE_OUTCOME",
                    "subject": name,
                    "actual_value": row.observed_status,
                    "counterfactual_value": row.intervened_status,
                }
            ],
            actual_cause=bool(row.is_actual_cause),
            ac1=bool(row.ac1_passed),
            ac2=bool(row.ac2_passed),
            ac3=bool(row.ac3_passed),
            responsibility=float(row.responsibility or 0.0),
            semantic_role=semantic_role,
            admissibility=admissibility,
            evidence_method=method,
            assumptions=assumptions,
            provenance=[SOURCE_LEGACY, "STEP4_HP"],
            subject=name,
            stable_identity=name,
            node_name=name,
            needs_stronger_validation=False,
            metadata={"node_type": node_type, "legacy_ac3_constant": True},
        )

    def _semantic_role_for(self, row: SemanticActualCauseResult) -> str:
        types = {v.variable_type for v in row.causal_variables}
        if VAR_ENVIRONMENT_STATE in types:
            return ROLE_ENVIRONMENT
        if VAR_BEHAVIOR_PARAMETER in types:
            return ROLE_PARAMETER
        if VAR_BEHAVIOR_PRESENCE in types or VAR_NODE_PRESENCE in types or VAR_BEHAVIOR_REACHABILITY in types or VAR_BEHAVIOR_EXECUTED in types:
            return ROLE_STRUCTURE
        if VAR_BEHAVIOR_SELECTION in types:
            return ROLE_STRUCTURE
        if VAR_BEHAVIOR_ORDER in types:
            return ROLE_STRUCTURE
        if VAR_BEHAVIOR_EFFECT_REALIZATION in types:
            return ROLE_EFFECT
        if VAR_STATE_VALUE in types:
            return ROLE_STATE
        if VAR_BEHAVIOR_OUTCOME in types:
            return ROLE_MECHANISM
        hyp = self.hypotheses.get(row.hypothesis_id or "")
        if hyp is not None:
            ev_role = (hyp.evidence or {}).get("semantic_role")
            if ev_role == ROLE_OUTCOME:
                return ROLE_OUTCOME
        return ROLE_UNKNOWN

    def _from_semantic(self, row: SemanticActualCauseResult) -> CausalEvidenceEntry:
        role = self._semantic_role_for(row)
        method = normalize_evidence_method(row.evidence_method)
        assumptions = list(row.assumptions or [])
        if ASSUME_NO_REPLAY not in assumptions:
            assumptions.append(ASSUME_NO_REPLAY)
        if method in {EVIDENCE_DIRECT_STATE, EVIDENCE_DIRECT_EFFECT}:
            if any(v.variable_type in {VAR_STATE_VALUE, VAR_ENVIRONMENT_STATE} for v in row.causal_variables):
                if ASSUME_STATE_REPAIR not in assumptions:
                    assumptions.append(ASSUME_STATE_REPAIR)
            elif ASSUME_SYMBOLIC_EFFECT not in assumptions:
                assumptions.append(ASSUME_SYMBOLIC_EFFECT)
        if method in {EVIDENCE_CONTRACT, EVIDENCE_MULTI_STEP_CONTRACT} and ASSUME_CONTRACT not in assumptions:
            assumptions.append(ASSUME_CONTRACT)
        subject = None
        if row.causal_variables:
            subject = row.causal_variables[0].subject
        identity = None
        if len(row.causal_variables) == 1 and row.causal_variables[0].variable_type in {
            VAR_BEHAVIOR_OUTCOME,
            VAR_BEHAVIOR_PRESENCE,
            VAR_NODE_PRESENCE,
            VAR_BEHAVIOR_EXECUTED,
            VAR_BEHAVIOR_SELECTION,
        }:
            identity = row.causal_variables[0].subject
        conjunctive = len(row.causal_variables) > 1 or row.hypothesis_type == "CONJUNCTIVE"
        set_id = f"minset:{row.hypothesis_id}" if conjunctive else None
        admissibility = EXPLANANDUM_EXCLUDED if role == ROLE_OUTCOME else ADMISSIBLE
        return CausalEvidenceEntry(
            cause_id=f"semantic:{row.hypothesis_id}",
            source=SOURCE_SEMANTIC,
            causal_variables=[v.to_dict() for v in row.causal_variables],
            actual_cause=True,
            ac1=True,
            ac2=True,
            ac3=True,
            responsibility=float(row.responsibility or 0.0),
            semantic_role=role,
            admissibility=admissibility,
            evidence_method=method,
            assumptions=assumptions,
            provenance=[SOURCE_SEMANTIC, "PHASE11"],
            subject=subject,
            stable_identity=identity,
            minimal_set_id=set_id,
            hypothesis_id=row.hypothesis_id,
            needs_stronger_validation=needs_replay(method),
            metadata={"hypothesis_type": row.hypothesis_type, "eligibility": row.eligibility},
        )

    def _stamp_entry_provenance(
        self,
        entry: CausalEvidenceEntry,
        row: SemanticActualCauseResult,
        hyp: Optional[SemanticFaultHypothesis],
    ) -> None:
        from btrace.shared.causal_state_consistency import stamp_entry_causal_state

        stamp_entry_causal_state(entry, row, hyp)

    def _stamp_inconclusive_provenance(
        self,
        inconclusive_row: Dict[str, Any],
        row: SemanticActualCauseResult,
        hyp: Optional[SemanticFaultHypothesis],
    ) -> None:
        from btrace.shared.causal_state_consistency import stamp_inconclusive_causal_state

        stamp_inconclusive_causal_state(inconclusive_row, row, hyp)

    def _link_equivalence(self, entries: Sequence[CausalEvidenceEntry]) -> None:
        by_id: Dict[str, List[CausalEvidenceEntry]] = defaultdict(list)
        for entry in entries:
            if entry.stable_identity:
                by_id[entry.stable_identity].append(entry)
        for ident, group in by_id.items():
            sources = {e.source for e in group}
            if SOURCE_LEGACY in sources and SOURCE_SEMANTIC in sources:
                gid = f"group:{ident}"
                for entry in group:
                    entry.group_id = gid
                    entry.same_underlying_event = True

    def _relations(
        self,
        entries: Sequence[CausalEvidenceEntry],
        semantic: SemanticActualCauseAnalysis,
    ) -> List[CausalRelation]:
        by_cause = {e.cause_id: e for e in entries}
        state_by_key: Dict[str, str] = {}
        presence_by_req: Dict[str, str] = {}
        outcome_by_subject: Dict[str, str] = {}
        for entry in entries:
            if entry.source != SOURCE_SEMANTIC:
                continue
            types = {v.get("variable_type") for v in entry.causal_variables}
            if VAR_STATE_VALUE in types or VAR_ENVIRONMENT_STATE in types:
                if entry.subject:
                    state_by_key[str(entry.subject)] = entry.cause_id
            if VAR_BEHAVIOR_PRESENCE in types:
                hyp = self.hypotheses.get(entry.hypothesis_id or "")
                req = None if hyp is None else hyp.related_requirement
                if req:
                    presence_by_req[req] = entry.cause_id
            if VAR_BEHAVIOR_OUTCOME in types and entry.subject:
                outcome_by_subject[str(entry.subject)] = entry.cause_id
        out: List[CausalRelation] = []
        seen = set()

        def add(src: str, dst: str, relation: str, evidence: str) -> None:
            if src == dst or src not in by_cause or dst not in by_cause:
                return
            token = (src, dst, relation)
            if token in seen:
                return
            seen.add(token)
            out.append(CausalRelation(src, dst, relation, evidence))

        for row in semantic.results:
            if not row.is_actual_cause:
                continue
            cid = f"semantic:{row.hypothesis_id}"
            for link in row.ancestry or []:
                parent = link.get("from_hypothesis")
                if parent and parent != row.hypothesis_id:
                    add(f"semantic:{parent}", cid, "produces", "semantic_ancestry")
        for req, presence_id in presence_by_req.items():
            state_id = state_by_key.get(req)
            if state_id:
                add(presence_id, state_id, "produces_state", "requirement_producer")
        if self.requirement_graph is not None:
            for node in self.requirement_graph.nodes.values():
                schema = getattr(node, "behavior_schema", None)
                pred = getattr(node, "predicate", None)
                if schema and pred is not None:
                    src = presence_by_req.get(pred.key) or outcome_by_subject.get(schema)
                    dst = state_by_key.get(pred.key)
                    if src and dst:
                        add(src, dst, "produces_state", "requirement_graph")
        for entry in entries:
            if entry.source != SOURCE_LEGACY or not entry.node_name:
                continue
            node = self.structure_map.get(entry.node_name)
            if node is None or not node.parent_name:
                continue
            parent_id = f"legacy:{node.parent_name}"
            if parent_id in by_cause:
                add(parent_id, entry.cause_id, "control_parent", "bt_structure")
        return out

    def _apply_graph(self, entries: Sequence[CausalEvidenceEntry], relations: Sequence[CausalRelation]) -> None:
        by_id = {e.cause_id: e for e in entries}
        for rel in relations:
            src = by_id.get(rel.source_id)
            dst = by_id.get(rel.target_id)
            if src is None or dst is None:
                continue
            if rel.target_id not in src.descendants:
                src.descendants.append(rel.target_id)
            if rel.source_id not in dst.ancestry:
                dst.ancestry.append(rel.source_id)

    def _positions(self, entries: Sequence[CausalEvidenceEntry]) -> None:
        actual_ids = {e.cause_id for e in entries if e.actual_cause}
        for entry in entries:
            if entry.semantic_role == ROLE_OUTCOME:
                entry.causal_position = POS_OUTCOME
                continue
            if entry.semantic_role == ROLE_ENVIRONMENT:
                entry.causal_position = POS_ENV_ROOT
                continue
            anc = [a for a in entry.ancestry if a in actual_ids]
            desc = [d for d in entry.descendants if d in actual_ids]
            if anc and desc:
                entry.causal_position = POS_INTERMEDIATE
            elif anc and entry.semantic_role == ROLE_STATE:
                entry.causal_position = POS_INTERMEDIATE
            elif desc and not anc:
                entry.causal_position = POS_UPSTREAM
            elif entry.semantic_role in {ROLE_MECHANISM, ROLE_EFFECT} and not desc:
                entry.causal_position = POS_PROXIMATE
                if entry.semantic_role == ROLE_MECHANISM:
                    entry.metadata["terminal_mechanism"] = True
            elif not anc and entry.actual_cause:
                if entry.semantic_role == ROLE_STRUCTURE:
                    entry.causal_position = POS_UPSTREAM
                elif entry.semantic_role == ROLE_MECHANISM:
                    entry.causal_position = POS_PROXIMATE
                else:
                    entry.causal_position = POS_UPSTREAM
            else:
                entry.causal_position = POS_UNKNOWN

    def _reconciliation(
        self,
        entries: Sequence[CausalEvidenceEntry],
        causality_results: Sequence[CausalityResult],
    ) -> List[ReconciliationLink]:
        links: List[ReconciliationLink] = []
        grouped: Dict[str, List[CausalEvidenceEntry]] = defaultdict(list)
        for entry in entries:
            if entry.group_id:
                grouped[entry.group_id].append(entry)
        used = set()
        for gid, group in grouped.items():
            used.update(e.cause_id for e in group)
            legacy = [e for e in group if e.source == SOURCE_LEGACY]
            sem = [e for e in group if e.source == SOURCE_SEMANTIC]
            methods = [e.evidence_method for e in group]
            if not (legacy and sem):
                continue
            if all(e.actual_cause for e in group):
                status = REC_EQUIVALENT
                note = "Same underlying node event represented in both causal vocabularies."
            elif legacy[0].actual_cause != sem[0].actual_cause:
                status = REC_CONFLICT
                note = (
                    "Same node identity; legacy and semantic actual-cause truth differ. "
                    "Different causal models; not automatically resolved."
                )
            else:
                status = REC_AGREE
                note = "Linked node identity with matching actual-cause polarity."
            links.append(
                ReconciliationLink(
                    status=status,
                    cause_ids=[e.cause_id for e in group],
                    group_id=gid,
                    same_underlying_event=True,
                    legacy_model="structural_failure_node",
                    semantic_model="semantic_causal_variable",
                    evidence_methods=methods,
                    note=note,
                )
            )
        legacy_by_name = {r.node_name: r for r in causality_results}
        for entry in entries:
            if entry.cause_id in used:
                continue
            if entry.source == SOURCE_LEGACY and entry.actual_cause:
                links.append(
                    ReconciliationLink(
                        status=REC_LEGACY_ONLY,
                        cause_ids=[entry.cause_id],
                        legacy_model="structural_failure_node",
                        evidence_methods=[entry.evidence_method],
                        note="No semantic actual-cause counterpart.",
                    )
                )
            elif entry.source == SOURCE_SEMANTIC:
                ident = entry.stable_identity
                counterpart = None if ident is None else legacy_by_name.get(ident)
                if counterpart is not None and counterpart.is_actual_cause is False and entry.actual_cause:
                    links.append(
                        ReconciliationLink(
                            status=REC_CONFLICT,
                            cause_ids=[entry.cause_id, f"legacy:{ident}"],
                            same_underlying_event=True,
                            legacy_model="structural_failure_node",
                            semantic_model="semantic_causal_variable",
                            evidence_methods=[entry.evidence_method],
                            note="Legacy HP did not confirm; semantic HP did.",
                        )
                    )
                else:
                    links.append(
                        ReconciliationLink(
                            status=REC_SEMANTIC_ONLY,
                            cause_ids=[entry.cause_id],
                            semantic_model="semantic_causal_variable",
                            evidence_methods=[entry.evidence_method],
                            note="No legacy FailureNode counterpart (often absent/unexecuted structure).",
                        )
                    )
        return links

    def _minimal_sets(
        self,
        entries: Sequence[CausalEvidenceEntry],
        semantic: SemanticActualCauseAnalysis,
    ) -> List[Dict[str, Any]]:
        out: List[Dict[str, Any]] = []
        seen = set()
        for entry in entries:
            if not entry.minimal_set_id or entry.minimal_set_id in seen:
                continue
            seen.add(entry.minimal_set_id)
            out.append(
                {
                    "minimal_set_id": entry.minimal_set_id,
                    "cause_id": entry.cause_id,
                    "variables": [v.get("variable_id") for v in entry.causal_variables],
                    "grouped": True,
                }
            )
        for row in semantic.results:
            if not row.is_actual_cause:
                continue
            sid = f"minset:{row.hypothesis_id}"
            if sid in seen:
                continue
            if len(row.causal_variables) <= 1 and row.hypothesis_type != "CONJUNCTIVE":
                continue
            seen.add(sid)
            out.append(
                {
                    "minimal_set_id": sid,
                    "cause_id": f"semantic:{row.hypothesis_id}",
                    "sets": [list(s) for s in row.minimal_cause_sets],
                    "grouped": True,
                }
            )
        return out

    def _pools(self, ledger: CausalEvidenceLedger) -> None:
        for entry in ledger.entries:
            if not entry.actual_cause:
                continue
            if entry.admissibility == EXPLANANDUM_EXCLUDED:
                ledger.explanandum_excluded_actual_causes.append(entry.cause_id)
            elif entry.admissibility == ADMISSIBLE:
                ledger.admissible_actual_causes.append(entry.cause_id)
            if entry.causal_position == POS_UPSTREAM:
                ledger.upstream_actual_causes.append(entry.cause_id)
            elif entry.causal_position == POS_INTERMEDIATE:
                ledger.intermediate_actual_causes.append(entry.cause_id)
            elif entry.causal_position in {POS_PROXIMATE, POS_TERMINAL}:
                ledger.proximate_actual_causes.append(entry.cause_id)
            if entry.needs_stronger_validation:
                ledger.needs_stronger_validation.append(entry.cause_id)

    def _metrics(
        self,
        ledger: CausalEvidenceLedger,
        causality_results: Sequence[CausalityResult],
        semantic: SemanticActualCauseAnalysis,
    ) -> Dict[str, Any]:
        entries = ledger.entries
        rec_counts: Dict[str, int] = defaultdict(int)
        for row in ledger.reconciliation:
            rec_counts[row.status] += 1
        return {
            "legacy_actual_causes": sum(1 for r in causality_results if r.is_actual_cause),
            "semantic_actual_causes": sum(1 for r in semantic.results if r.is_actual_cause),
            "admissible_causes": len(ledger.admissible_actual_causes),
            "explanandum_excluded": len(ledger.explanandum_excluded_actual_causes),
            "unknown_admissibility": sum(1 for e in entries if e.admissibility == ADMISSIBILITY_UNKNOWN),
            "upstream_causes": len(ledger.upstream_actual_causes),
            "intermediate_causes": len(ledger.intermediate_actual_causes),
            "proximate_causes": len(ledger.proximate_actual_causes),
            "environmental_causes": sum(
                1 for e in entries if e.semantic_role == ROLE_ENVIRONMENT and e.actual_cause
            ),
            "representational_equivalences": rec_counts.get(REC_EQUIVALENT, 0),
            "agreements": rec_counts.get(REC_AGREE, 0),
            "conflicts": rec_counts.get(REC_CONFLICT, 0),
            "legacy_only": rec_counts.get(REC_LEGACY_ONLY, 0),
            "semantic_only": rec_counts.get(REC_SEMANTIC_ONLY, 0),
            "structural_evidence_causes": sum(
                1 for e in entries if e.actual_cause and e.evidence_method == EVIDENCE_STRUCTURAL
            ),
            "symbolic_evidence_causes": sum(
                1
                for e in entries
                if e.actual_cause and e.evidence_method in {EVIDENCE_DIRECT_STATE, EVIDENCE_DIRECT_EFFECT}
            ),
            "contract_simulation_causes": sum(
                1 for e in entries if e.actual_cause and e.evidence_method == EVIDENCE_CONTRACT
            ),
            "multi_step_simulation_causes": sum(
                1 for e in entries if e.actual_cause and e.evidence_method == EVIDENCE_MULTI_STEP_CONTRACT
            ),
            "needs_replay_validation": len(ledger.needs_stronger_validation),
        }
