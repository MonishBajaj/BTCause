"""Typed semantic fault hypotheses. Observational; never an HP actual cause."""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from btrace.shared.behavior_contract import BehaviorContract
from btrace.shared.causal_gap import (
    GAP_ESTABLISHED_STATE_LOST,
    GAP_EXPECTED_EFFECT_MISSING,
    GAP_MISSING_OBSERVATION,
    GAP_PRODUCER_EXECUTED_NO_EFFECT,
    GAP_PRODUCER_GROUNDING_MISMATCH,
    GAP_PRODUCER_NOT_EXECUTED,
    GAP_UNESTABLISHED_REQUIRED_STATE,
    GAP_UNSATISFIED_REQUIREMENT,
    STATUS_CONFIRMED_OBSERVATION,
    STATUS_INSUFFICIENT_EVIDENCE,
    CausalGap,
    CausalGapAnalysis,
)
from btrace.shared.data_types import FailureNode, TickRecord
from btrace.shared.domain_catalogue import apply_binding_to_text, ground_behavior, parse_term, unify_terms
from btrace.shared.status_lookup import COMPOSITE_NODE_TYPES
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.requirement_graph import (
    BINDING_AMBIGUOUS,
    BINDING_UNSATISFIABLE,
    MEMBERSHIP_DOMAIN_ONLY,
    MEMBERSHIP_TREE_EXECUTED,
    MEMBERSHIP_TREE_NOT_EXECUTED,
    NODE_BEHAVIOR,
    NODE_CYCLE,
    NODE_DEAD_END,
    NODE_REQUIREMENT,
    NODE_TRUNCATED,
    SATISFIED_OBSERVED,
    RequirementGraphForest,
)
from btrace.shared.semantic_producer import GROUNDING_FULLY_GROUNDED, HARD_REJECT, SemanticProducerQualifier
from btrace.shared.semantic_index import effect_satisfies_predicate, predicate_holds
from btrace.shared.producer_role_disambiguation import (
    DisambiguationResult,
    ProducerCandidateEvidence,
    ProducerRoleContext,
    action_args,
    disambiguate_producers,
    predicate_arg_constants,
)
from btrace.shared.semantic_frontier import build_causal_semantic_frontier
from btrace.shared.behavior_role import (
    build_producer_role_signature,
    descriptor_from_catalogue_entry,
    descriptor_from_contract,
)
from btrace.shared.state_model import (
    ROLE_OUTCOME,
    VARIABLE_ENVIRONMENTAL,
    StateEffect,
    StatePredicate,
    EFFECT_ADD,
    EFFECT_DELETE,
    eq_true,
)
from btrace.shared.behavior_ordering import (
    find_structural_deleter_before_consumer_candidates,
    find_structural_sequence_ordering_candidates,
)

ACTUAL_CAUSE_UNTESTED = "UNTESTED"

HYP_EXECUTION = "BEHAVIOR_EXECUTION_FAILURE"
HYP_EFFECT = "BEHAVIOR_EFFECT_FAILURE"
HYP_STATE = "STATE_REQUIREMENT_FAILURE"
HYP_MID_RUN_STATE_LOSS = "MID_RUN_STATE_LOSS"
HYP_MISSING = "MISSING_BEHAVIOR_CANDIDATE"
HYP_SUBSTITUTION = "BEHAVIOR_SUBSTITUTION_CANDIDATE"
HYP_PARAM = "PARAMETER_GROUNDING_MISMATCH"
HYP_REACH = "REACHABILITY_CANDIDATE"
HYP_ORDER = "ORDERING_CANDIDATE"
HYP_ENV = "ENVIRONMENTAL_STATE_FAILURE"
HYP_UNMODELED = "UNMODELED_CAUSE"
HYP_UNEXPECTED_STRUCTURE = "UNEXPECTED_STRUCTURE_CANDIDATE"

CONF_STRONG = "STRONG_MODEL_SUPPORTED"
CONF_MODEL = "MODEL_SUPPORTED"
CONF_AMBIGUOUS = "AMBIGUOUS"
CONF_INSUFFICIENT = "INSUFFICIENT_EVIDENCE"

EVIDENCE_DIRECT = "DIRECT_FEASIBLE"
EVIDENCE_MULTI = "REQUIRES_ADDITIONAL_BEHAVIOR"
EVIDENCE_PARTIAL = "PARTIALLY_GROUNDED"
EVIDENCE_AMBIGUOUS = "AMBIGUOUS"
EVIDENCE_DEAD = "DEAD_END"
EVIDENCE_TRUNCATED = "TRUNCATED"

PROVENANCE_TRACE = "TRACE"
PROVENANCE_DECLARED = "DECLARED_DOMAIN_MODEL"
PROVENANCE_COMMIT = "RUNTIME_COMMIT"
PROVENANCE_GRAPH = "REQUIREMENT_GRAPH"
PROVENANCE_UNIFY = "SEMANTIC_UNIFICATION"
PROVENANCE_STATE = "OBSERVED_STATE"


@dataclass
class SemanticFaultHypothesis:
    hypothesis_id: str
    hypothesis_type: str
    subject: Optional[str] = None
    related_requirement: Optional[str] = None
    related_behavior: Optional[str] = None
    proposed_binding: Dict[str, str] = field(default_factory=dict)
    evidence: Dict[str, Any] = field(default_factory=dict)
    confidence_class: str = CONF_MODEL
    causal_status: str = ACTUAL_CAUSE_UNTESTED
    source_gap_ids: List[str] = field(default_factory=list)
    source_requirement_graph_nodes: List[str] = field(default_factory=list)
    alternatives: List[str] = field(default_factory=list)
    evidence_class: Optional[str] = None
    provenance: List[str] = field(default_factory=list)
    objective: Optional[str] = None

    def __post_init__(self) -> None:
        self.causal_status = ACTUAL_CAUSE_UNTESTED

    def to_dict(self) -> Dict[str, Any]:
        return {
            "hypothesis_id": self.hypothesis_id,
            "hypothesis_type": self.hypothesis_type,
            "subject": self.subject,
            "related_requirement": self.related_requirement,
            "related_behavior": self.related_behavior,
            "proposed_binding": dict(self.proposed_binding),
            "evidence": dict(self.evidence),
            "confidence_class": self.confidence_class,
            "causal_status": ACTUAL_CAUSE_UNTESTED,
            "is_actual_cause": False,
            "source_gap_ids": list(self.source_gap_ids),
            "source_requirement_graph_nodes": list(self.source_requirement_graph_nodes),
            "alternatives": list(self.alternatives),
            "evidence_class": self.evidence_class,
            "provenance": list(self.provenance),
            "objective": self.objective,
        }


@dataclass
class HypothesisSet:
    objective: str
    alternatives: List[str] = field(default_factory=list)
    diagnostic_only: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "objective": self.objective,
            "alternatives": list(self.alternatives),
            "diagnostic_only": self.diagnostic_only,
            "winner": None,
        }


@dataclass
class SemanticHypothesisAnalysis:
    analysis_available: bool = True
    hypotheses: List[SemanticFaultHypothesis] = field(default_factory=list)
    sets: List[HypothesisSet] = field(default_factory=list)
    diagnostic_objectives: List[Dict[str, Any]] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)
    consumed_by_hp: bool = False
    note: str = "Semantic hypotheses are not actual causes. Not consumed by HP."

    def to_dict(self) -> Dict[str, Any]:
        return {
            "analysis_available": self.analysis_available,
            "hypotheses": [h.to_dict() for h in self.hypotheses],
            "alternatives": [s.to_dict() for s in self.sets],
            "diagnostic_objectives": list(self.diagnostic_objectives),
            "metrics": dict(self.metrics),
            "consumed_by_hp": False,
            "causal_status": ACTUAL_CAUSE_UNTESTED,
            "note": self.note,
        }


def _identity(hyp: SemanticFaultHypothesis) -> Tuple[Any, ...]:
    # Include subject so substitution (A,B,q) is distinct from missing(B,q).
    base = (
        hyp.hypothesis_type,
        hyp.subject or "",
        hyp.related_behavior or "",
        hyp.related_requirement or "",
        tuple(sorted((hyp.proposed_binding or {}).items())),
        hyp.evidence_class or "",
    )
    if hyp.hypothesis_type == HYP_MID_RUN_STATE_LOSS:
        ev = hyp.evidence or {}
        return base + (
            ev.get("last_true_tick"),
            ev.get("first_false_tick"),
            ev.get("consumer") or hyp.related_behavior or "",
        )
    if hyp.hypothesis_type == HYP_UNEXPECTED_STRUCTURE:
        ev = hyp.evidence or {}
        return base + (
            ev.get("blocker_node") or hyp.subject or "",
            ev.get("checked_predicate") or hyp.related_requirement or "",
            ev.get("blocked_path") or hyp.related_behavior or "",
            ev.get("child_index"),
        )
    if hyp.hypothesis_type == HYP_PARAM:
        ev = hyp.evidence or {}
        return base + (
            ev.get("parameter_name") or "",
            ev.get("localization") or "",
            ev.get("ambiguity_group_id") or "",
        )
    return base


# Path-qualified structure_map identities: display@0/1/2 (strip before parse).
_PATH_IDENTITY_SUFFIX = re.compile(r"@(\d+(?:/\d+)*)$")


def _display_action_name(name: Optional[str]) -> str:
    """Strip trailing ``@child/index/path`` identity suffix from a node name."""
    return _PATH_IDENTITY_SUFFIX.sub("", str(name or ""))


def _action_schema(name: Optional[str]) -> Optional[str]:
    if not name:
        return None
    text = _display_action_name(name)
    m = re.match(r"action:\s*([A-Za-z0-9_]+)\(", text)
    if m is not None:
        return m.group(1)
    return text


def _action_args(name: Optional[str]) -> List[str]:
    if not name:
        return []
    text = _display_action_name(name)
    m = re.search(r"\((.*)\)\s*$", text)
    if m is None:
        return []
    return [a.strip() for a in m.group(1).split(",") if a.strip()]


class SemanticHypothesisAnalyzer:
    """Classify observed semantic discrepancies. Does not test actual cause."""

    def __init__(
        self,
        *,
        tick_records: Sequence[TickRecord],
        structure_map: Mapping[str, FailureNode],
        contracts: Sequence[BehaviorContract],
        state_view: Optional[ExecutionStateView] = None,
        absent_state_means: str = "UNAVAILABLE",
        domain_catalogue: Optional[Any] = None,
        behavior_tree: Optional[Mapping[str, Any]] = None,
    ) -> None:
        self.tick_records = list(tick_records)
        self.structure_map = dict(structure_map)
        self.contracts = list(contracts)
        self.view = state_view or ExecutionStateView.from_tick_records(self.tick_records)
        self.absent_state_means = absent_state_means
        self.domain_catalogue = domain_catalogue
        # Optional runtime BT skeleton (targets may be excluded from structure_map).
        self.behavior_tree = dict(behavior_tree) if behavior_tree is not None else None
        self._last_disambiguation: Optional[DisambiguationResult] = None
        self._last_frontier = None
        self._last_role_signature = None
        self._slot_outcome_ambiguities: List[Dict[str, Any]] = []

    def generate(
        self,
        analysis: CausalGapAnalysis,
        forest: RequirementGraphForest,
        dependency_trace: Optional[Mapping[str, Any]] = None,
    ) -> SemanticHypothesisAnalysis:
        out = SemanticHypothesisAnalysis()
        seq = 0
        v2_active = dependency_trace is not None
        identity_key = _identity
        if v2_active:
            from btrace.shared.causal_hypothesis_identity import causal_identity as _causal_identity_key

            identity_key = _causal_identity_key

        def add(hyp: SemanticFaultHypothesis) -> SemanticFaultHypothesis:
            nonlocal seq
            seq += 1
            hyp.hypothesis_id = f"H{seq}:{hyp.hypothesis_type}"
            hyp.causal_status = ACTUAL_CAUSE_UNTESTED
            existing = {identity_key(h): h for h in out.hypotheses}
            key = identity_key(hyp)
            if key in existing:
                prev = existing[key]
                for gid in hyp.source_gap_ids:
                    if gid not in prev.source_gap_ids:
                        prev.source_gap_ids.append(gid)
                for nid in hyp.source_requirement_graph_nodes:
                    if nid not in prev.source_requirement_graph_nodes:
                        prev.source_requirement_graph_nodes.append(nid)
                if v2_active:
                    new_support = (hyp.evidence or {}).get("v2_dependency_support") or []
                    for record in new_support:
                        from btrace.shared.dependency_violation_hypothesis import _append_v2_support

                        _append_v2_support(prev, record)
                return prev
            out.hypotheses.append(hyp)
            return hyp

        self._execution_failures(add)
        self._effect_failures(analysis, add)
        self._state_and_environment(analysis, out, add)
        self._mid_run_state_loss(analysis, add)
        self._unexpected_structure(analysis, forest, add)
        self._graph_producers(analysis, forest, add)
        self._selector_slot_substitutions(analysis, add, out.hypotheses)
        self._parameter_mismatch(analysis, forest, add)
        self._structural_sequence_ordering(analysis, add)
        self._mark_derivative_state_from_ordering(out.hypotheses)
        self._unmodeled(analysis, add)
        v2_metrics: Dict[str, Any] = {}
        legacy_snapshots: List[SemanticFaultHypothesis] = []
        if v2_active:
            from btrace.shared.causal_hypothesis_identity import (
                annotate_causal_variable_fidelity,
                ensure_monotonic_legacy_preservation,
                snapshot_legacy_hypotheses,
                supplement_coexistent_effect_propositions,
            )

            legacy_snapshots = snapshot_legacy_hypotheses(out.hypotheses)
            supplement_coexistent_effect_propositions(out, add)
        if dependency_trace:
            from btrace.shared.dependency_violation_hypothesis import (
                integrate_dependency_violations,
            )

            v2_metrics = integrate_dependency_violations(
                out,
                dependency_trace,
                add,
            )
            if v2_active:
                mono = ensure_monotonic_legacy_preservation(out, legacy_snapshots, add)
                v2_metrics.update(mono)
                annotate_causal_variable_fidelity(out.hypotheses)
        self._group(out)
        out.metrics = self._metrics(out)
        if v2_metrics:
            out.metrics.update(v2_metrics)
        return out

    def _events(self) -> Dict[str, List[Tuple[int, str]]]:
        events: Dict[str, List[Tuple[int, str]]] = defaultdict(list)
        for rec in self.tick_records:
            for ev in rec.node_events:
                events[ev.node_name].append((int(rec.tick), ev.status))
        return dict(events)

    def _observe(self, key: str, tick: int) -> Tuple[bool, Any]:
        if self.view.exists(key, tick):
            return True, self.view.value(key, tick)
        if self.absent_state_means == "FALSE":
            return True, False
        return False, None

    def _before(self, tick: int) -> int:
        prior = [t for t in self.view.ticks() if t < tick]
        return prior[-1] if prior else tick

    def _req_status(self, contract: BehaviorContract, tick: int) -> Tuple[int, int, int]:
        ok = bad = unk = 0
        before = self._before(tick)
        for pred in contract.requires:
            available, value = self._observe(pred.key, before)
            holds = predicate_holds(pred, available, value)
            if holds is True:
                ok += 1
            elif holds is None:
                unk += 1
            else:
                bad += 1
        return ok, bad, unk

    def _execution_failures(self, add) -> None:
        events = self._events()
        for contract in self.contracts:
            node = self.structure_map.get(contract.behavior_id)
            if (
                node is not None
                and node.node_type in COMPOSITE_NODE_TYPES
                and not contract.requires
                and not contract.provides
            ):
                continue
            fails = [(t, st) for t, st in events.get(contract.behavior_id, []) if st == "FAILURE"]
            if not fails:
                continue
            tick, _st = fails[0]
            ok, bad, unk = self._req_status(contract, tick)
            total = ok + bad + unk
            if unk > 0 and bad == 0:
                add(
                    SemanticFaultHypothesis(
                        hypothesis_id="",
                        hypothesis_type=HYP_UNMODELED,
                        subject=contract.behavior_id,
                        related_behavior=contract.behavior_id,
                        evidence={
                            "reason": "requirement_observation_unknown",
                            "requirements_satisfied": f"{ok}/{total}",
                            "executed": True,
                            "status": "FAILURE",
                            "node_event": {
                                "behavior": contract.behavior_id,
                                "tick": tick,
                                "status": "FAILURE",
                            },
                        },
                        confidence_class=CONF_INSUFFICIENT,
                        provenance=[PROVENANCE_TRACE, PROVENANCE_STATE],
                    )
                )
                continue
            if bad > 0:
                continue
            add(
                SemanticFaultHypothesis(
                    hypothesis_id="",
                    hypothesis_type=HYP_EXECUTION,
                    subject=contract.behavior_id,
                    related_behavior=contract.behavior_id,
                    evidence={
                        "executed": True,
                        "status": "FAILURE",
                        "requirements_satisfied": f"{ok}/{total}",
                        "node_event": {
                            "behavior": contract.behavior_id,
                            "tick": tick,
                            "status": "FAILURE",
                        },
                        "behavior_contract": contract.behavior_id,
                    },
                    confidence_class=CONF_STRONG if unk == 0 else CONF_INSUFFICIENT,
                    provenance=[PROVENANCE_TRACE, PROVENANCE_DECLARED, PROVENANCE_STATE],
                )
            )

    def _effect_failures(self, analysis: CausalGapAnalysis, add) -> None:
        grouped: Dict[str, List[CausalGap]] = defaultdict(list)
        for gap in analysis.gaps:
            if gap.gap_type != GAP_EXPECTED_EFFECT_MISSING:
                continue
            grouped[str(gap.producer_behavior or "")].append(gap)
        for producer, gaps in grouped.items():
            if not producer:
                continue
            confirmed = [
                g
                for g in gaps
                if g.status == STATUS_CONFIRMED_OBSERVATION
                and ((g.evidence or {}).get("effect_commit_evidence") or {}).get("checkable")
                and ((g.evidence or {}).get("effect_commit_evidence") or {}).get("commit_observed")
            ]
            if not confirmed:
                if any(g.status == STATUS_INSUFFICIENT_EVIDENCE for g in gaps):
                    add(
                        SemanticFaultHypothesis(
                            hypothesis_id="",
                            hypothesis_type=HYP_UNMODELED,
                            subject=producer,
                            related_behavior=producer,
                            evidence={
                                "reason": "effect_commit_unknown_or_unchecked",
                                "gaps": [g.gap_id for g in gaps],
                                "grounded_effect_candidates": [
                                    g.state_predicate.key
                                    for g in gaps
                                    if g.state_predicate is not None
                                ],
                            },
                            confidence_class=CONF_INSUFFICIENT,
                            source_gap_ids=[g.gap_id for g in gaps],
                            provenance=[PROVENANCE_TRACE],
                        )
                    )
                continue
            missing = [
                g.state_predicate.key for g in confirmed if g.state_predicate is not None
            ]
            add(
                SemanticFaultHypothesis(
                    hypothesis_id="",
                    hypothesis_type=HYP_EFFECT,
                    subject=producer,
                    related_behavior=producer,
                    evidence={
                        "missing_effects": missing,
                        "commit_observed": True,
                        "effect_commit": (confirmed[0].evidence or {}).get("effect_commit_evidence"),
                        "behavior_effect_commit": True,
                    },
                    confidence_class=CONF_STRONG,
                    source_gap_ids=[g.gap_id for g in confirmed],
                    provenance=[PROVENANCE_TRACE, PROVENANCE_COMMIT, PROVENANCE_DECLARED],
                )
            )

    def _state_and_environment(
        self,
        analysis: CausalGapAnalysis,
        out: SemanticHypothesisAnalysis,
        add,
    ) -> None:
        # Group by predicate so producer_candidates are aggregated across
        # UNSATISFIED + UNESTABLISHED gaps (Fault #5: producers on UNESTABLISHED
        # only; Fault #1: empty on both → orphan / REMOVE_NODE).
        by_key: Dict[str, List[Any]] = {}
        for gap in analysis.gaps:
            if gap.gap_type not in {GAP_UNSATISFIED_REQUIREMENT, GAP_UNESTABLISHED_REQUIRED_STATE}:
                continue
            pred = gap.state_predicate
            if pred is None:
                continue
            by_key.setdefault(pred.key, []).append(gap)

        for key, gaps in by_key.items():
            # Prefer first non-outcome / non-env gap for role decisions.
            primary = gaps[0]
            pred = primary.state_predicate
            assert pred is not None
            if primary.semantic_role == ROLE_OUTCOME or (pred.metadata or {}).get(
                "semantic_role"
            ) == ROLE_OUTCOME:
                if not any(d.get("predicate") == pred.key for d in out.diagnostic_objectives):
                    out.diagnostic_objectives.append(
                        {
                            "predicate": pred.key,
                            "gap_id": primary.gap_id,
                            "semantic_role": ROLE_OUTCOME,
                            "note": "diagnostic_objective_not_STATE_REQUIREMENT_FAILURE",
                        }
                    )
                continue

            producers: List[str] = []
            seen_prod: set = set()
            structural_unknown = None
            producer_notes: List[str] = []
            for gap in gaps:
                for name in gap.producer_candidates or []:
                    token = str(name)
                    if token not in seen_prod:
                        seen_prod.add(token)
                        producers.append(token)
                gev = gap.evidence or {}
                if structural_unknown is None and gev.get("structural_unknown_candidate"):
                    structural_unknown = gev.get("structural_unknown_candidate")
                note = gev.get("note")
                if note:
                    producer_notes.append(str(note))

            no_known = len(producers) == 0
            consumer = primary.consumer_behavior
            observed = primary.observed
            state_role = primary.state_role
            source_ids = [g.gap_id for g in gaps]

            if any(g.state_role == VARIABLE_ENVIRONMENTAL for g in gaps):
                add(
                    SemanticFaultHypothesis(
                        hypothesis_id="",
                        hypothesis_type=HYP_ENV,
                        subject=pred.key,
                        related_requirement=pred.key,
                        related_behavior=consumer,
                        evidence={
                            "predicate": pred.to_dict(),
                            "observed": observed,
                            "consumer": consumer,
                            "state_role": state_role,
                            "note": "bt_not_assumed_to_control_environment",
                            "producer_candidates": producers,
                            "no_known_producer": no_known,
                            "structural_unknown_candidate": structural_unknown,
                        },
                        confidence_class=CONF_MODEL,
                        source_gap_ids=source_ids,
                        provenance=[PROVENANCE_STATE, PROVENANCE_DECLARED],
                        objective=pred.key,
                    )
                )
                continue

            evidence = {
                "predicate": pred.to_dict(),
                "observed": observed,
                "consumer": consumer,
                "state_role": state_role,
                "note": "does_not_blame_consumer",
                "producer_candidates": producers,
                "no_known_producer": no_known,
                "structural_unknown_candidate": structural_unknown,
            }
            if no_known:
                evidence["orphan_requirement"] = True
                evidence["producer_evidence_notes"] = producer_notes
            add(
                SemanticFaultHypothesis(
                    hypothesis_id="",
                    hypothesis_type=HYP_STATE,
                    subject=pred.key,
                    related_requirement=pred.key,
                    related_behavior=consumer,
                    evidence=evidence,
                    confidence_class=CONF_MODEL,
                    source_gap_ids=source_ids,
                    provenance=[PROVENANCE_STATE],
                    objective=pred.key,
                )
            )

    def _mid_run_state_loss(
        self,
        analysis: CausalGapAnalysis,
        add,
    ) -> None:
        """Hypothesis for established/observed-true q later unexplained false.

        Distinct from STATE_REQUIREMENT_FAILURE (never-established / initial).
        Remains UNTESTED; no repair is proposed here.
        """
        for gap in analysis.gaps:
            if gap.gap_type != GAP_ESTABLISHED_STATE_LOST:
                continue
            if not (gap.evidence or {}).get("treat_as_fault", False):
                continue
            pred = gap.state_predicate
            if pred is None:
                continue
            ev = dict(gap.evidence or {})
            add(
                SemanticFaultHypothesis(
                    hypothesis_id="",
                    hypothesis_type=HYP_MID_RUN_STATE_LOSS,
                    subject=pred.key,
                    related_requirement=pred.key,
                    related_behavior=gap.consumer_behavior,
                    evidence={
                        "predicate": pred.to_dict(),
                        "last_true_tick": ev.get("last_true_tick"),
                        "first_false_tick": ev.get("first_false_tick"),
                        "loss_interval": ev.get("loss_interval"),
                        "prior_source": ev.get("prior_source"),
                        "establishment_behavior": ev.get("establishment_behavior"),
                        "consumer": gap.consumer_behavior,
                        "transition_explained": False,
                        "explaining_behavior": None,
                        "candidate_delete_sources": list(
                            ev.get("candidate_delete_sources") or []
                        ),
                        "transition_source": ev.get("transition_source") or "UNKNOWN",
                        "state_role": gap.state_role,
                        "note": "mid_run_loss_not_initial_state_no_temporal_repair",
                    },
                    confidence_class=CONF_MODEL,
                    source_gap_ids=[gap.gap_id],
                    provenance=[
                        PROVENANCE_STATE,
                        PROVENANCE_TRACE,
                        str(ev.get("prior_source") or PROVENANCE_STATE),
                    ],
                    objective=pred.key,
                )
            )

    def _graph_index(self, forest: RequirementGraphForest) -> Dict[str, List[str]]:
        children: Dict[str, List[str]] = defaultdict(list)
        for edge in forest.edges:
            children[edge.source].append(edge.target)
        return children

    def _subtree(self, nid: str, children: Mapping[str, Sequence[str]], nodes: Mapping[str, Any]) -> List[Any]:
        out = []
        seen = set()
        stack = [nid]
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            node = nodes.get(cur)
            if node is None:
                continue
            out.append(node)
            stack.extend(children.get(cur, []))
        return out

    def _evidence_class(self, node, subtree) -> Tuple[str, int]:
        types = {n.node_type for n in subtree}
        extra_beh = [n for n in subtree if n.node_type == NODE_BEHAVIOR and n.node_id != node.node_id]
        extra_n = len(extra_beh)
        if NODE_TRUNCATED in types or any(getattr(n, "truncated", False) for n in subtree):
            return EVIDENCE_TRUNCATED, extra_n
        if node.binding_status == BINDING_AMBIGUOUS:
            return EVIDENCE_AMBIGUOUS, extra_n
        if NODE_CYCLE in types:
            return EVIDENCE_DEAD, extra_n
        if node.binding_status == BINDING_UNSATISFIABLE:
            return EVIDENCE_DEAD, extra_n
        reqs = [n for n in subtree if n.node_type == NODE_REQUIREMENT]
        grounded = (
            node.grounding_status in {GROUNDING_FULLY_GROUNDED, "GROUNDED"}
            and not node.unbound_parameters
        )
        if not grounded:
            return EVIDENCE_PARTIAL, extra_n
        unsat = [n for n in reqs if n.satisfaction_status and n.satisfaction_status != SATISFIED_OBSERVED]
        if extra_beh or unsat:
            return EVIDENCE_MULTI, extra_n
        if NODE_DEAD_END in types:
            return EVIDENCE_DEAD, extra_n
        return EVIDENCE_DIRECT, extra_n

    def _unexpected_structure(
        self,
        analysis: CausalGapAnalysis,
        forest: RequirementGraphForest,
        add,
    ) -> None:
        """Condition blockers that lack complete semantic justification (Prompt-7).

        Prompt-8: planner maps to REMOVE_NODE (exact frozen target).
        """
        from btrace.shared.structural_constraint import (
            NOT_JUSTIFIED_BY_AVAILABLE_COMPLETE_SEMANTICS,
            find_unexpected_structure_candidates,
        )

        for cand in find_unexpected_structure_candidates(
            tick_records=self.tick_records,
            structure_map=self.structure_map,
            contracts=self.contracts,
            analysis=analysis,
            forest=forest,
        ):
            if cand.justification.status != NOT_JUSTIFIED_BY_AVAILABLE_COMPLETE_SEMANTICS:
                continue
            blocker = cand.blocker
            primary = cand.blocked_actions[0] if cand.blocked_actions else None
            gap_ids = list(cand.relevance.get("gap_ids") or [])
            add(
                SemanticFaultHypothesis(
                    hypothesis_id="",
                    hypothesis_type=HYP_UNEXPECTED_STRUCTURE,
                    subject=blocker.node_name,
                    related_requirement=cand.predicate,
                    related_behavior=None if primary is None else primary.node_name,
                    evidence={
                        "blocker_node": blocker.node_name,
                        "blocker_node_type": blocker.node_type,
                        "parent_name": blocker.parent_name,
                        "parent_type": blocker.parent_type,
                        "child_index": blocker.child_index,
                        "sibling_count": blocker.sibling_count,
                        "checked_predicate": cand.predicate,
                        "blocker_status": "FAILURE",
                        "blocked_siblings": [s.node_name for s in cand.blocked_siblings],
                        "blocked_actions": [a.node_name for a in cand.blocked_actions],
                        "blocked_path": None if primary is None else primary.node_name,
                        "causal_relevance": dict(cand.relevance),
                        "justification_status": cand.justification.status,
                        "contract_completeness": cand.justification.completeness,
                        "contract_evidence": list(cand.justification.contract_evidence),
                        "requirement_graph_hit": cand.justification.requirement_graph_hit,
                        "limitations": list(cand.justification.limitations),
                        "structural_role": "SEQUENCE_GUARD",
                        "no_reference_tree": True,
                        "intervention_supported": False,
                    },
                    confidence_class=CONF_MODEL,
                    source_gap_ids=gap_ids,
                    provenance=[
                        PROVENANCE_TRACE,
                        PROVENANCE_DECLARED,
                        PROVENANCE_GRAPH,
                    ],
                    objective=cand.predicate,
                    evidence_class=EVIDENCE_DIRECT,
                )
            )

    def _graph_producers(self, analysis: CausalGapAnalysis, forest: RequirementGraphForest, add) -> None:
        children = self._graph_index(forest)
        nodes = forest.nodes
        events = self._events()
        for desc in forest.branch_descriptors:
            nid = desc.get("behavior_node")
            node = nodes.get(nid) if nid else None
            if node is None or node.node_type != NODE_BEHAVIOR:
                continue
            schema = node.behavior_schema
            if not schema:
                continue
            root_id = desc.get("root_requirement")
            root = nodes.get(root_id) if root_id else None
            if root is not None and (root.evidence or {}).get("expansion") == "local_effect":
                continue
            req_key = None if root is None or root.predicate is None else root.predicate.key
            klass, extra_n = self._evidence_class(node, self._subtree(nid, children, nodes))
            truncated = klass == EVIDENCE_TRUNCATED
            conf = CONF_AMBIGUOUS if truncated or klass in {EVIDENCE_AMBIGUOUS, EVIDENCE_PARTIAL} else CONF_MODEL
            if klass == EVIDENCE_DIRECT:
                conf = CONF_STRONG
            membership = node.membership
            gaps = [
                g.gap_id
                for g in analysis.gaps
                if g.state_predicate is not None
                and req_key
                and g.state_predicate.key == req_key
                and g.gap_type
                in {
                    GAP_UNSATISFIED_REQUIREMENT,
                    GAP_UNESTABLISHED_REQUIRED_STATE,
                    GAP_PRODUCER_NOT_EXECUTED,
                }
            ]
            if membership == MEMBERSHIP_DOMAIN_ONLY:
                substitution = self._substitution_candidate(
                    analysis=analysis,
                    forest=forest,
                    schema=schema,
                    req_key=req_key,
                    node=node,
                    desc=desc,
                    klass=klass,
                    gaps=gaps,
                    conf=conf,
                    nid=nid,
                    extra_n=extra_n,
                )
                if substitution is not None:
                    add(substitution)
                    continue
                add(
                    SemanticFaultHypothesis(
                        hypothesis_id="",
                        hypothesis_type=HYP_MISSING,
                        subject=schema,
                        related_requirement=req_key,
                        related_behavior=schema,
                        proposed_binding=dict(node.binding),
                        evidence={
                            "evidence_class": klass,
                            "branch": desc,
                            "in_domain_catalogue": node.in_domain_catalogue,
                            "in_current_tree": False,
                            "executed_in_trace": False,
                            "requirements_observed_satisfied": desc.get("requirements_observed_satisfied"),
                            "requirements_total": desc.get("requirements_total"),
                            "additional_behavior_depth": desc.get("additional_behavior_depth"),
                            "additional_behavior_count": extra_n,
                            "in_current_tree": False,
                            "tree_membership": membership,
                            "note": "candidate_not_actual_cause",
                        },
                        confidence_class=conf,
                        source_gap_ids=gaps,
                        source_requirement_graph_nodes=[nid],
                        evidence_class=klass,
                        provenance=[PROVENANCE_GRAPH, PROVENANCE_DECLARED, PROVENANCE_UNIFY],
                        objective=req_key,
                    )
                )
                continue
            if membership == MEMBERSHIP_TREE_NOT_EXECUTED:
                add(
                    SemanticFaultHypothesis(
                        hypothesis_id="",
                        hypothesis_type=HYP_REACH,
                        subject=schema,
                        related_requirement=req_key,
                        related_behavior=schema,
                        proposed_binding=dict(node.binding),
                        evidence={
                            "in_current_tree": True,
                            "executed": False,
                            "evidence_class": klass,
                            "note": "not_deciding_unreachability_mechanism",
                        },
                        confidence_class=conf,
                        source_gap_ids=gaps,
                        source_requirement_graph_nodes=[nid],
                        evidence_class=klass,
                        provenance=[PROVENANCE_GRAPH, PROVENANCE_TRACE],
                        objective=req_key,
                    )
                )
                continue
            if membership == MEMBERSHIP_TREE_EXECUTED and req_key:
                consumer_tick = None if root is None else root.tick
                prod_times: List[int] = []
                for name, times in events.items():
                    if name == schema or schema in name:
                        prod_times.extend(t for t, _st in times)
                if consumer_tick is not None and prod_times and min(prod_times) > consumer_tick:
                    consumer = None
                    for g in analysis.gaps:
                        if g.state_predicate and g.state_predicate.key == req_key:
                            consumer = g.consumer_behavior
                            break
                    add(
                        SemanticFaultHypothesis(
                            hypothesis_id="",
                            hypothesis_type=HYP_ORDER,
                            subject=schema,
                            related_requirement=req_key,
                            related_behavior=schema,
                            proposed_binding=dict(node.binding),
                            evidence={
                                "producer": schema,
                                "consumer": consumer,
                                "producer_first_tick": min(prod_times),
                                "consumer_tick": consumer_tick,
                                "structural_child_index": self._child_index(schema, consumer),
                                "localization": "trace_producer_after_consumer",
                            },
                            confidence_class=CONF_MODEL,
                            source_gap_ids=gaps,
                            source_requirement_graph_nodes=[nid],
                            provenance=[PROVENANCE_TRACE, PROVENANCE_GRAPH],
                            objective=req_key,
                        )
                    )

    def _structural_sequence_ordering(self, analysis: CausalGapAnalysis, add) -> None:
        """ORDERING when a Sequence places a producer of q after a consumer of q."""
        if self.domain_catalogue is None:
            return
        seen: Set[Tuple[str, str, str]] = set()
        for gap in analysis.gaps:
            if gap.gap_type not in {
                GAP_UNSATISFIED_REQUIREMENT,
                GAP_UNESTABLISHED_REQUIRED_STATE,
                GAP_PRODUCER_NOT_EXECUTED,
            }:
                continue
            pred = gap.state_predicate
            if pred is None or not gap.consumer_behavior:
                continue
            req_key = pred.key
            rows = find_structural_sequence_ordering_candidates(
                structure_map=self.structure_map,
                domain_catalogue=self.domain_catalogue,
                req_key=req_key,
                consumer_name=gap.consumer_behavior,
                consumer_tick=gap.tick,
                state_view=self.view,
                absent_state_means=self.absent_state_means,
            )
            rows.extend(
                find_structural_deleter_before_consumer_candidates(
                    structure_map=self.structure_map,
                    domain_catalogue=self.domain_catalogue,
                    req_key=req_key,
                    consumer_name=gap.consumer_behavior,
                    consumer_tick=gap.tick,
                    state_view=self.view,
                )
            )
            # Ambiguity: multiple distinct pairs for same q → emit none confidently.
            uniq = []
            for row in rows:
                key = (
                    str(row.get("behavior_a")),
                    str(row.get("behavior_b")),
                    str(row.get("dependency_predicate")),
                )
                if key in seen:
                    continue
                seen.add(key)
                uniq.append(row)
            if len(uniq) > 1:
                # Multiple equally plausible pairs — preserve ambiguity, no confident order.
                add(
                    SemanticFaultHypothesis(
                        hypothesis_id="",
                        hypothesis_type=HYP_ORDER,
                        subject=req_key,
                        related_requirement=req_key,
                        related_behavior=None,
                        evidence={
                            "localization": "structural_sequence_ambiguous",
                            "candidates": [
                                {
                                    "behavior_a": r.get("behavior_a"),
                                    "behavior_b": r.get("behavior_b"),
                                    "dependency_type": r.get("dependency_type"),
                                }
                                for r in uniq
                            ],
                            "dependency_predicate": req_key,
                            "no_reference_tree": True,
                            "intervention_supported": False,
                            "note": "ambiguous_ordering_pairs_not_selected",
                        },
                        confidence_class=CONF_AMBIGUOUS,
                        source_gap_ids=[gap.gap_id],
                        provenance=[PROVENANCE_DECLARED, PROVENANCE_TRACE, PROVENANCE_GRAPH],
                        objective=req_key,
                    )
                )
                continue
            if len(uniq) != 1:
                continue
            row = uniq[0]
            add(
                SemanticFaultHypothesis(
                    hypothesis_id="",
                    hypothesis_type=HYP_ORDER,
                    subject=str(row.get("behavior_a")),
                    related_requirement=req_key,
                    related_behavior=str(row.get("behavior_a_schema")),
                    proposed_binding=dict(row.get("producer_binding") or {}),
                    evidence={
                        "localization": "structural_sequence_ordering",
                        "behavior_a": row.get("behavior_a"),
                        "behavior_b": row.get("behavior_b"),
                        "behavior_a_schema": row.get("behavior_a_schema"),
                        "behavior_b_schema": row.get("behavior_b_schema"),
                        "behavior_a_path": row.get("behavior_a_path"),
                        "behavior_b_path": row.get("behavior_b_path"),
                        "parent": row.get("parent"),
                        "behavior_a_child_index": row.get("behavior_a_child_index"),
                        "behavior_b_child_index": row.get("behavior_b_child_index"),
                        "observed_relative_order": row.get("observed_relative_order"),
                        "required_relative_order": row.get("required_relative_order"),
                        "required_order_kind": row.get("required_order_kind"),
                        "dependency_predicate": req_key,
                        "dependency_type": row.get("dependency_type"),
                        "producer": row.get("behavior_a"),
                        "consumer": gap.consumer_behavior,
                        "contract_completeness": "DECLARED_DOMAIN_MODEL",
                        "no_reference_tree": True,
                        "intervention_supported": False,
                        "ambiguity_status": "UNIQUE",
                        "note": row.get("note"),
                    },
                    confidence_class=CONF_STRONG,
                    source_gap_ids=[gap.gap_id],
                    provenance=[
                        PROVENANCE_DECLARED,
                        PROVENANCE_TRACE,
                        PROVENANCE_GRAPH,
                        PROVENANCE_STATE,
                    ],
                    objective=req_key,
                )
            )

    def _mark_derivative_state_from_ordering(
        self, hypotheses: Sequence[SemanticFaultHypothesis]
    ) -> None:
        """Tag STATE/MID_RUN hyps whose predicate is explained by structural ordering."""
        order_preds: Dict[str, str] = {}
        order_dep: Dict[str, str] = {}
        for hyp in hypotheses:
            if hyp.hypothesis_type != HYP_ORDER:
                continue
            ev = hyp.evidence or {}
            if ev.get("localization") != "structural_sequence_ordering":
                continue
            pred = ev.get("dependency_predicate") or hyp.related_requirement
            if pred:
                order_preds[str(pred)] = hyp.hypothesis_id
                order_dep[str(pred)] = str(ev.get("dependency_type") or "")
        for hyp in hypotheses:
            if hyp.hypothesis_type not in {HYP_STATE, HYP_MID_RUN_STATE_LOSS}:
                continue
            pred = hyp.related_requirement or hyp.subject
            if not pred or str(pred) not in order_preds:
                continue
            # MID_RUN is derivative only when a declared sibling DELETE explains the loss.
            if hyp.hypothesis_type == HYP_MID_RUN_STATE_LOSS:
                if order_dep.get(str(pred)) != "DELETES_REQUIREMENT":
                    continue
            ev = dict(hyp.evidence or {})
            ev["derivative_of_ordering"] = True
            ev["ordering_hypothesis_id"] = order_preds[str(pred)]
            ev["derivative_class"] = "DERIVATIVE_STATE_SYMPTOM"
            ev["note"] = "state_symptom_derivative_of_structural_ordering"
            hyp.evidence = ev
            hyp.confidence_class = CONF_AMBIGUOUS

    def _domain_only_candidate_rows(
        self, forest: RequirementGraphForest, req_key: Optional[str]
    ) -> List[Tuple[Any, Dict[str, Any], str]]:
        """Return (node, desc, evidence_class) for DOMAIN_ONLY producers of req_key."""
        if not req_key:
            return []
        children = self._graph_index(forest)
        nodes = forest.nodes
        rows: List[Tuple[Any, Dict[str, Any], str]] = []
        seen = set()
        for desc in forest.branch_descriptors:
            nid = desc.get("behavior_node")
            node = nodes.get(nid) if nid else None
            if node is None or node.node_type != NODE_BEHAVIOR:
                continue
            if node.membership != MEMBERSHIP_DOMAIN_ONLY:
                continue
            root = nodes.get(desc.get("root_requirement")) if desc.get("root_requirement") else None
            key = None if root is None or root.predicate is None else root.predicate.key
            if key != req_key:
                continue
            schema = node.behavior_schema
            if not schema or schema in seen:
                continue
            seen.add(schema)
            klass, _extra = self._evidence_class(node, self._subtree(nid, children, nodes))
            rows.append((node, desc, klass))
        rows.sort(key=lambda row: str(row[0].behavior_schema))
        return rows

    def _provides_templates(self, schema: str) -> List[str]:
        keys: List[str] = []
        contract = self._contract_for_behavior(schema, schema)
        if contract is not None:
            keys.extend(str(e.key) for e in (contract.provides or []))
        cat = self.domain_catalogue
        if cat is not None and hasattr(cat, "get_behavior"):
            entry = cat.get_behavior(schema)
            if entry is not None and getattr(entry, "contract", None) is not None:
                keys.extend(str(e.key) for e in (entry.contract.provides or []))
        # Stable unique
        out: List[str] = []
        seen = set()
        for k in keys:
            if k not in seen:
                seen.add(k)
                out.append(k)
        return out

    def _delete_templates(self, schema: str) -> List[str]:
        keys: List[str] = []
        contract = self._contract_for_behavior(schema, schema)
        if contract is not None:
            keys.extend(
                str(e.key) for e in (contract.provides or []) if e.polarity == EFFECT_DELETE
            )
        cat = self.domain_catalogue
        if cat is not None and hasattr(cat, "get_behavior"):
            entry = cat.get_behavior(schema)
            if entry is not None and getattr(entry, "contract", None) is not None:
                keys.extend(
                    str(e.key)
                    for e in (entry.contract.provides or [])
                    if e.polarity == EFFECT_DELETE
                )
        out: List[str] = []
        seen = set()
        for k in keys:
            if k not in seen:
                seen.add(k)
                out.append(k)
        return out

    def _role_descriptor_for_schema(self, schema: Optional[str]):
        if not schema:
            return None
        keys: List[str] = []
        raw = str(schema)
        keys.append(raw)
        m_act = re.match(r"action:\s*([A-Za-z0-9_]+)", raw)
        if m_act is not None:
            keys.append(m_act.group(1))
        m_stem = re.match(r"^([A-Za-z0-9_]+)\(", raw)
        if m_stem is not None:
            keys.append(m_stem.group(1))
        seen = set()
        ordered: List[str] = []
        for k in keys:
            if k not in seen:
                seen.add(k)
                ordered.append(k)
        cat = self.domain_catalogue
        # Prefer catalogue schema entries (carry parameter roles) over tree contracts.
        if cat is not None and hasattr(cat, "get_behavior"):
            for key in ordered:
                entry = cat.get_behavior(key)
                if entry is not None:
                    return descriptor_from_catalogue_entry(entry)
        for key in ordered:
            contract = self._contract_for_behavior(key, key)
            if contract is not None:
                return descriptor_from_contract(contract)
        return None

    def _effect_frontier(self, analysis: CausalGapAnalysis) -> Set[str]:
        """Deprecated global union — prefer local causal frontier (Prompt 3.6)."""
        out: Set[str] = set()
        for gap in analysis.gaps:
            if gap.state_predicate is None:
                continue
            key = gap.state_predicate.key
            if not key or str(key).startswith("__"):
                continue
            out.add(str(key))
        return out

    def _local_causal_frontier(
        self,
        analysis: CausalGapAnalysis,
        *,
        req_key: str,
        consumer: Optional[str],
        forest: Optional[RequirementGraphForest] = None,
    ):
        frontier = build_causal_semantic_frontier(
            analysis,
            focal_predicate=req_key,
            consumer=consumer,
            forest=forest,
            contracts=self.contracts,
        )
        self._last_frontier = frontier
        return frontier

    def _domain_only_schemas_for_requirement(
        self, forest: RequirementGraphForest, req_key: Optional[str]
    ) -> List[str]:
        return [str(node.behavior_schema) for node, _d, _k in self._domain_only_candidate_rows(forest, req_key)]

    def _select_producer_for_requirement(
        self,
        *,
        analysis: CausalGapAnalysis,
        forest: RequirementGraphForest,
        req_key: str,
        consumer: Optional[str],
        existing_name: Optional[str],
        existing_schema: Optional[str],
    ) -> DisambiguationResult:
        rows = self._domain_only_candidate_rows(forest, req_key)
        cands: List[ProducerCandidateEvidence] = []
        for node, desc, klass in rows:
            schema = str(node.behavior_schema)
            role_desc = self._role_descriptor_for_schema(schema)
            role_set = None if role_desc is None else role_desc.role_set()
            cands.append(
                ProducerCandidateEvidence(
                    schema=schema,
                    binding=dict(node.binding or {}),
                    unbound_parameters=list(node.unbound_parameters or []),
                    grounding_status=node.grounding_status,
                    binding_status=node.binding_status or desc.get("binding_status"),
                    evidence_class=klass,
                    requirements_total=int(desc.get("requirements_total") or 0),
                    requirements_satisfied=int(desc.get("requirements_observed_satisfied") or 0),
                    requirements_unsatisfied=int(desc.get("requirements_unsatisfied") or 0),
                    requirements_unknown=int(desc.get("requirements_unknown") or 0),
                    provides_templates=self._provides_templates(schema),
                    delete_templates=self._delete_templates(schema),
                    parameter_roles=role_set,
                    role_descriptor=None if role_desc is None else role_desc.to_dict(),
                    node_id=node.node_id,
                )
            )
        frontier = self._local_causal_frontier(
            analysis, req_key=req_key, consumer=consumer, forest=forest
        )
        existing_desc = self._role_descriptor_for_schema(existing_schema)
        role_sig = build_producer_role_signature(
            required_predicate=req_key,
            frontier_predicates=frontier.coverage_predicates(),
            must_preserve=(),
            consumer=consumer,
            existing_schema=existing_schema,
            existing_descriptor=existing_desc,
            grounded_entities=action_args(consumer)
            | predicate_arg_constants(req_key)
            | action_args(existing_name),
        )
        self._last_role_signature = role_sig
        ctx = ProducerRoleContext(
            required_predicate=req_key,
            consumer=consumer,
            existing_behavior=existing_name,
            existing_behavior_schema=existing_schema,
            existing_behavior_args=action_args(existing_name),
            consumer_args=action_args(consumer) | predicate_arg_constants(req_key),
            effect_frontier=frontier.coverage_predicates(),
            gap_ids=list(frontier.gap_ids) or [
                g.gap_id
                for g in analysis.gaps
                if g.state_predicate is not None and g.state_predicate.key == req_key
            ],
            frontier_diagnostics=frontier.to_dict(),
            expected_parameter_roles=role_sig.expected_parameter_roles,
            must_preserve=set(role_sig.must_preserve),
            role_signature_diagnostics=role_sig.to_dict(),
        )
        result = disambiguate_producers(cands, ctx)
        self._last_disambiguation = result
        return result

    def _consumer_for_requirement(
        self, analysis: CausalGapAnalysis, req_key: Optional[str]
    ) -> Optional[str]:
        if not req_key:
            return None
        for gap in analysis.gaps:
            if gap.state_predicate is None or gap.state_predicate.key != req_key:
                continue
            if gap.gap_type == GAP_PRODUCER_GROUNDING_MISMATCH:
                continue
            if gap.state_role == VARIABLE_ENVIRONMENTAL or gap.semantic_role == "ENVIRONMENT":
                continue
            if gap.consumer_behavior:
                return gap.consumer_behavior
        return None

    def _contract_for_behavior(self, name: str, schema: Optional[str]) -> Optional[BehaviorContract]:
        for contract in self.contracts:
            if contract.behavior_id == name:
                return contract
        if schema:
            for contract in self.contracts:
                if contract.behavior_id == schema or schema in str(contract.behavior_id):
                    return contract
                meta = contract.metadata or {}
                if meta.get("schema_id") == schema or meta.get("predicate") == schema:
                    return contract
        return None

    def _behavior_produces_predicate(
        self,
        behavior_name: str,
        schema: Optional[str],
        req_key: str,
        binding: Mapping[str, Any],
    ) -> bool:
        contract = self._contract_for_behavior(behavior_name, schema)
        if contract is None:
            return False
        required = StatePredicate(key=req_key, value=True)
        for effect in contract.provides or []:
            unified = unify_terms(effect.key, required.key)
            if unified is None:
                # Also try applying known binding to effect then compare identity.
                grounded_key = apply_binding_to_text(effect.key, dict(binding or {}))
                if grounded_key == req_key:
                    grounded = StateEffect(
                        key=grounded_key,
                        value=effect.value,
                        polarity=effect.polarity,
                        metadata=dict(effect.metadata or {}),
                    )
                    if effect_satisfies_predicate(grounded, required):
                        return True
                continue
            grounded = StateEffect(
                key=apply_binding_to_text(effect.key, unified),
                value=effect.value,
                polarity=effect.polarity,
                metadata=dict(effect.metadata or {}),
            )
            if effect_satisfies_predicate(grounded, required):
                return True
        return False

    def _role_occupant(
        self,
        *,
        consumer: str,
        candidate_schema: str,
        candidate_binding: Mapping[str, Any],
        req_key: str,
        exclude_schemas: Optional[Set[str]] = None,
    ) -> Optional[Tuple[str, str, Dict[str, Any]]]:
        """Return (existing_name, existing_schema, role_evidence) or None.

        Requires same-parent upstream structural role PLUS grounding overlap with
        the candidate/requirement. Shared arguments alone (different parent) are
        not enough; adjacency alone (no overlap) is not enough.
        """
        cnode = self.structure_map.get(consumer)
        consumer_name = consumer
        if cnode is None:
            for name, node in self.structure_map.items():
                if consumer in name or name in consumer:
                    cnode = node
                    consumer_name = name
                    break
        if cnode is None or not cnode.parent_name:
            return None

        events = self._events()
        bind_vals = {str(v) for v in (candidate_binding or {}).values() if v is not None}
        overlap_universe = bind_vals | predicate_arg_constants(req_key) | action_args(consumer_name)
        excluded = set(exclude_schemas or set())
        if candidate_schema:
            excluded.add(candidate_schema)

        candidates: List[Tuple[int, int, str, str]] = []
        for name, node in self.structure_map.items():
            if name == consumer_name:
                continue
            if node.parent_name != cnode.parent_name:
                continue
            if node.child_index is None or cnode.child_index is None:
                continue
            if int(node.child_index) >= int(cnode.child_index):
                continue
            if node.node_type in COMPOSITE_NODE_TYPES:
                continue
            # Producer-role occupant must be a behavior/action, not a condition/target.
            ntype = str(node.node_type or "")
            nname = str(name)
            if nname.startswith("precondition:") or nname.startswith("target:"):
                continue
            if ntype in {"Condition", "Precondition", "Target"}:
                continue
            if ntype not in {"Action", "action"} and not nname.startswith("action:"):
                continue
            executed = name in events or any(name in k for k in events)
            if not executed:
                continue
            schema = _action_schema(name) or name
            if schema in excluded:
                continue
            args = set(_action_args(name))
            if not args and "(" not in str(name):
                overlap = 0
            else:
                overlap = len(args & overlap_universe) if overlap_universe else 0
            if overlap < 1 and overlap_universe:
                continue
            if not overlap_universe:
                continue
            candidates.append((int(node.child_index), overlap, name, schema))

        if not candidates:
            return None
        candidates.sort(key=lambda row: (row[0], row[1]), reverse=True)
        top_idx = candidates[0][0]
        at_top = [row for row in candidates if row[0] == top_idx]
        if len(at_top) > 1:
            at_top.sort(key=lambda row: row[1], reverse=True)
            if len(at_top) > 1 and at_top[0][1] == at_top[1][1]:
                return None
        _idx, overlap, name, schema = at_top[0]
        return (
            name,
            schema,
            {
                "same_parent": True,
                "parent": cnode.parent_name,
                "existing_child_index": _idx,
                "consumer_child_index": cnode.child_index,
                "binding_overlap": overlap,
                "relation": "upstream_sibling_producer_role",
                "consumer": consumer_name,
            },
        )

    def _role_occupant_from_executed_producer(
        self,
        *,
        analysis: CausalGapAnalysis,
        req_key: Optional[str],
        exclude_schemas: Optional[Set[str]] = None,
    ) -> Optional[Tuple[str, str, Dict[str, Any]]]:
        """Fallback A from ordinary PRODUCER_EXECUTED_NO_EFFECT gap evidence.

        When an Action executed as declared producer of q but failed to realize
        the effect, that Action occupies the producer role even if it is not an
        upstream sibling of the consumer. Conditions/targets remain excluded.
        """
        if not req_key:
            return None
        excluded = set(exclude_schemas or set())
        events = self._events()
        hits: List[Tuple[str, str]] = []
        for gap in analysis.gaps:
            if gap.state_predicate is None or gap.state_predicate.key != req_key:
                continue
            if gap.gap_type not in {
                GAP_PRODUCER_EXECUTED_NO_EFFECT,
                GAP_EXPECTED_EFFECT_MISSING,
            }:
                continue
            producer = gap.producer_behavior
            if not producer:
                continue
            # Resolve to a structure-map Action node.
            name = None
            node = None
            if producer in self.structure_map:
                name, node = producer, self.structure_map[producer]
            else:
                for n, sn in self.structure_map.items():
                    schema = _action_schema(n) or n
                    if schema == producer or producer in n or n.endswith(producer):
                        name, node = n, sn
                        break
            if name is None or node is None:
                continue
            ntype = str(node.node_type or "")
            nname = str(name)
            if nname.startswith("precondition:") or nname.startswith("target:"):
                continue
            if ntype in {"Condition", "Precondition", "Target"}:
                continue
            if ntype not in {"Action", "action"} and not nname.startswith("action:"):
                continue
            executed = name in events or any(name in k for k in events)
            if not executed:
                continue
            schema = _action_schema(name) or name
            # Catalogue stem for schema comparison (action: place(...) → place).
            stem = schema
            m = re.match(r"action:\s*([A-Za-z0-9_]+)", str(name))
            if m is not None:
                stem = m.group(1)
            else:
                m2 = re.match(r"^([A-Za-z0-9_]+)\(", str(schema))
                if m2 is not None:
                    stem = m2.group(1)
            if schema in excluded or stem in excluded:
                continue
            hits.append((name, stem))
        if not hits:
            return None
        # Deterministic unique occupant only.
        hits = sorted(set(hits), key=lambda row: row[0])
        if len(hits) == 1:
            name, stem = hits[0]
            return (
                name,
                stem,
                {
                    "same_parent": False,
                    "relation": "executed_producer_failed_effect",
                    "gap_types": [
                        GAP_PRODUCER_EXECUTED_NO_EFFECT,
                        GAP_EXPECTED_EFFECT_MISSING,
                    ],
                    "required_predicate": req_key,
                },
            )
        preferred = self._prefer_terminal_sequence_action_occupant(hits, req_key=req_key)
        if preferred is not None:
            return preferred
        return None

    def _prefer_terminal_sequence_action_occupant(
        self,
        hits: Sequence[Tuple[str, str]],
        *,
        req_key: str,
    ) -> Optional[Tuple[str, str, Dict[str, Any]]]:
        """When multiple executed producers claim q, prefer terminal action in mission sequence."""
        events = self._events()
        best: Optional[Tuple[int, str, str]] = None
        for name, stem in hits:
            node = self.structure_map.get(name)
            if node is None:
                continue
            nname = str(name)
            if not (
                nname.startswith("action:")
                or str(node.node_type or "") in {"Action", "action"}
            ):
                continue
            if name not in events and not any(name in k for k in events):
                continue
            idx = int(node.child_index or 0)
            parent = node.parent_name
            if not parent:
                continue
            if best is None or idx > best[0]:
                best = (idx, name, stem)
            elif best is not None and idx == best[0] and str(name) < str(best[1]):
                best = (idx, name, stem)
        if best is None:
            return None
        _idx, name, stem = best
        return (
            name,
            stem,
            {
                "same_parent": False,
                "relation": "executed_producer_failed_effect",
                "gap_types": [
                    GAP_PRODUCER_EXECUTED_NO_EFFECT,
                    GAP_EXPECTED_EFFECT_MISSING,
                ],
                "required_predicate": req_key,
                "tie_break": "terminal_sequence_action",
            },
        )

    def _selector_schema_from_name(self, node_name: str) -> Optional[str]:
        m = re.match(r"selector:\s*([A-Za-z0-9_]+)\(", str(node_name))
        return None if m is None else m.group(1)

    def _target_predicates_from_structure_map(self, selector_name: str) -> List[str]:
        out: List[str] = []
        for name, node in self.structure_map.items():
            if node.parent_name != selector_name:
                continue
            if str(name).startswith("target:"):
                pred = str(name).split(":", 1)[1].strip()
                if pred and pred not in out:
                    out.append(pred)
        return out

    def _target_predicates_from_behavior_tree(self, selector_name: str) -> List[str]:
        """Recover explicit ``target:`` children from the runtime BT skeleton when present."""
        if not self.behavior_tree:
            return []
        out: List[str] = []

        def walk(node: Mapping[str, Any], parent_name: Optional[str]) -> None:
            name = str(node.get("name") or "")
            if parent_name == selector_name and name.startswith("target:"):
                pred = name.split(":", 1)[1].strip()
                if pred and pred not in out:
                    out.append(pred)
            for child in node.get("children") or []:
                if isinstance(child, Mapping):
                    walk(child, name or parent_name)

        if isinstance(self.behavior_tree, Mapping):
            walk(self.behavior_tree, None)
        return out

    def _ground_binding_from_arg_source(
        self, schema: str, arg_source: str
    ) -> Optional[Dict[str, Any]]:
        cat = self.domain_catalogue
        if cat is None or not hasattr(cat, "get_behavior"):
            return None
        entry = cat.get_behavior(schema)
        if entry is None:
            return None
        args = _action_args(arg_source)
        if not args:
            return None
        names = list(getattr(entry, "parameter_schema", None) or [])
        binding: Dict[str, Any] = {}
        for index, arg in enumerate(args):
            if index < len(names):
                binding[str(names[index])] = arg
        return binding or None

    def _grounded_declared_add_effects(self, schema: str, arg_source: str) -> List[str]:
        """All grounded ADD effects of schema Y — no is_*_to-only restriction."""
        cat = self.domain_catalogue
        if cat is None or not hasattr(cat, "get_behavior"):
            return []
        entry = cat.get_behavior(schema)
        if entry is None:
            return []
        binding = self._ground_binding_from_arg_source(schema, arg_source)
        if not binding:
            return []
        grounded = ground_behavior(entry, binding)
        out: List[str] = []
        for effect in grounded.provides or []:
            polarity = getattr(effect, "polarity", None)
            if polarity == EFFECT_DELETE:
                continue
            if polarity not in {EFFECT_ADD, None}:
                continue
            key = str(effect.key)
            if key and key not in out:
                out.append(key)
        return out

    def _predicate_in_causal_gaps(self, req_key: str, analysis: CausalGapAnalysis) -> bool:
        for gap in analysis.gaps or []:
            pred = gap.state_predicate
            if pred is not None and pred.key == req_key:
                return True
        return False

    def _predicate_required_downstream(self, req_key: str) -> bool:
        for name, node in self.structure_map.items():
            nname = str(name)
            if nname.startswith("precondition:") and req_key in nname:
                return True
            for key in node.blackboard_reads or []:
                if str(key) == req_key:
                    return True
        return False

    def _q_is_causally_relevant(
        self,
        req_key: str,
        analysis: CausalGapAnalysis,
        *,
        explicit_target: bool = False,
    ) -> bool:
        if explicit_target:
            return True
        if self._predicate_unsatisfied_at_mission_end(req_key):
            return True
        if self._predicate_in_causal_gaps(req_key, analysis):
            return True
        if self._predicate_required_downstream(req_key):
            return True
        return False

    def _recover_selector_slot_outcome_q(
        self,
        selector_name: str,
        expected_schema: str,
        terminal_action: str,
        analysis: CausalGapAnalysis,
    ) -> Dict[str, Any]:
        """Generic candidate-q recovery for selector-slot substitution (P6.1).

        Priority:
          A. Explicit selector target (BT skeleton, then structure_map)
          B. Grounded declared ADD effects of expected schema Y (any predicate family)
          C. Relevance filter; unique support required (else ambiguous / no emit)
        """
        empty: Dict[str, Any] = {
            "req_key": None,
            "q_source": None,
            "candidate_effect_set": [],
            "relevant_candidates": [],
            "target_ambiguity": False,
            "selection_reason": None,
            "explicit_targets": [],
            "declared_add_effects": [],
        }
        # Prefer selector-name args (expected schema binding); fall back to terminal.
        declared: List[str] = []
        for src in (selector_name, terminal_action):
            declared = self._grounded_declared_add_effects(expected_schema, src)
            if declared:
                break

        bt_targets = self._target_predicates_from_behavior_tree(selector_name)
        sm_targets = self._target_predicates_from_structure_map(selector_name)
        explicit: List[Tuple[str, str]] = []
        seen: Set[str] = set()
        for pred in bt_targets:
            if pred not in seen:
                explicit.append((pred, "EXPLICIT_BT_TARGET"))
                seen.add(pred)
        for pred in sm_targets:
            if pred not in seen:
                explicit.append((pred, "STRUCTURE_MAP_TARGET"))
                seen.add(pred)

        candidate_set = list(dict.fromkeys([q for q, _ in explicit] + list(declared)))

        def _unique_supported(
            pairs: Sequence[Tuple[str, str]],
            *,
            treat_as_explicit: bool,
        ) -> Dict[str, Any]:
            relevant: List[Tuple[str, str]] = []
            for pred, source in pairs:
                if self._q_is_causally_relevant(
                    pred, analysis, explicit_target=treat_as_explicit
                ):
                    relevant.append((pred, source))
            uniq: List[Tuple[str, str]] = []
            seen_q: Set[str] = set()
            for pred, source in relevant:
                if pred in seen_q:
                    continue
                uniq.append((pred, source))
                seen_q.add(pred)
            if len(uniq) == 1:
                pred, source = uniq[0]
                return {
                    "req_key": pred,
                    "q_source": source,
                    "candidate_effect_set": candidate_set,
                    "relevant_candidates": [p for p, _ in uniq],
                    "target_ambiguity": False,
                    "selection_reason": (
                        "unique_explicit_target"
                        if treat_as_explicit
                        else "unique_relevant_declared_add"
                    ),
                    "explicit_targets": [p for p, _ in explicit],
                    "declared_add_effects": list(declared),
                }
            if len(uniq) > 1:
                return {
                    "req_key": None,
                    "q_source": None,
                    "candidate_effect_set": candidate_set,
                    "relevant_candidates": [p for p, _ in uniq],
                    "target_ambiguity": True,
                    "selection_reason": "multiple_equally_relevant_outcomes",
                    "explicit_targets": [p for p, _ in explicit],
                    "declared_add_effects": list(declared),
                }
            return dict(empty)

        if explicit:
            result = _unique_supported(explicit, treat_as_explicit=True)
            if result.get("req_key") or result.get("target_ambiguity"):
                result["candidate_effect_set"] = candidate_set
                result["explicit_targets"] = [p for p, _ in explicit]
                result["declared_add_effects"] = list(declared)
                return result

        declared_pairs = [(q, "DECLARED_ADD_EFFECT") for q in declared]
        result = _unique_supported(declared_pairs, treat_as_explicit=False)
        result["candidate_effect_set"] = candidate_set
        result["explicit_targets"] = [p for p, _ in explicit]
        result["declared_add_effects"] = list(declared)
        return result

    def _target_predicate_from_selector(
        self,
        selector_name: str,
        *,
        terminal_action: Optional[str] = None,
    ) -> Optional[str]:
        """Backward-compatible single-q helper; prefer ``_recover_selector_slot_outcome_q``."""
        for pred in self._target_predicates_from_behavior_tree(selector_name):
            return pred
        for pred in self._target_predicates_from_structure_map(selector_name):
            return pred
        expected = self._selector_schema_from_name(selector_name)
        if not expected:
            return None
        arg_source = (
            selector_name if _action_args(selector_name) else (terminal_action or selector_name)
        )
        adds = self._grounded_declared_add_effects(expected, arg_source)
        if len(adds) == 1:
            return adds[0]
        return None

    def _outcome_predicate_from_catalogue(self, schema: str, arg_source: str) -> Optional[str]:
        """Ground a unique declared ADD effect (any predicate family). Ambiguous → None."""
        adds = self._grounded_declared_add_effects(schema, arg_source)
        if len(adds) == 1:
            return adds[0]
        return None

    def _sequence_child_name(self, selector_name: str) -> Optional[str]:
        for name, node in self.structure_map.items():
            if node.parent_name != selector_name:
                continue
            if str(name).startswith("sequence:"):
                return name
        return None

    def _terminal_executed_action_in_sequence(self, sequence_name: str) -> Optional[str]:
        events = self._events()
        candidates: List[Tuple[int, str]] = []
        for name, node in self.structure_map.items():
            if node.parent_name != sequence_name:
                continue
            nname = str(name)
            if not (
                nname.startswith("action:")
                or str(node.node_type or "") in {"Action", "action"}
            ):
                continue
            if name not in events and not any(name in k for k in events):
                continue
            candidates.append((int(node.child_index or 0), name))
        if not candidates:
            return None
        candidates.sort(key=lambda row: (row[0], row[1]))
        return candidates[-1][1]

    def _predicate_unsatisfied_at_mission_end(self, req_key: str) -> bool:
        ticks = self.view.ticks()
        if not ticks:
            return False
        tick = ticks[-1]
        available, value = self._observe(req_key, tick)
        holds = predicate_holds(eq_true(req_key), available, value)
        # Mission-end outcome not established (false or never observed) supports slot mismatch.
        return holds is not True

    def _qualify_selector_candidate_binding(
        self,
        schema: str,
        req_key: str,
        action_name: str,
    ) -> Optional[Dict[str, Any]]:
        cat = self.domain_catalogue
        if cat is None or not hasattr(cat, "get_behavior"):
            return None
        entry = cat.get_behavior(schema)
        if entry is None:
            return None
        required = eq_true(req_key)
        qual = SemanticProducerQualifier().qualify_entry(
            entry,
            required,
            in_current_tree=False,
            executed_in_trace=False,
        )
        if qual.qualification in HARD_REJECT:
            return None
        binding = dict(qual.binding or {})
        args = _action_args(action_name)
        names = list(getattr(entry, "parameter_schema", None) or [])
        for i, arg in enumerate(args):
            if i < len(names):
                binding.setdefault(str(names[i]), arg)
        if qual.grounding_status not in {
            GROUNDING_FULLY_GROUNDED,
            "GROUNDED",
            "PARTIALLY_GROUNDED",
        }:
            if qual.unbound_parameters and len(qual.unbound_parameters) == len(names):
                return None
        if not binding:
            return None
        return binding

    def _last_action_status(self, action_name: str) -> Optional[str]:
        events = self._events()
        hits: List[Tuple[int, str]] = []
        for name, times in events.items():
            if name == action_name or action_name in name:
                hits.extend(times)
        if not hits:
            return None
        hits.sort(key=lambda row: row[0])
        return str(hits[-1][1])

    def _action_never_executed_successfully(self, action_name: str) -> bool:
        """True when the action never left pure execution failure in the trace."""
        events = self._events()
        hits: List[Tuple[int, str]] = []
        for name, times in events.items():
            if name == action_name or action_name in name:
                hits.extend(times)
        if not hits:
            return True
        return not any(str(status) in {"SUCCESS", "RUNNING"} for _, status in hits)

    def _duplicate_substitution_for_slot(
        self,
        hypotheses: Sequence[SemanticFaultHypothesis],
        terminal: str,
        expected_schema: str,
    ) -> bool:
        for hyp in hypotheses:
            if hyp.hypothesis_type != HYP_SUBSTITUTION:
                continue
            if (hyp.subject or "") == terminal and (hyp.related_behavior or "") == expected_schema:
                return True
        return False

    def _selector_slot_substitutions(
        self,
        analysis: CausalGapAnalysis,
        add,
        hypotheses: Sequence[SemanticFaultHypothesis],
    ) -> None:
        """Substitution when selector declares schema Y but terminal action is executed X≠Y."""
        if self.domain_catalogue is None:
            return
        for sel_name, _sel_node in self.structure_map.items():
            expected = self._selector_schema_from_name(sel_name)
            if not expected:
                continue
            seq_name = self._sequence_child_name(sel_name)
            if not seq_name:
                continue
            terminal = self._terminal_executed_action_in_sequence(seq_name)
            if not terminal:
                continue
            recovery = self._recover_selector_slot_outcome_q(
                sel_name, expected, terminal, analysis
            )
            if recovery.get("target_ambiguity"):
                self._slot_outcome_ambiguities.append(
                    {
                        "selector": sel_name,
                        "expected_schema": expected,
                        "terminal": terminal,
                        "relevant_candidates": list(recovery.get("relevant_candidates") or []),
                        "candidate_effect_set": list(recovery.get("candidate_effect_set") or []),
                        "selection_reason": recovery.get("selection_reason"),
                    }
                )
                continue
            req_key = recovery.get("req_key")
            if not req_key:
                continue
            if self._action_never_executed_successfully(terminal):
                continue
            actual = _action_schema(terminal)
            if not actual or actual == expected:
                continue
            if self._duplicate_substitution_for_slot(hypotheses, terminal, expected):
                continue
            binding = self._qualify_selector_candidate_binding(expected, req_key, terminal)
            if binding is None:
                # Prefer selector-grounded binding when terminal schema differs.
                binding = self._qualify_selector_candidate_binding(expected, req_key, sel_name)
            if binding is None:
                continue
            if self._behavior_produces_predicate(terminal, actual, req_key, binding):
                continue
            gap_ids = [
                g.gap_id
                for g in analysis.gaps
                if g.state_predicate is not None and g.state_predicate.key == req_key
            ]
            if not gap_ids and not self._predicate_unsatisfied_at_mission_end(req_key):
                continue
            role_ev = {
                "relation": "selector_slot_action_mismatch",
                "selector": sel_name,
                "expected_schema": expected,
                "actual_schema": actual,
                "target_predicate": req_key,
                "sequence": seq_name,
                "q_source": recovery.get("q_source"),
                "candidate_effect_set": list(recovery.get("candidate_effect_set") or []),
                "target_ambiguity": False,
                "selection_reason": recovery.get("selection_reason"),
                "relevant_gap": bool(gap_ids),
                "grounding_arg_source": "selector_or_terminal",
            }
            add(
                SemanticFaultHypothesis(
                    hypothesis_id="",
                    hypothesis_type=HYP_SUBSTITUTION,
                    subject=terminal,
                    related_requirement=req_key,
                    related_behavior=expected,
                    proposed_binding=binding,
                    evidence={
                        "existing_behavior": terminal,
                        "existing_behavior_schema": actual,
                        "candidate_behavior": expected,
                        "required_predicate": req_key,
                        "q": req_key,
                        "q_source": recovery.get("q_source"),
                        "candidate_effect_set": list(recovery.get("candidate_effect_set") or []),
                        "target_ambiguity": False,
                        "consumer": terminal,
                        "role_evidence": role_ev,
                        "grounding_status": GROUNDING_FULLY_GROUNDED,
                        "in_domain_catalogue": True,
                        "candidate_in_current_tree": False,
                        "existing_executed": True,
                        "evidence_class": EVIDENCE_DIRECT,
                        "note": "selector_slot_substitution_not_actual_cause",
                    },
                    confidence_class=CONF_STRONG,
                    source_gap_ids=gap_ids,
                    provenance=[
                        PROVENANCE_TRACE,
                        PROVENANCE_GRAPH,
                        PROVENANCE_DECLARED,
                    ],
                    evidence_class=EVIDENCE_DIRECT,
                    objective=req_key,
                )
            )

    def _substitution_candidate(
        self,
        *,
        analysis: CausalGapAnalysis,
        forest: RequirementGraphForest,
        schema: str,
        req_key: Optional[str],
        node,
        desc: Mapping[str, Any],
        klass: str,
        gaps: List[str],
        conf: str,
        nid: str,
        extra_n: int,
    ) -> Optional[SemanticFaultHypothesis]:
        """Emit BEHAVIOR_SUBSTITUTION_CANDIDATE under Prompt-3 or Prompt-3.5 paths.

        Prompt-3: unique DOMAIN_ONLY B + strong A role + A ⊭ q.
        Prompt-3.5: multiple B → contextual dominance → unique winner, then same A checks.
        Suppresses MISSING for the selected B when returned.
        """
        if not req_key or not schema:
            return None
        if klass not in {EVIDENCE_DIRECT, EVIDENCE_MULTI}:
            return None
        if node.unbound_parameters:
            return None

        domain_schemas = self._domain_only_schemas_for_requirement(forest, req_key)
        if not domain_schemas:
            return None

        consumer = self._consumer_for_requirement(analysis, req_key)
        if not consumer:
            return None

        # Provisional role occupant using merged candidate bindings (B-independent).
        merged_binding: Dict[str, Any] = {}
        for row_node, _desc, _klass in self._domain_only_candidate_rows(forest, req_key):
            for k, v in (row_node.binding or {}).items():
                merged_binding.setdefault(k, v)
        role = self._role_occupant(
            consumer=consumer,
            candidate_schema="",
            candidate_binding=merged_binding or (node.binding or {}),
            req_key=req_key,
            exclude_schemas=set(domain_schemas),
        )
        if role is None:
            role = self._role_occupant_from_executed_producer(
                analysis=analysis,
                req_key=req_key,
                exclude_schemas=set(domain_schemas),
            )
        existing_name = None if role is None else role[0]
        existing_schema = None if role is None else role[1]
        role_ev = None if role is None else role[2]

        disamb = self._select_producer_for_requirement(
            analysis=analysis,
            forest=forest,
            req_key=req_key,
            consumer=consumer,
            existing_name=existing_name,
            existing_schema=existing_schema,
        )

        # Prompt-3 high-confidence path: unique prequalified B.
        # Prompt-3.5: unique after contextual dominance/elimination.
        if disamb.ambiguous or not disamb.selected_schema:
            return None
        if disamb.selected_schema != schema:
            # Another branch owns the unique winner; keep MISSING on this node.
            return None

        if role is None:
            return None
        if existing_schema == schema or existing_name == schema:
            return None
        # Stem-aware: action: place(...) vs schema place
        existing_stem = existing_schema
        if existing_name:
            m = re.match(r"action:\s*([A-Za-z0-9_]+)", str(existing_name))
            if m is not None:
                existing_stem = m.group(1)
        if existing_stem == schema:
            return None
        produces = self._behavior_produces_predicate(
            existing_name or "", existing_schema, req_key, node.binding or {}
        )
        # Declared-but-unrealized q (executed producer gap): A may still be the
        # wrong role occupant even though its contract lists q.
        if produces and (role_ev or {}).get("relation") != "executed_producer_failed_effect":
            return None

        limitations: List[str] = []
        if klass == EVIDENCE_MULTI:
            limitations.append("candidate_may_require_additional_behavior")
        if disamb.path != "unique_prequalified":
            limitations.append(f"selected_via_{disamb.path}")
        if (role_ev or {}).get("relation") == "executed_producer_failed_effect":
            limitations.append("role_occupant_from_executed_producer_gap")

        return SemanticFaultHypothesis(
            hypothesis_id="",
            hypothesis_type=HYP_SUBSTITUTION,
            subject=existing_name,
            related_requirement=req_key,
            related_behavior=schema,
            proposed_binding=dict(node.binding),
            evidence={
                "existing_behavior": existing_name,
                "existing_behavior_schema": existing_schema,
                "candidate_behavior": schema,
                "required_predicate": req_key,
                "consumer": (role_ev or {}).get("consumer") or consumer,
                "role_evidence": role_ev,
                "qualification": getattr(node, "qualification", None),
                "grounding_status": getattr(node, "grounding_status", None),
                "in_domain_catalogue": node.in_domain_catalogue,
                "candidate_in_current_tree": False,
                "existing_executed": True,
                "evidence_class": klass,
                "branch": desc,
                "additional_behavior_count": extra_n,
                "tree_membership_candidate": MEMBERSHIP_DOMAIN_ONLY,
                "limitations": limitations,
                "note": "substitution_candidate_not_actual_cause",
                "diagnostics": {
                    "qualified_producer_candidates_considered": domain_schemas,
                    "role_candidates_considered": 1,
                    "disambiguation": disamb.to_dict(),
                    "selection_path": disamb.path,
                },
            },
            confidence_class=CONF_MODEL if klass == EVIDENCE_DIRECT else CONF_AMBIGUOUS,
            source_gap_ids=gaps,
            source_requirement_graph_nodes=[nid],
            evidence_class=klass,
            provenance=[PROVENANCE_GRAPH, PROVENANCE_DECLARED, PROVENANCE_TRACE, PROVENANCE_UNIFY],
            objective=req_key,
        )

    def _child_index(self, producer: Optional[str], consumer: Optional[str]) -> Optional[Dict[str, Any]]:
        if not producer or not consumer:
            return None
        p = self.structure_map.get(producer)
        c = self.structure_map.get(consumer)
        if p is None or c is None:
            for name, node in self.structure_map.items():
                if producer in name:
                    p = node
                if consumer in name:
                    c = node
        if p is None or c is None:
            return None
        return {
            "producer_child_index": p.child_index,
            "consumer_child_index": c.child_index,
            "same_parent": p.parent_name == c.parent_name,
        }

    def _enclosing_action_instance(self, consumer_name: Optional[str]) -> Optional[str]:
        """Return the action node in the same sequence as a failed precondition/target."""
        if not consumer_name:
            return None
        node = self.structure_map.get(consumer_name)
        if node is None:
            return None
        parent = node.parent_name
        if parent and str(parent).startswith("sequence:"):
            actions: List[Tuple[int, str]] = []
            for name, child in self.structure_map.items():
                if child.parent_name != parent:
                    continue
                nname = str(name)
                if nname.startswith("action:") or str(child.node_type or "") in {"Action", "action"}:
                    actions.append((int(child.child_index or 0), nname))
            if actions:
                actions.sort(key=lambda row: (row[0], row[1]))
                return actions[-1][1]
        # Walk up one level (selector → sequence → action).
        if parent:
            return self._enclosing_action_instance(parent)
        return None

    def _binding_for_action_instance(self, action_name: str) -> Tuple[Optional[str], Dict[str, Any], List[str]]:
        schema = _action_schema(action_name)
        if schema and schema.startswith("action:"):
            schema = _action_schema(schema)
        # Prefer catalogue parameter schema; fall back to positional arg index names.
        names: List[str] = []
        roles: Dict[str, Optional[str]] = {}
        cat = self.domain_catalogue
        if cat is not None and schema and hasattr(cat, "get_behavior"):
            entry = cat.get_behavior(schema)
            if entry is not None:
                names = list(getattr(entry, "parameter_schema", None) or [])
                for param in getattr(entry, "parameters", None) or []:
                    pname = getattr(param, "name", None)
                    if pname:
                        roles[str(pname)] = getattr(param, "role", None)
        args = _action_args(action_name)
        if not names:
            names = [f"arg{i}" for i in range(len(args))]
        binding: Dict[str, Any] = {}
        for index, arg in enumerate(args):
            if index < len(names):
                binding[str(names[index])] = arg
        return schema, binding, [roles.get(n) for n in names]

    def _requirement_induced_by_binding(
        self,
        schema: str,
        binding: Mapping[str, Any],
        req_key: str,
    ) -> bool:
        cat = self.domain_catalogue
        if cat is None or not hasattr(cat, "get_behavior"):
            _, pred_args = parse_term(req_key)
            return bool(pred_args) and set(pred_args).issubset(set(str(v) for v in binding.values()))
        entry = cat.get_behavior(schema)
        if entry is None:
            _, pred_args = parse_term(req_key)
            return bool(pred_args) and set(pred_args).issubset(set(str(v) for v in binding.values()))
        grounded = ground_behavior(entry, dict(binding))
        for pred in grounded.requires or []:
            if str(pred.key) == req_key:
                return True
        # Unification fallback: template require unifies to req_key under binding.
        for pred in (entry.contract.requires if entry.contract else []) or []:
            unified = unify_terms(str(pred.key), req_key)
            if unified is None:
                continue
            if all(str(binding.get(k)) == str(v) for k, v in unified.items() if k in binding):
                return True
        _, pred_args = parse_term(req_key)
        return bool(pred_args) and set(pred_args).issubset(set(str(v) for v in binding.values()))

    def _rewrite_predicate_arg(self, req_key: str, old: Any, new: Any) -> Optional[str]:
        fun, args = parse_term(req_key)
        if not args:
            return None
        replaced = False
        out: List[str] = []
        for arg in args:
            if not replaced and str(arg) == str(old):
                out.append(str(new))
                replaced = True
            else:
                out.append(arg)
        if not replaced:
            return None
        return f"{fun}({', '.join(out)})"

    def _predicate_true_at_tick(self, req_key: str, tick: Optional[int]) -> bool:
        ticks = self.view.ticks()
        if not ticks:
            return False
        use = int(tick) if tick is not None else ticks[-1]
        if use not in ticks:
            use = ticks[-1]
        available, value = self._observe(req_key, use)
        return predicate_holds(eq_true(req_key), available, value) is True

    def _consumer_induced_parameter_fault(
        self,
        gap: CausalGap,
    ) -> Optional[Dict[str, Any]]:
        """Localize parameter fault to consumer action when its binding induces the failed req."""
        pred = gap.state_predicate
        if pred is None:
            return None
        req_key = pred.key
        action = self._enclosing_action_instance(gap.consumer_behavior)
        if not action:
            return None
        schema, binding, _role_list = self._binding_for_action_instance(action)
        if not schema or not binding:
            return None
        if not self._requirement_induced_by_binding(schema, binding, req_key):
            return None
        mismatch = (gap.evidence or {}).get("mismatch") or {}
        conflicts = mismatch.get("conflicts") or {}
        # Map wrong literal → established alternate from producer conflict and/or world.
        param_to_alts: Dict[str, Set[str]] = defaultdict(set)
        param_roles: Dict[str, Optional[str]] = {}
        cat = self.domain_catalogue
        if cat is not None and hasattr(cat, "get_behavior"):
            entry = cat.get_behavior(schema)
            if entry is not None:
                for param in getattr(entry, "parameters", None) or []:
                    pname = getattr(param, "name", None)
                    if pname:
                        param_roles[str(pname)] = getattr(param, "role", None)
        for _prod_param, row in conflicts.items():
            if not isinstance(row, Mapping):
                continue
            wrong = row.get("required_unification")
            alt = row.get("executed")
            if wrong is None or alt is None:
                continue
            if str(wrong) == str(alt):
                continue
            rewritten = self._rewrite_predicate_arg(req_key, wrong, alt)
            if rewritten is None or not self._predicate_true_at_tick(rewritten, gap.tick):
                continue
            for pname, pval in binding.items():
                if str(pval) != str(wrong):
                    continue
                param_to_alts[str(pname)].add(str(alt))
        # Also scan established same-functor predicates at the gap tick.
        fun, pred_args = parse_term(req_key)
        if fun and pred_args:
            ticks = self.view.ticks()
            use = int(gap.tick) if gap.tick is not None else (ticks[-1] if ticks else 0)
            state = {}
            for rec in self.tick_records:
                if int(rec.tick) == use:
                    state = dict(rec.blackboard_state or {})
                    break
            for key, value in state.items():
                if value is not True:
                    continue
                sfun, sargs = parse_term(str(key))
                if sfun != fun or len(sargs) != len(pred_args):
                    continue
                diffs = [
                    (i, pred_args[i], sargs[i])
                    for i in range(len(pred_args))
                    if str(pred_args[i]) != str(sargs[i])
                ]
                if len(diffs) != 1:
                    continue
                _i, wrong, alt = diffs[0]
                for pname, pval in binding.items():
                    if str(pval) == str(wrong):
                        param_to_alts[str(pname)].add(str(alt))
        if not param_to_alts:
            return None
        # Unique localization: exactly one parameter with exactly one supported candidate.
        if len(param_to_alts) == 1:
            pname, alts = next(iter(param_to_alts.items()))
            if len(alts) == 1:
                alt = next(iter(alts))
                observed_val = binding.get(pname)
                return {
                    "ambiguous": False,
                    "behavior_schema": schema,
                    "behavior_instance": action,
                    "parameter_name": pname,
                    "parameter_role": param_roles.get(pname),
                    "observed_binding": {pname: observed_val},
                    "required_binding": {pname: alt},
                    "alternative_binding": {**binding, pname: alt},
                    "mismatched_parameters": [pname],
                    "affected_predicate": req_key,
                    "localization": "consumer_induced_requirement",
                    "excluded_producer_schema": str(
                        ((gap.evidence or {}).get("mismatch") or {}).get("behavior_schema")
                        or gap.producer_behavior
                        or ""
                    ),
                }
        return {
            "ambiguous": True,
            "behavior_schema": schema,
            "behavior_instance": action,
            "candidates": {k: sorted(v) for k, v in sorted(param_to_alts.items())},
        }

    def _find_action_instance_for_schema_binding(
        self,
        schema: str,
        observed: Mapping[str, Any],
    ) -> Optional[str]:
        """Locate executed ``action: schema(...)`` whose args match observed param values."""
        candidates: List[str] = []
        for name in self.structure_map:
            nname = str(name)
            if not nname.startswith("action:"):
                continue
            sch, binding, _roles = self._binding_for_action_instance(nname)
            if sch != schema:
                continue
            if all(str(binding.get(k)) == str(v) for k, v in observed.items()):
                candidates.append(nname)
        if len(candidates) == 1:
            return candidates[0]
        if not candidates:
            return None
        # Prefer an instance that appears in the event trace.
        events = self._events()
        traced = [c for c in candidates if c in events or any(c in k for k in events)]
        if len(traced) == 1:
            return traced[0]
        return sorted(candidates)[0]

    def _producer_parameter_fault(
        self,
        gap: CausalGap,
        forest: RequirementGraphForest,
    ) -> Optional[Dict[str, Any]]:
        """Localize parameter fault to producer binding from gap.mismatch conflicts."""
        mismatch = (gap.evidence or {}).get("mismatch") or {}
        schema = str(mismatch.get("behavior_schema") or gap.producer_behavior or "")
        conflicts = mismatch.get("conflicts") or {}
        if not schema or not isinstance(conflicts, Mapping) or not conflicts:
            return None
        rows: List[Tuple[str, Any, Any]] = []
        for name, row in conflicts.items():
            if not isinstance(row, Mapping):
                continue
            executed = row.get("executed")
            required = row.get("required_unification")
            if executed is None or required is None:
                continue
            if str(executed) == str(required):
                continue
            rows.append((str(name), executed, required))
        if not rows:
            return None
        if len(rows) != 1:
            return {
                "ambiguous": True,
                "behavior_schema": schema,
                "candidates": {
                    n: {"executed": ex, "required": req} for n, ex, req in sorted(rows)
                },
                "localization": "producer_executed_grounding",
            }
        pname, observed_val, required_val = rows[0]
        observed = {pname: observed_val}
        required = {pname: required_val}
        instance = self._find_action_instance_for_schema_binding(schema, observed)
        full_binding: Dict[str, Any] = dict(observed)
        if instance:
            _sch, binding, _roles = self._binding_for_action_instance(instance)
            full_binding = dict(binding)
        alt_binding = {**full_binding, pname: required_val}
        # Prefer a forest node that already carries the required binding when available.
        alt_node = None
        for node in forest.nodes.values():
            if node.node_type != NODE_BEHAVIOR or node.behavior_schema != schema:
                continue
            if all(str(node.binding.get(k)) == str(v) for k, v in required.items()):
                alt_node = node.node_id
                alt_binding = dict(node.binding)
                break
        param_role = None
        cat = self.domain_catalogue
        if cat is not None and hasattr(cat, "get_behavior"):
            entry = cat.get_behavior(schema)
            if entry is not None:
                for param in getattr(entry, "parameters", None) or []:
                    if str(getattr(param, "name", "")) == pname:
                        param_role = getattr(param, "role", None)
                        break
        req_key = None if gap.state_predicate is None else gap.state_predicate.key
        return {
            "ambiguous": False,
            "behavior_schema": schema,
            "behavior_instance": instance or schema,
            "parameter_name": pname,
            "parameter_role": param_role,
            "observed_binding": observed,
            "required_binding": required,
            "alternative_binding": alt_binding,
            "mismatched_parameters": [pname],
            "affected_predicate": req_key,
            "localization": "producer_executed_grounding",
            "alternate_value_source": "PRODUCER_CONFLICT_REQUIRED_UNIFICATION",
            "source_requirement_graph_node": alt_node,
        }

    def _emit_parameter_hypothesis(
        self,
        add,
        *,
        gap: CausalGap,
        hit: Mapping[str, Any],
        classification: str,
        ambiguity_group_id: Optional[str] = None,
        paired_localization: Optional[str] = None,
    ) -> SemanticFaultHypothesis:
        schema = str(hit.get("behavior_schema") or "")
        instance = str(hit.get("behavior_instance") or schema)
        localization = str(hit.get("localization") or "")
        evidence: Dict[str, Any] = {
            "behavior_schema": schema,
            "behavior_instance": instance,
            "parameter_name": hit.get("parameter_name"),
            "parameter_role": hit.get("parameter_role"),
            "observed_binding": dict(hit.get("observed_binding") or {}),
            "required_binding": dict(hit.get("required_binding") or {}),
            "alternative_binding": dict(hit.get("alternative_binding") or {}),
            "mismatched_parameters": list(hit.get("mismatched_parameters") or []),
            "affected_predicate": hit.get("affected_predicate"),
            "localization": localization,
            "parameter_classification": classification,
            "same_schema": True,
            "alternate_value_source": hit.get("alternate_value_source"),
            "note": "not_WRONG_PARAMETER_actual_cause",
        }
        if localization == "consumer_induced_requirement":
            evidence["observed_value_source"] = "CONSUMER_REQUIREMENT_BINDING"
            evidence["alternate_value_source"] = (
                hit.get("alternate_value_source") or "ESTABLISHED_WORLD_PREDICATE"
            )
            # Provenance only — does not suppress a paired producer hypothesis.
            related_prod = hit.get("related_producer_schema") or hit.get(
                "excluded_producer_schema"
            )
            if related_prod:
                evidence["related_producer_schema"] = related_prod
        if ambiguity_group_id:
            evidence["ambiguity_group_id"] = ambiguity_group_id
            evidence["ambiguity_type"] = "PRODUCER_CONSUMER_PARAMETER_LOCALIZATION"
            evidence["paired_localization"] = paired_localization
            evidence["shared_gap_id"] = gap.gap_id
            evidence["shared_predicate"] = (
                None if gap.state_predicate is None else gap.state_predicate.key
            )
            evidence["shared_binding_conflict"] = True
        conf = CONF_MODEL
        if classification == "PRODUCER_CONSUMER_AMBIGUOUS":
            conf = CONF_AMBIGUOUS
        nodes = []
        if hit.get("source_requirement_graph_node"):
            nodes = [hit["source_requirement_graph_node"]]
        return add(
            SemanticFaultHypothesis(
                hypothesis_id="",
                hypothesis_type=HYP_PARAM,
                subject=instance,
                related_requirement=hit.get("affected_predicate"),
                related_behavior=schema,
                proposed_binding=dict(hit.get("alternative_binding") or {}),
                evidence=evidence,
                confidence_class=conf,
                source_gap_ids=[gap.gap_id],
                source_requirement_graph_nodes=nodes,
                provenance=[
                    PROVENANCE_UNIFY,
                    PROVENANCE_TRACE,
                    PROVENANCE_GRAPH,
                    PROVENANCE_STATE,
                ],
                objective=hit.get("affected_predicate"),
            )
        )

    def _parameter_mismatch(
        self, analysis: CausalGapAnalysis, forest: RequirementGraphForest, add
    ) -> None:
        """Emit producer and/or consumer PARAMETER hyps without forced priority (P6.2)."""
        for gap in analysis.gaps:
            if gap.gap_type != GAP_PRODUCER_GROUNDING_MISMATCH:
                continue
            producer_hit = self._producer_parameter_fault(gap, forest)
            consumer_hit = self._consumer_induced_parameter_fault(gap)
            producer_ok = bool(producer_hit) and not producer_hit.get("ambiguous")
            consumer_ok = bool(consumer_hit) and not consumer_hit.get("ambiguous")

            if producer_ok and consumer_ok:
                group_id = f"param_ambig:{gap.gap_id}"
                # Annotate consumer with related producer schema for provenance.
                consumer_hit = dict(consumer_hit)
                consumer_hit["related_producer_schema"] = producer_hit.get(
                    "behavior_schema"
                )
                consumer_hit["alternate_value_source"] = "ESTABLISHED_WORLD_PREDICATE"
                prod_hyp = self._emit_parameter_hypothesis(
                    add,
                    gap=gap,
                    hit=producer_hit,
                    classification="PRODUCER_CONSUMER_AMBIGUOUS",
                    ambiguity_group_id=group_id,
                    paired_localization="consumer_induced_requirement",
                )
                cons_hyp = self._emit_parameter_hypothesis(
                    add,
                    gap=gap,
                    hit=consumer_hit,
                    classification="PRODUCER_CONSUMER_AMBIGUOUS",
                    ambiguity_group_id=group_id,
                    paired_localization="producer_executed_grounding",
                )
                # Cross-link after both IDs exist.
                for a, b in ((prod_hyp, cons_hyp), (cons_hyp, prod_hyp)):
                    ev = a.evidence or {}
                    ev["alternative_hypothesis_ids"] = [b.hypothesis_id]
                    a.evidence = ev
                    if b.hypothesis_id not in (a.alternatives or []):
                        a.alternatives = list(a.alternatives or []) + [b.hypothesis_id]
                continue

            if consumer_ok:
                consumer_hit = dict(consumer_hit)
                consumer_hit["related_producer_schema"] = consumer_hit.get(
                    "excluded_producer_schema"
                )
                consumer_hit["alternate_value_source"] = "ESTABLISHED_WORLD_PREDICATE"
                self._emit_parameter_hypothesis(
                    add,
                    gap=gap,
                    hit=consumer_hit,
                    classification="CONSUMER_ONLY",
                )
                continue

            if producer_ok:
                self._emit_parameter_hypothesis(
                    add,
                    gap=gap,
                    hit=producer_hit,
                    classification="PRODUCER_ONLY",
                )
                continue

            if consumer_hit is not None and consumer_hit.get("ambiguous"):
                add(
                    SemanticFaultHypothesis(
                        hypothesis_id="",
                        hypothesis_type=HYP_PARAM,
                        subject=str(
                            consumer_hit.get("behavior_instance")
                            or consumer_hit.get("behavior_schema")
                        ),
                        related_requirement=(
                            None if gap.state_predicate is None else gap.state_predicate.key
                        ),
                        related_behavior=str(consumer_hit.get("behavior_schema") or ""),
                        proposed_binding={},
                        evidence={
                            "localization": "consumer_induced_ambiguous",
                            "parameter_classification": "AMBIGUOUS_WITHIN_CONSUMER",
                            "candidates": consumer_hit.get("candidates"),
                            "behavior_instance": consumer_hit.get("behavior_instance"),
                            "note": "ambiguous_parameter_candidates_not_selected",
                        },
                        confidence_class=CONF_AMBIGUOUS,
                        source_gap_ids=[gap.gap_id],
                        provenance=[PROVENANCE_UNIFY, PROVENANCE_TRACE, PROVENANCE_GRAPH],
                        objective=(
                            None if gap.state_predicate is None else gap.state_predicate.key
                        ),
                    )
                )
                continue

            if producer_hit is not None and producer_hit.get("ambiguous"):
                add(
                    SemanticFaultHypothesis(
                        hypothesis_id="",
                        hypothesis_type=HYP_PARAM,
                        subject=str(producer_hit.get("behavior_schema") or ""),
                        related_requirement=(
                            None if gap.state_predicate is None else gap.state_predicate.key
                        ),
                        related_behavior=str(producer_hit.get("behavior_schema") or ""),
                        proposed_binding={},
                        evidence={
                            "localization": "producer_executed_grounding",
                            "parameter_classification": "AMBIGUOUS_WITHIN_PRODUCER",
                            "candidates": producer_hit.get("candidates"),
                            "note": "ambiguous_producer_parameter_candidates_not_selected",
                        },
                        confidence_class=CONF_AMBIGUOUS,
                        source_gap_ids=[gap.gap_id],
                        provenance=[PROVENANCE_UNIFY, PROVENANCE_TRACE, PROVENANCE_GRAPH],
                        objective=(
                            None if gap.state_predicate is None else gap.state_predicate.key
                        ),
                    )
                )

    def _unmodeled(self, analysis: CausalGapAnalysis, add) -> None:
        if not analysis.analysis_available:
            add(
                SemanticFaultHypothesis(
                    hypothesis_id="",
                    hypothesis_type=HYP_UNMODELED,
                    evidence={"reason": analysis.reason or "analysis_unavailable"},
                    confidence_class=CONF_INSUFFICIENT,
                    provenance=[PROVENANCE_TRACE],
                )
            )
            return
        for gap in analysis.gaps:
            if gap.gap_type != GAP_MISSING_OBSERVATION:
                continue
            add(
                SemanticFaultHypothesis(
                    hypothesis_id="",
                    hypothesis_type=HYP_UNMODELED,
                    subject=None if gap.state_predicate is None else gap.state_predicate.key,
                    related_requirement=None if gap.state_predicate is None else gap.state_predicate.key,
                    related_behavior=gap.consumer_behavior,
                    evidence={"reason": "unknown_requirement_state", "gap_type": gap.gap_type},
                    confidence_class=CONF_INSUFFICIENT,
                    source_gap_ids=[gap.gap_id],
                    provenance=[PROVENANCE_STATE],
                )
            )

    def _group(self, out: SemanticHypothesisAnalysis) -> None:
        by_obj: Dict[str, List[str]] = defaultdict(list)
        for hyp in out.hypotheses:
            obj = hyp.objective or hyp.related_requirement or hyp.related_behavior or hyp.hypothesis_type
            by_obj[str(obj)].append(hyp.hypothesis_id)
        for hyp in out.hypotheses:
            obj = hyp.objective or hyp.related_requirement or hyp.related_behavior or hyp.hypothesis_type
            hyp.alternatives = [i for i in by_obj[str(obj)] if i != hyp.hypothesis_id]
        for obj, alts in by_obj.items():
            diagnostic = any(d.get("predicate") == obj for d in out.diagnostic_objectives)
            out.sets.append(HypothesisSet(objective=obj, alternatives=list(alts), diagnostic_only=diagnostic))

    def _metrics(self, out: SemanticHypothesisAnalysis) -> Dict[str, Any]:
        hyps = out.hypotheses

        def count(typ: str) -> int:
            return sum(1 for h in hyps if h.hypothesis_type == typ)

        by_type: Dict[str, int] = defaultdict(int)
        for h in hyps:
            by_type[h.hypothesis_type] += 1
        return {
            "hypothesis_count": len(hyps),
            "hypothesis_count_by_type": dict(by_type),
            "strong_model_supported": sum(1 for h in hyps if h.confidence_class == CONF_STRONG),
            "model_supported": sum(1 for h in hyps if h.confidence_class == CONF_MODEL),
            "ambiguous": sum(1 for h in hyps if h.confidence_class == CONF_AMBIGUOUS),
            "insufficient": sum(1 for h in hyps if h.confidence_class == CONF_INSUFFICIENT),
            "direct_feasible_missing_candidates": sum(
                1 for h in hyps if h.hypothesis_type == HYP_MISSING and h.evidence_class == EVIDENCE_DIRECT
            ),
            "multi_step_missing_candidates": sum(
                1 for h in hyps if h.hypothesis_type == HYP_MISSING and h.evidence_class == EVIDENCE_MULTI
            ),
            "parameter_mismatch_count": count(HYP_PARAM),
            "effect_failure_count": count(HYP_EFFECT),
            "execution_failure_count": count(HYP_EXECUTION),
            "reachability_count": count(HYP_REACH),
            "ordering_count": count(HYP_ORDER),
            "environmental_count": count(HYP_ENV),
            "substitution_count": count(HYP_SUBSTITUTION),
            "unexpected_structure_count": count(HYP_UNEXPECTED_STRUCTURE),
        }
