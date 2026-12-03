"""State-aware symbolic counterfactuals for Phase-9 hypotheses.

Does not mutate observed traces, gaps, or Requirement Graphs.
Does not feed results into Halpern–Pearl.

Phase-10 PREVENTS_FAILURE means a modeled repair is sufficient to avoid the
observed failure under the selected symbolic counterfactual mode. It is not an
HP actual-cause result. Phase 11 additionally requires the actual causal
proposition to hold and to satisfy configured AC1/AC2/AC3 criteria.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from btrace.shared.behavior_contract import BehaviorContract
from btrace.shared.counterfactual_state import (
    FAILURE,
    METHOD_STRUCTURAL,
    METHOD_SYMBOLIC_STATE,
    METHOD_SYMBOLIC_STRUCTURAL_REPAIR,
    METHOD_UNSUPPORTED,
    NOT_EXECUTED,
    RUNNING,
    SUCCESS,
    TAXONOMY_COUNTERFACTUAL_RUNNING,
    TAXONOMY_COUNTERFACTUAL_UNKNOWN,
    TAXONOMY_INTERVENTION_NOT_APPLICABLE,
    TAXONOMY_MISSION_FAILURE,
    TAXONOMY_MISSION_SUCCESS,
    TAXONOMY_UNSUPPORTED_INTERVENTION,
    UNKNOWN,
    SetNodeOutcome,
)
from btrace.shared.data_types import FailureNode, TickRecord
from btrace.shared.domain_catalogue import DomainBehaviorCatalogue, apply_binding_to_contract, ground_behavior
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.mission_outcome import (
    MissionOutcomeEvaluator,
    MissionOutcomeInputs,
    default_outcome_evaluator,
)
from btrace.shared.requirement_graph import (
    NODE_BEHAVIOR,
    NODE_CYCLE,
    NODE_REQUIREMENT,
    NODE_TRUNCATED,
    RequirementGraphForest,
)
from btrace.shared.semantic_fault import (
    ACTUAL_CAUSE_UNTESTED,
    EVIDENCE_MULTI,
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
    SemanticHypothesisAnalysis,
)
from btrace.shared.semantic_index import ConsumerIndex, predicate_holds
from btrace.shared.state_model import EFFECT_ADD, EFFECT_DELETE, StateEffect, StatePredicate
from btrace.shared.status_lookup import COMPOSITE_NODE_TYPES, get_node_status, structural_root_name
from btrace.step4_causality_testing.structural_counterfactual import StructuralCounterfactualEngine

MODE_CONSERVATIVE = "CONSERVATIVE"
MODE_CONTRACT_SIMULATION = "CONTRACT_SIMULATION"

REQ_SATISFIED = "SATISFIED"
REQ_UNSATISFIED = "UNSATISFIED"
REQ_UNKNOWN = "UNKNOWN"

EXEC_EXECUTABLE = "EXECUTABLE"
EXEC_NOT_EXECUTABLE = "NOT_EXECUTABLE"
EXEC_UNKNOWN_REQS = "EXECUTABLE_WITH_UNKNOWN_REQUIREMENTS"
EXEC_EXECUTED = "EXECUTED_SYMBOLICALLY"
EXEC_UNSUPPORTED = "UNSUPPORTED"

INTERVENTION_STATE_REPAIR = "STATE_REPAIR"
INTERVENTION_ENVIRONMENT_REPAIR = "ENVIRONMENT_REPAIR"
INTERVENTION_EFFECT_REPAIR = "EFFECT_REPAIR"
INTERVENTION_BEHAVIOR_SUCCESS = "BEHAVIOR_SUCCESS"
INTERVENTION_INSERT_EXECUTE = "InsertAndExecuteBehavior"
INTERVENTION_REPLACE_BEHAVIOR = "ReplaceBehavior"
INTERVENTION_REMOVE_NODE = "RemoveNode"
INTERVENTION_PARAMETER_REBIND = "PARAMETER_REBIND"
INTERVENTION_REACHABILITY = "SYMBOLIC_REACHABILITY_REPAIR"
INTERVENTION_ORDER = "ORDER_REPAIR"
INTERVENTION_ENSURE_BEFORE_BEHAVIOR = "ENSURE_STATE_BEFORE_BEHAVIOR"

VAL_PREVENTS = "PREVENTS_FAILURE"
VAL_DOES_NOT = "DOES_NOT_PREVENT_FAILURE"
VAL_INCONCLUSIVE = "INCONCLUSIVE"
VAL_UNSUPPORTED = "UNSUPPORTED"

STRENGTH_DIRECT_STATE = "DIRECT_STATE_REPAIR"
STRENGTH_DIRECT_EFFECT = "DIRECT_EFFECT_REPAIR"
STRENGTH_DIRECT_BEHAVIOR = "DIRECT_BEHAVIOR_REPAIR"
STRENGTH_CONTRACT = "CONTRACT_SIMULATION"
STRENGTH_MULTI = "MULTI_STEP_CONTRACT_SIMULATION"
STRENGTH_UNKNOWN = "UNKNOWN_DOWNSTREAM"
STRENGTH_UNSUPPORTED = "UNSUPPORTED"

ASSUMPTION_CONTRACT_SUCCESS = "SUCCESSFUL_CONTRACT_EXECUTION"


@dataclass
class CounterfactualWorld:
    """Mutable copy of symbolic state. Never aliases observed snapshots."""

    values: Dict[str, Any]
    changed: Dict[str, Dict[str, Any]] = field(default_factory=dict)

    @classmethod
    def from_mapping(cls, mapping: Optional[Mapping[str, Any]]) -> "CounterfactualWorld":
        return cls(values=copy.deepcopy(dict(mapping or {})))

    def snapshot(self) -> Dict[str, Any]:
        return copy.deepcopy(self.values)

    def exists(self, key: str) -> bool:
        return key in self.values

    def read(self, key: str) -> Any:
        return self.values.get(key)

    def assign(self, key: str, value: Any) -> None:
        old = self.values[key] if key in self.values else None
        existed = key in self.values
        self.values[key] = value
        if not existed or old != value:
            self.changed[key] = {"before": old if existed else None, "after": value, "existed": existed}

    def apply_effect(self, effect: StateEffect) -> None:
        if effect.polarity == EFFECT_DELETE:
            if effect.value is True:
                self.assign(effect.key, False)
            elif self.exists(effect.key) and self.read(effect.key) == effect.value:
                del self.values[effect.key]
                self.changed[effect.key] = {
                    "before": effect.value,
                    "after": None,
                    "existed": True,
                    "deleted": True,
                }
            else:
                self.assign(effect.key, False)
            return
        if effect.polarity == EFFECT_ADD:
            self.assign(effect.key, effect.value)

    def predicate_status(self, pred: StatePredicate) -> str:
        if not self.exists(pred.key):
            return REQ_UNKNOWN
        holds = predicate_holds(pred, True, self.read(pred.key))
        if holds is True:
            return REQ_SATISFIED
        if holds is False:
            return REQ_UNSATISFIED
        return REQ_UNKNOWN


@dataclass
class SemanticCounterfactualResult:
    hypothesis_id: str
    intervention_type: str
    intervention_applied: bool
    initial_state: Dict[str, Any] = field(default_factory=dict)
    final_state: Dict[str, Any] = field(default_factory=dict)
    changed_state_variables: Dict[str, Any] = field(default_factory=dict)
    affected_behaviors: List[str] = field(default_factory=list)
    counterfactual_root_status: Optional[str] = None
    counterfactual_outcome: str = TAXONOMY_COUNTERFACTUAL_UNKNOWN
    unresolved_requirements: List[Dict[str, Any]] = field(default_factory=list)
    unknown_nodes: List[str] = field(default_factory=list)
    method: str = METHOD_SYMBOLIC_STATE
    evidence_strength: str = STRENGTH_UNSUPPORTED
    limitations: List[str] = field(default_factory=list)
    counterfactual_validation: str = VAL_UNSUPPORTED
    evaluation_mode: str = MODE_CONSERVATIVE
    assumptions: List[str] = field(default_factory=list)
    symbolically_executed: List[str] = field(default_factory=list)
    execution_status: Optional[str] = None
    structural_root_status: Optional[str] = None
    insertion_before: Optional[str] = None
    required_effect: Optional[str] = None
    observed_binding: Dict[str, Any] = field(default_factory=dict)
    counterfactual_binding: Dict[str, Any] = field(default_factory=dict)
    counterfactual_order: Optional[str] = None
    hypothesis_type: Optional[str] = None
    consumed_by_hp: bool = False
    causal_status: str = ACTUAL_CAUSE_UNTESTED
    is_actual_cause: bool = False

    def __post_init__(self) -> None:
        self.causal_status = ACTUAL_CAUSE_UNTESTED
        self.is_actual_cause = False
        self.consumed_by_hp = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "hypothesis_id": self.hypothesis_id,
            "hypothesis_type": self.hypothesis_type,
            "intervention_type": self.intervention_type,
            "intervention_applied": self.intervention_applied,
            "initial_state": dict(self.initial_state),
            "final_state": dict(self.final_state),
            "changed_state_variables": dict(self.changed_state_variables),
            "affected_behaviors": list(self.affected_behaviors),
            "counterfactual_root_status": self.counterfactual_root_status,
            "counterfactual_outcome": self.counterfactual_outcome,
            "unresolved_requirements": list(self.unresolved_requirements),
            "unknown_nodes": list(self.unknown_nodes),
            "method": self.method,
            "evidence_strength": self.evidence_strength,
            "limitations": list(self.limitations),
            "counterfactual_validation": self.counterfactual_validation,
            "evaluation_mode": self.evaluation_mode,
            "assumptions": list(self.assumptions),
            "symbolically_executed": list(self.symbolically_executed),
            "execution_status": self.execution_status,
            "structural_root_status": self.structural_root_status,
            "insertion_before": self.insertion_before,
            "required_effect": self.required_effect,
            "observed_binding": dict(self.observed_binding),
            "counterfactual_binding": dict(self.counterfactual_binding),
            "counterfactual_order": self.counterfactual_order,
            "consumed_by_hp": False,
            "causal_status": ACTUAL_CAUSE_UNTESTED,
            "is_actual_cause": False,
        }


@dataclass
class SemanticCounterfactualAnalysis:
    analysis_available: bool = True
    results: List[SemanticCounterfactualResult] = field(default_factory=list)
    contract_simulation: List[SemanticCounterfactualResult] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)
    consumed_by_hp: bool = False
    note: str = (
        "Semantic counterfactuals are not HP actual causes. "
        "PREVENTS_FAILURE does not imply is_actual_cause."
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "analysis_available": self.analysis_available,
            "results": [r.to_dict() for r in self.results],
            "contract_simulation": [r.to_dict() for r in self.contract_simulation],
            "metrics": dict(self.metrics),
            "consumed_by_hp": False,
            "causal_status": ACTUAL_CAUSE_UNTESTED,
            "note": self.note,
        }


def _taxonomy(root_status: Optional[str], applied: bool, supported: bool) -> str:
    if not supported:
        return TAXONOMY_UNSUPPORTED_INTERVENTION
    if not applied:
        return TAXONOMY_INTERVENTION_NOT_APPLICABLE
    if root_status == SUCCESS:
        return TAXONOMY_MISSION_SUCCESS
    if root_status == FAILURE:
        return TAXONOMY_MISSION_FAILURE
    if root_status == RUNNING:
        return TAXONOMY_COUNTERFACTUAL_RUNNING
    return TAXONOMY_COUNTERFACTUAL_UNKNOWN


def _validation(taxonomy: str, applied: bool, supported: bool) -> str:
    if not supported:
        return VAL_UNSUPPORTED
    if not applied:
        return VAL_INCONCLUSIVE
    if taxonomy == TAXONOMY_MISSION_SUCCESS:
        return VAL_PREVENTS
    if taxonomy == TAXONOMY_MISSION_FAILURE:
        return VAL_DOES_NOT
    return VAL_INCONCLUSIVE


class SemanticCounterfactualEngine:
    """Evaluate Phase-9 hypotheses on a copied symbolic state."""

    def __init__(
        self,
        *,
        tick_records: Sequence[TickRecord],
        structure_map: Mapping[str, FailureNode],
        contracts: Sequence[BehaviorContract],
        state_view: Optional[ExecutionStateView] = None,
        domain_catalogue: Optional[DomainBehaviorCatalogue] = None,
        requirement_graph: Optional[RequirementGraphForest] = None,
        outcome_evaluator: Optional[MissionOutcomeEvaluator] = None,
        root_node_name: Optional[str] = None,
        absent_state_means: str = "UNAVAILABLE",
        max_symbolic_repairs: int = 8,
        max_depth: int = 6,
        max_nodes: int = 150,
    ) -> None:
        self.tick_records = list(tick_records)
        self.structure_map = dict(structure_map)
        self.contracts = list(contracts)
        self.contracts_by_id = {c.behavior_id: c for c in self.contracts}
        self.view = state_view or ExecutionStateView.from_tick_records(self.tick_records)
        self.catalogue = domain_catalogue
        self.forest = requirement_graph
        self.evaluator = outcome_evaluator or default_outcome_evaluator()
        self.root_name = root_node_name or structural_root_name(self.structure_map)
        self.absent_state_means = absent_state_means
        self.max_symbolic_repairs = max_symbolic_repairs
        self.max_depth = max_depth
        self.max_nodes = max_nodes
        self.consumers = ConsumerIndex(self.contracts)
        self._structural = StructuralCounterfactualEngine()
        self._absent_nodes: List[str] = []
        self._graph_children: Dict[str, List[str]] = {}
        if self.forest is not None:
            for edge in self.forest.edges:
                self._graph_children.setdefault(edge.source, []).append(edge.target)

    def evaluate_all(
        self,
        analysis: SemanticHypothesisAnalysis,
        *,
        modes: Optional[Sequence[str]] = None,
    ) -> SemanticCounterfactualAnalysis:
        modes = list(modes or (MODE_CONSERVATIVE, MODE_CONTRACT_SIMULATION))
        out = SemanticCounterfactualAnalysis()
        for hyp in analysis.hypotheses:
            conservative = None
            simulated = None
            for mode in modes:
                result = self.evaluate(hyp, mode=mode)
                if mode == MODE_CONTRACT_SIMULATION:
                    simulated = result
                else:
                    conservative = result
            if conservative is None:
                conservative = simulated
            if conservative is not None:
                out.results.append(conservative)
            if simulated is not None:
                out.contract_simulation.append(simulated)
        out.metrics = self._metrics(out)
        return out

    def evaluate(
        self,
        hypothesis: SemanticFaultHypothesis,
        *,
        mode: str = MODE_CONSERVATIVE,
        freeze_actual: Optional[Mapping[str, Any]] = None,
    ) -> SemanticCounterfactualResult:
        last = self.tick_records[-1] if self.tick_records else None
        initial = copy.deepcopy(dict(last.blackboard_state or {})) if last is not None else {}
        world = CounterfactualWorld.from_mapping(initial)
        result = SemanticCounterfactualResult(
            hypothesis_id=hypothesis.hypothesis_id,
            intervention_type=hypothesis.hypothesis_type,
            intervention_applied=False,
            initial_state=copy.deepcopy(initial),
            evaluation_mode=mode,
            hypothesis_type=hypothesis.hypothesis_type,
            method=METHOD_SYMBOLIC_STATE,
        )
        self._absent_nodes = []
        self._dispatch(hypothesis, world, result)
        if freeze_actual:
            for key, value in freeze_actual.items():
                world.assign(str(key), value)
        if result.intervention_applied:
            self._propagate(hypothesis, world, result, mode)
            if hypothesis.hypothesis_type == HYP_MID_RUN_STATE_LOSS:
                self._temper_mid_run_symbolic(result)
        else:
            self._finalize_unapplied(result, world, hypothesis.hypothesis_type)
        self._absent_nodes = []
        result.causal_status = ACTUAL_CAUSE_UNTESTED
        result.is_actual_cause = False
        result.consumed_by_hp = False
        return result

    def _temper_mid_run_symbolic(self, result: SemanticCounterfactualResult) -> None:
        """Last-tick seed is not a faithful full temporal BEFORE_BEHAVIOR replay.

        Keep PREVENTS if the symbolic model closed; otherwise mark INCONCLUSIVE so
        executable escalation may test the event-anchored intervention (Prompt-6).
        """
        if result.counterfactual_validation in {VAL_PREVENTS, VAL_UNSUPPORTED}:
            return
        result.counterfactual_validation = VAL_INCONCLUSIVE
        result.counterfactual_outcome = TAXONOMY_COUNTERFACTUAL_UNKNOWN
        if "symbolic_last_tick_seed_not_faithful_temporal_full_replay" not in result.limitations:
            result.limitations.append(
                "symbolic_last_tick_seed_not_faithful_temporal_full_replay"
            )

    def evaluate_many(
        self,
        hypotheses: Sequence[SemanticFaultHypothesis],
        *,
        mode: str = MODE_CONSERVATIVE,
        freeze_actual: Optional[Mapping[str, Any]] = None,
    ) -> SemanticCounterfactualResult:
        """Apply several Phase-10 repairs on one world, then propagate once."""
        last = self.tick_records[-1] if self.tick_records else None
        initial = copy.deepcopy(dict(last.blackboard_state or {})) if last is not None else {}
        world = CounterfactualWorld.from_mapping(initial)
        ids = "+".join(h.hypothesis_id for h in hypotheses)
        result = SemanticCounterfactualResult(
            hypothesis_id=ids or "JOINT",
            intervention_type="JOINT_REPAIR",
            intervention_applied=False,
            initial_state=copy.deepcopy(initial),
            evaluation_mode=mode,
            hypothesis_type="JOINT",
            method=METHOD_SYMBOLIC_STATE,
        )
        any_applied = False
        last_hyp = hypotheses[-1] if hypotheses else None
        for hyp in hypotheses:
            tmp = SemanticCounterfactualResult(
                hypothesis_id=hyp.hypothesis_id,
                intervention_type=hyp.hypothesis_type,
                intervention_applied=False,
                initial_state=copy.deepcopy(initial),
                evaluation_mode=mode,
                hypothesis_type=hyp.hypothesis_type,
                method=METHOD_SYMBOLIC_STATE,
            )
            self._dispatch(hyp, world, tmp)
            if tmp.intervention_applied:
                any_applied = True
            result.symbolically_executed.extend(tmp.symbolically_executed)
            result.affected_behaviors.extend(tmp.affected_behaviors)
            result.assumptions.extend(tmp.assumptions)
            result.limitations.extend(tmp.limitations)
            result.unresolved_requirements.extend(tmp.unresolved_requirements)
            result.unknown_nodes.extend(tmp.unknown_nodes)
        result.intervention_applied = any_applied
        if freeze_actual:
            for key, value in freeze_actual.items():
                world.assign(str(key), value)
        if any_applied and last_hyp is not None:
            self._propagate(last_hyp, world, result, mode)
        else:
            self._finalize_unapplied(result, world, "JOINT")
        result.causal_status = ACTUAL_CAUSE_UNTESTED
        result.is_actual_cause = False
        result.consumed_by_hp = False
        return result

    def _finalize_unapplied(
        self,
        result: SemanticCounterfactualResult,
        world: CounterfactualWorld,
        typ: str,
    ) -> None:
        result.final_state = world.snapshot()
        result.changed_state_variables = dict(world.changed)
        if result.method == METHOD_UNSUPPORTED or typ == HYP_UNMODELED:
            result.counterfactual_outcome = TAXONOMY_UNSUPPORTED_INTERVENTION
            result.counterfactual_validation = VAL_UNSUPPORTED
        else:
            result.counterfactual_outcome = TAXONOMY_INTERVENTION_NOT_APPLICABLE
            result.counterfactual_validation = VAL_INCONCLUSIVE

    def _dispatch(
        self,
        hypothesis: SemanticFaultHypothesis,
        world: CounterfactualWorld,
        result: SemanticCounterfactualResult,
    ) -> None:
        typ = hypothesis.hypothesis_type
        if typ == HYP_UNMODELED:
            result.method = METHOD_UNSUPPORTED
            result.counterfactual_outcome = TAXONOMY_UNSUPPORTED_INTERVENTION
            result.counterfactual_validation = VAL_UNSUPPORTED
            result.evidence_strength = STRENGTH_UNSUPPORTED
            result.limitations.append("UNMODELED_CAUSE_has_no_intervention")
            result.final_state = world.snapshot()
            return
        if typ == HYP_UNEXPECTED_STRUCTURE:
            self._remove_node(hypothesis, world, result)
            return
        if typ == HYP_MID_RUN_STATE_LOSS:
            self._ensure_state_before_behavior(hypothesis, world, result)
            return
        if typ == HYP_SUBSTITUTION:
            self._replace_behavior(hypothesis, world, result)
            return
        if typ == HYP_EXECUTION:
            self._exec_failure(hypothesis, world, result)
        elif typ == HYP_EFFECT:
            self._effect_failure(hypothesis, world, result)
        elif typ == HYP_STATE:
            self._state_repair(hypothesis, world, result, INTERVENTION_STATE_REPAIR)
        elif typ == HYP_ENV:
            self._state_repair(hypothesis, world, result, INTERVENTION_ENVIRONMENT_REPAIR)
        elif typ == HYP_MISSING:
            self._missing_behavior(hypothesis, world, result)
        elif typ == HYP_PARAM:
            self._parameter(hypothesis, world, result)
        elif typ == HYP_REACH:
            self._reachability(hypothesis, world, result)
        elif typ == HYP_ORDER:
            self._ordering(hypothesis, world, result)
        else:
            result.method = METHOD_UNSUPPORTED
            result.limitations.append("unknown_hypothesis_type")
            result.counterfactual_outcome = TAXONOMY_UNSUPPORTED_INTERVENTION
            result.counterfactual_validation = VAL_UNSUPPORTED
            result.final_state = world.snapshot()

    def _contract(
        self,
        behavior_ref: Optional[str],
        binding: Optional[Mapping[str, Any]] = None,
    ) -> Optional[BehaviorContract]:
        if not behavior_ref:
            return None
        if binding and self.catalogue is not None:
            entry = self.catalogue.get_behavior(behavior_ref)
            if entry is None:
                tree = self.contracts_by_id.get(behavior_ref)
                schema = None if tree is None else (tree.metadata or {}).get("schema_id") or (
                    tree.metadata or {}
                ).get("predicate")
                if schema:
                    entry = self.catalogue.get_behavior(str(schema))
            if entry is not None:
                return ground_behavior(entry, binding)
        if behavior_ref in self.contracts_by_id:
            contract = self.contracts_by_id[behavior_ref]
            return apply_binding_to_contract(contract, binding) if binding else contract
        if self.catalogue is not None:
            entry = self.catalogue.get_behavior(behavior_ref)
            if entry is not None:
                return ground_behavior(entry, binding or {})
        for contract in self.contracts:
            meta = contract.metadata or {}
            if meta.get("schema_id") == behavior_ref or meta.get("predicate") == behavior_ref:
                return apply_binding_to_contract(contract, binding) if binding else contract
        return None

    def _eval_requires(
        self, contract: BehaviorContract, world: CounterfactualWorld
    ) -> Tuple[str, List[Dict[str, Any]]]:
        rows: List[Dict[str, Any]] = []
        unknown = False
        unsat = False
        for pred in contract.requires:
            status = world.predicate_status(pred)
            if status == REQ_UNKNOWN and self.absent_state_means == "FALSE":
                status = REQ_SATISFIED if predicate_holds(pred, True, False) is True else REQ_UNSATISFIED
            rows.append({"key": pred.key, "status": status})
            if status == REQ_UNKNOWN:
                unknown = True
            elif status == REQ_UNSATISFIED:
                unsat = True
        if unsat:
            return EXEC_NOT_EXECUTABLE, rows
        if unknown:
            return EXEC_UNKNOWN_REQS, rows
        return EXEC_EXECUTABLE, rows

    def _apply_provides(
        self,
        contract: BehaviorContract,
        world: CounterfactualWorld,
        only_keys: Optional[Sequence[str]] = None,
    ) -> None:
        allowed = set(only_keys) if only_keys is not None else None
        for effect in contract.provides:
            if allowed is not None and effect.key not in allowed:
                continue
            world.apply_effect(effect)

    def _exec_failure(
        self,
        hyp: SemanticFaultHypothesis,
        world: CounterfactualWorld,
        result: SemanticCounterfactualResult,
    ) -> None:
        result.intervention_type = INTERVENTION_BEHAVIOR_SUCCESS
        name = hyp.related_behavior or hyp.subject
        contract = self._contract(name)
        if contract is None:
            result.limitations.append("REQUIREMENTS_NOT_SATISFIED")
            result.limitations.append("missing_behavior_contract")
            result.execution_status = EXEC_UNSUPPORTED
            return
        status, rows = self._eval_requires(contract, world)
        result.unresolved_requirements = [r for r in rows if r["status"] != REQ_SATISFIED]
        if status != EXEC_EXECUTABLE:
            result.intervention_applied = False
            result.execution_status = status
            result.limitations.append("REQUIREMENTS_NOT_SATISFIED")
            result.evidence_strength = STRENGTH_UNSUPPORTED
            return
        self._apply_provides(contract, world)
        result.intervention_applied = True
        result.execution_status = EXEC_EXECUTED
        result.symbolically_executed.append(str(name))
        result.affected_behaviors.append(str(name))
        result.evidence_strength = STRENGTH_DIRECT_BEHAVIOR
        result.method = METHOD_SYMBOLIC_STATE

    def _effect_failure(
        self,
        hyp: SemanticFaultHypothesis,
        world: CounterfactualWorld,
        result: SemanticCounterfactualResult,
    ) -> None:
        result.intervention_type = INTERVENTION_EFFECT_REPAIR
        name = hyp.related_behavior or hyp.subject
        contract = self._contract(name)
        missing = list((hyp.evidence or {}).get("missing_effects") or [])
        if contract is None:
            result.limitations.append("missing_behavior_contract")
            return
        if not missing:
            missing = [e.key for e in contract.provides]
        self._apply_provides(contract, world, only_keys=missing)
        result.intervention_applied = True
        result.execution_status = EXEC_EXECUTED
        result.affected_behaviors.append(str(name))
        result.evidence_strength = STRENGTH_DIRECT_EFFECT
        result.method = METHOD_SYMBOLIC_STATE

    def _state_repair(
        self,
        hyp: SemanticFaultHypothesis,
        world: CounterfactualWorld,
        result: SemanticCounterfactualResult,
        intervention_type: str,
    ) -> None:
        result.intervention_type = intervention_type
        pred = self._predicate_from_hyp(hyp)
        if pred is None:
            result.limitations.append("missing_predicate")
            return
        if pred.negated:
            world.assign(pred.key, False if pred.value is True else pred.value)
        else:
            world.assign(pred.key, pred.value)
        result.intervention_applied = True
        result.required_effect = pred.key
        result.evidence_strength = STRENGTH_DIRECT_STATE
        result.method = METHOD_SYMBOLIC_STATE
        result.limitations.append("state_repair_does_not_identify_producer")

    def _ensure_state_before_behavior(
        self,
        hyp: SemanticFaultHypothesis,
        world: CounterfactualWorld,
        result: SemanticCounterfactualResult,
    ) -> None:
        """Restore q at the consumer boundary — not as mission-initial state.

        Tests absence-at-consumption. Does not prevent the TRUE→FALSE transition
        event and does not freeze q afterward.
        """
        result.intervention_type = INTERVENTION_ENSURE_BEFORE_BEHAVIOR
        result.limitations.append("not_state_initialization_repair")
        result.limitations.append("tests_absence_at_consumer_not_transition_prevention")
        result.limitations.append("one_shot_before_behavior_only")
        ev = dict(hyp.evidence or {})
        pred = self._predicate_from_hyp(hyp)
        consumer = ev.get("consumer") or hyp.related_behavior
        if pred is None or not pred.key:
            result.limitations.append("missing_predicate")
            return
        if not consumer:
            result.limitations.append("AMBIGUOUS_CONSUMER")
            return
        if ev.get("transition_explained") is True or ev.get("explaining_behavior"):
            result.limitations.append("known_committed_delete_explains_loss")
            return
        # Desired value = previously established TRUE.
        desired = True if pred.value is None else pred.value
        if pred.negated:
            desired = False if desired is True else desired
        result.counterfactual_binding = {
            "temporal_anchor": "BEFORE_BEHAVIOR",
            "consumer": str(consumer),
            "predicate": pred.key,
            "desired_value": desired,
            "last_true_tick": ev.get("last_true_tick"),
            "first_false_tick": ev.get("first_false_tick"),
            "initial_world_had_q": world.exists(pred.key) and world.read(pred.key),
        }
        # Apply at consumer boundary (symbolic: immediately before evaluating C).
        world.assign(pred.key, desired)
        result.intervention_applied = True
        result.required_effect = pred.key
        result.affected_behaviors.append(str(consumer))
        result.evidence_strength = STRENGTH_DIRECT_STATE
        result.method = METHOD_SYMBOLIC_STATE
        # Attempt to evaluate/execute the consumer contract if available.
        contract = self._contract(str(consumer))
        if contract is None:
            # Precondition-named consumers may not have provides; still applied.
            result.limitations.append("consumer_contract_optional_or_condition")
            return
        status, rows = self._eval_requires(contract, world)
        result.unresolved_requirements = [r for r in rows if r["status"] != REQ_SATISFIED]
        if status == EXEC_EXECUTABLE:
            self._apply_provides(contract, world)
            result.execution_status = EXEC_EXECUTED
            result.symbolically_executed.append(str(consumer))
        else:
            result.execution_status = status

    def _predicate_from_hyp(self, hyp: SemanticFaultHypothesis) -> Optional[StatePredicate]:
        payload = ((hyp.evidence or {}).get("predicate")) or None
        if isinstance(payload, Mapping) and payload.get("key"):
            return StatePredicate.from_dict(payload)
        key = hyp.related_requirement or hyp.subject
        if not key:
            return None
        return StatePredicate(key=str(key), value=True, negated=False)

    def _missing_behavior(
        self,
        hyp: SemanticFaultHypothesis,
        world: CounterfactualWorld,
        result: SemanticCounterfactualResult,
    ) -> None:
        result.intervention_type = INTERVENTION_INSERT_EXECUTE
        schema = hyp.related_behavior or hyp.subject
        binding = dict(hyp.proposed_binding or {})
        consumer = self._consumer_for(hyp.related_requirement)
        result.insertion_before = consumer
        result.required_effect = hyp.related_requirement
        result.counterfactual_binding = dict(binding)
        klass = hyp.evidence_class or (hyp.evidence or {}).get("evidence_class")
        if klass == EVIDENCE_MULTI:
            ok = self._multi_step_branch(hyp, world, result)
            if not ok:
                if "COUNTERFACTUAL_REQUIRES_MULTI_STEP_REPAIR" not in result.limitations:
                    result.limitations.append("COUNTERFACTUAL_REQUIRES_MULTI_STEP_REPAIR")
                result.intervention_applied = False
                result.execution_status = EXEC_NOT_EXECUTABLE
                return
            return
        contract = self._contract(schema, binding)
        if contract is None:
            result.limitations.append("missing_grounded_contract")
            return
        status, rows = self._eval_requires(contract, world)
        result.unresolved_requirements = [r for r in rows if r["status"] != REQ_SATISFIED]
        if status != EXEC_EXECUTABLE:
            result.intervention_applied = False
            result.execution_status = status
            result.limitations.append("REQUIREMENTS_NOT_SATISFIED")
            return
        self._apply_provides(contract, world)
        result.intervention_applied = True
        result.execution_status = EXEC_EXECUTED
        result.symbolically_executed.append(str(schema))
        result.affected_behaviors.append(str(schema))
        result.evidence_strength = STRENGTH_DIRECT_BEHAVIOR
        result.method = METHOD_SYMBOLIC_STRUCTURAL_REPAIR

    def _replace_behavior(
        self,
        hyp: SemanticFaultHypothesis,
        world: CounterfactualWorld,
        result: SemanticCounterfactualResult,
    ) -> None:
        """Symbolic ReplaceBehavior(A,B): install B's grounded contract at A's role.

        Does NOT force BehaviorOutcome(A)=SUCCESS. Applies B's provides when
        requirements are satisfied under the configured mode. Downstream
        UNKNOWN remains UNKNOWN in CONSERVATIVE mode.
        """
        result.intervention_type = INTERVENTION_REPLACE_BEHAVIOR
        ev = hyp.evidence or {}
        existing_a = ev.get("existing_behavior") or hyp.subject
        schema_b = ev.get("candidate_behavior") or hyp.related_behavior
        binding = dict(hyp.proposed_binding or {})
        result.required_effect = hyp.related_requirement
        result.counterfactual_binding = dict(binding)
        result.assumptions.append("REPLACE_BEHAVIOR_NOT_STATUS_FORCING")
        if existing_a:
            result.affected_behaviors.append(str(existing_a))
        if not schema_b:
            result.limitations.append("missing_candidate_behavior_B")
            result.intervention_applied = False
            result.execution_status = EXEC_UNSUPPORTED
            return
        if existing_a and str(existing_a) == str(schema_b):
            result.limitations.append("A_equals_B")
            result.intervention_applied = False
            result.execution_status = EXEC_UNSUPPORTED
            return
        contract = self._contract(str(schema_b), binding)
        if contract is None:
            result.limitations.append("missing_grounded_contract")
            result.intervention_applied = False
            return
        status, rows = self._eval_requires(contract, world)
        result.unresolved_requirements = [r for r in rows if r["status"] != REQ_SATISFIED]
        if status != EXEC_EXECUTABLE:
            result.intervention_applied = False
            result.execution_status = status
            result.limitations.append("REQUIREMENTS_NOT_SATISFIED")
            return
        # Install B's effects only — never SetNodeOutcome(A)=SUCCESS as a substitute.
        self._apply_provides(contract, world)
        result.intervention_applied = True
        result.execution_status = EXEC_EXECUTED
        result.symbolically_executed.append(str(schema_b))
        result.affected_behaviors.append(str(schema_b))
        result.evidence_strength = STRENGTH_DIRECT_BEHAVIOR
        result.method = METHOD_SYMBOLIC_STRUCTURAL_REPAIR
        result.assumptions.append("inferred_not_planted_restore")

    def _remove_node(
        self,
        hyp: SemanticFaultHypothesis,
        world: CounterfactualWorld,
        result: SemanticCounterfactualResult,
    ) -> None:
        """Symbolic RemoveNode(N): N absent from structure (not forced SUCCESS).

        Models NodePresence(N)=FALSE. Does not SetNodeOutcome(N)=SUCCESS and does
        not repair predicate state. Downstream UNKNOWN remains UNKNOWN in
        CONSERVATIVE mode; CONTRACT_SIMULATION may execute grounded contracts.
        """
        result.intervention_type = INTERVENTION_REMOVE_NODE
        ev = hyp.evidence or {}
        target = ev.get("blocker_node") or hyp.subject
        parent_name = ev.get("parent_name")
        child_index = ev.get("child_index")
        result.assumptions.append("REMOVE_NODE_NOT_STATUS_FORCING")
        result.assumptions.append("REMOVE_NODE_STRUCTURAL_ABSENCE")
        result.assumptions.append("inferred_not_planted_restore")
        if not target:
            result.limitations.append("missing_target_node")
            result.intervention_applied = False
            result.execution_status = EXEC_UNSUPPORTED
            return
        node = self.structure_map.get(str(target))
        if node is None:
            result.limitations.append("target_not_in_structure")
            result.intervention_applied = False
            result.execution_status = EXEC_UNSUPPORTED
            return
        if parent_name and node.parent_name and str(node.parent_name) != str(parent_name):
            result.limitations.append("parent_identity_mismatch")
            result.intervention_applied = False
            result.execution_status = EXEC_UNSUPPORTED
            return
        if child_index is not None and node.child_index is not None:
            if int(node.child_index) != int(child_index):
                result.limitations.append("child_index_mismatch")
                result.intervention_applied = False
                result.execution_status = EXEC_UNSUPPORTED
                return
        if node.parent_name is None and (node.depth or 0) == 0:
            result.limitations.append("cannot_remove_root")
            result.intervention_applied = False
            result.execution_status = EXEC_UNSUPPORTED
            return
        siblings = [
            n
            for n in self.structure_map.values()
            if n.parent_name == node.parent_name and n.node_name != node.node_name
        ]
        if not siblings and (node.sibling_count or 0) < 2:
            result.limitations.append("empty_parent_after_removal")
            result.intervention_applied = False
            result.execution_status = EXEC_UNSUPPORTED
            return
        # World must remain actual — structural absence only.
        result.affected_behaviors.append(str(target))
        self._absent_nodes = [str(target)]
        result.intervention_applied = True
        result.execution_status = EXEC_EXECUTED
        result.evidence_strength = STRENGTH_DIRECT_BEHAVIOR
        result.method = METHOD_SYMBOLIC_STRUCTURAL_REPAIR
        result.required_effect = hyp.related_requirement
        # Provenance strings (no SetNodeOutcome SUCCESS).
        result.assumptions.append(f"removed_node:{target}")
        if parent_name:
            result.assumptions.append(f"removed_from_parent:{parent_name}")
        if child_index is not None:
            result.assumptions.append(f"removed_child_index:{child_index}")

    def _multi_step_branch(
        self,
        hyp: SemanticFaultHypothesis,
        world: CounterfactualWorld,
        result: SemanticCounterfactualResult,
    ) -> bool:
        if self.forest is None or not hyp.source_requirement_graph_nodes:
            return False
        used: List[str] = []
        nid = hyp.source_requirement_graph_nodes[0]
        ok = self._exec_graph_node(nid, world, result, depth=0, used=used)
        if ok and used:
            result.intervention_applied = True
            result.execution_status = EXEC_EXECUTED
            result.evidence_strength = STRENGTH_MULTI
            result.method = METHOD_SYMBOLIC_STRUCTURAL_REPAIR
            result.assumptions.append(ASSUMPTION_CONTRACT_SUCCESS)
            return True
        return False

    def _exec_graph_node(
        self,
        nid: str,
        world: CounterfactualWorld,
        result: SemanticCounterfactualResult,
        *,
        depth: int,
        used: List[str],
    ) -> bool:
        if depth > self.max_depth or len(used) >= self.max_symbolic_repairs:
            result.limitations.append("symbolic_repair_bound")
            return False
        if self.forest is None:
            return False
        node = self.forest.nodes.get(nid)
        if node is None:
            return False
        if node.node_type in {NODE_CYCLE, NODE_TRUNCATED} or node.truncated:
            result.limitations.append("CYCLE_OR_TRUNCATED")
            return False
        for cid in self._graph_children.get(nid, []):
            child = self.forest.nodes.get(cid)
            if child is None:
                continue
            if child.node_type in {NODE_BEHAVIOR, NODE_REQUIREMENT}:
                if not self._exec_graph_node(cid, world, result, depth=depth + 1, used=used):
                    return False
        if node.node_type != NODE_BEHAVIOR:
            return True
        if node.unbound_parameters:
            result.limitations.append("PARTIALLY_GROUNDED")
            return False
        schema = node.behavior_schema
        contract = self._contract(schema, node.binding)
        if contract is None:
            return False
        status, rows = self._eval_requires(contract, world)
        if status != EXEC_EXECUTABLE:
            result.unresolved_requirements.extend([r for r in rows if r["status"] != REQ_SATISFIED])
            return False
        self._apply_provides(contract, world)
        used.append(str(schema))
        result.symbolically_executed.append(str(schema))
        result.affected_behaviors.append(str(schema))
        return True

    def _parameter(
        self,
        hyp: SemanticFaultHypothesis,
        world: CounterfactualWorld,
        result: SemanticCounterfactualResult,
    ) -> None:
        result.intervention_type = INTERVENTION_PARAMETER_REBIND
        schema = hyp.related_behavior or hyp.subject
        ev = hyp.evidence or {}
        observed = dict(ev.get("observed_binding") or {})
        alt = dict(ev.get("alternative_binding") or hyp.proposed_binding or {})
        result.observed_binding = observed
        result.counterfactual_binding = alt
        if not alt:
            result.limitations.append("missing_alternative_binding")
            return
        contract = self._contract(schema, alt)
        if contract is None:
            result.limitations.append("missing_grounded_contract")
            return
        status, rows = self._eval_requires(contract, world)
        result.unresolved_requirements = [r for r in rows if r["status"] != REQ_SATISFIED]
        if status != EXEC_EXECUTABLE:
            result.intervention_applied = False
            result.execution_status = status
            result.limitations.append("REQUIREMENTS_NOT_SATISFIED")
            return
        self._apply_provides(contract, world)
        result.intervention_applied = True
        result.execution_status = EXEC_EXECUTED
        result.symbolically_executed.append(str(schema))
        result.affected_behaviors.append(str(schema))
        result.evidence_strength = STRENGTH_DIRECT_BEHAVIOR
        result.method = METHOD_SYMBOLIC_STATE

    def _reachability(
        self,
        hyp: SemanticFaultHypothesis,
        world: CounterfactualWorld,
        result: SemanticCounterfactualResult,
    ) -> None:
        result.intervention_type = INTERVENTION_REACHABILITY
        schema = hyp.related_behavior or hyp.subject
        node_name = self._tree_node_for_schema(schema)
        binding = dict(hyp.proposed_binding or {})
        contract = self._contract(node_name or schema, binding)
        if contract is None:
            result.limitations.append("missing_grounded_contract")
            result.method = METHOD_UNSUPPORTED
            return
        status, rows = self._eval_requires(contract, world)
        result.unresolved_requirements = [r for r in rows if r["status"] != REQ_SATISFIED]
        if status != EXEC_EXECUTABLE:
            result.intervention_applied = False
            result.execution_status = status
            result.limitations.append("REQUIREMENTS_NOT_SATISFIED")
            return
        self._apply_provides(contract, world)
        result.intervention_applied = True
        result.execution_status = EXEC_EXECUTED
        target = node_name or str(schema)
        result.symbolically_executed.append(target)
        result.affected_behaviors.append(target)
        result.insertion_before = self._consumer_for(hyp.related_requirement)
        result.required_effect = hyp.related_requirement
        result.evidence_strength = STRENGTH_DIRECT_BEHAVIOR
        result.method = METHOD_SYMBOLIC_STRUCTURAL_REPAIR
        result.limitations.append("does_not_repair_control_flow_defect")

    def _ordering(
        self,
        hyp: SemanticFaultHypothesis,
        world: CounterfactualWorld,
        result: SemanticCounterfactualResult,
    ) -> None:
        result.intervention_type = INTERVENTION_ORDER
        ev = hyp.evidence or {}
        producer = ev.get("producer") or hyp.related_behavior or hyp.subject
        consumer = ev.get("consumer")
        if not producer or not consumer:
            result.method = METHOD_UNSUPPORTED
            result.limitations.append("AMBIGUOUS_ORDER_REPAIR")
            result.counterfactual_outcome = TAXONOMY_UNSUPPORTED_INTERVENTION
            result.counterfactual_validation = VAL_UNSUPPORTED
            return
        if producer not in self.structure_map or consumer not in self.structure_map:
            result.method = METHOD_UNSUPPORTED
            result.limitations.append("AMBIGUOUS_ORDER_REPAIR")
            result.counterfactual_outcome = TAXONOMY_UNSUPPORTED_INTERVENTION
            result.counterfactual_validation = VAL_UNSUPPORTED
            return
        contract = self._contract(str(producer))
        if contract is None:
            result.limitations.append("missing_behavior_contract")
            return
        status, rows = self._eval_requires(contract, world)
        result.unresolved_requirements = [r for r in rows if r["status"] != REQ_SATISFIED]
        if status != EXEC_EXECUTABLE:
            result.intervention_applied = False
            result.execution_status = status
            result.limitations.append("REQUIREMENTS_NOT_SATISFIED")
            return
        self._apply_provides(contract, world)
        result.intervention_applied = True
        result.counterfactual_order = f"{producer} before {consumer}"
        result.symbolically_executed.append(str(producer))
        result.affected_behaviors.extend([str(producer), str(consumer)])
        result.evidence_strength = STRENGTH_DIRECT_BEHAVIOR
        result.method = METHOD_SYMBOLIC_STRUCTURAL_REPAIR

    def _consumer_for(self, requirement: Optional[str]) -> Optional[str]:
        if not requirement:
            return None
        names = self.consumers.get_consumers(requirement)
        failed: List[str] = []
        for rec in self.tick_records:
            for ev in rec.node_events:
                if ev.status == FAILURE and ev.node_name in names:
                    failed.append(ev.node_name)
        if failed:
            return failed[0]
        return names[0] if names else None

    def _tree_node_for_schema(self, schema: Optional[str]) -> Optional[str]:
        if not schema:
            return None
        if schema in self.structure_map:
            return schema
        for name, contract in self.contracts_by_id.items():
            meta = contract.metadata or {}
            if meta.get("schema_id") == schema or meta.get("predicate") == schema:
                if name in self.structure_map:
                    return name
        return None

    def _first_executable_leaf(self, name: str, struct) -> Optional[str]:
        seen: set = set()

        def walk(nid: str) -> Optional[str]:
            if nid in seen:
                return None
            seen.add(nid)
            node = self.structure_map.get(nid)
            if node is not None and node.node_type in COMPOSITE_NODE_TYPES:
                for child in self._child_names(nid):
                    cst = struct.states.get(child)
                    if cst is None:
                        continue
                    if cst.status in {UNKNOWN, NOT_EXECUTED}:
                        found = walk(child)
                        if found:
                            return found
                return None
            st = struct.states.get(nid)
            if st is not None and st.status in {UNKNOWN, NOT_EXECUTED}:
                return nid
            return None

        return walk(name)

    def _child_names(self, parent: str) -> List[str]:
        kids = [
            (node.child_index, name)
            for name, node in self.structure_map.items()
            if node.parent_name == parent
        ]
        kids.sort()
        return [name for _idx, name in kids]

    def _is_condition(self, name: str) -> bool:
        node = self.structure_map.get(name)
        if node is not None and node.node_type in COMPOSITE_NODE_TYPES:
            return False
        contract = self.contracts_by_id.get(name)
        if contract is None:
            return False
        if node is not None and str(node.node_type).lower() in {"condition", "precondition", "target"}:
            return True
        return bool(contract.requires) and not contract.provides

    def _propagate(
        self,
        hyp: SemanticFaultHypothesis,
        world: CounterfactualWorld,
        result: SemanticCounterfactualResult,
        mode: str,
    ) -> None:
        status_overrides: Dict[str, str] = {}
        for name in result.symbolically_executed:
            if name in self.structure_map and not self._is_condition(name):
                if hyp.hypothesis_type == HYP_EXECUTION or (
                    hyp.hypothesis_type in {HYP_REACH, HYP_ORDER} and name in self.structure_map
                ):
                    status_overrides[name] = SUCCESS
        self._refresh_conditions(world, status_overrides)
        repairs = 0
        struct = None
        absent = list(self._absent_nodes or [])
        while True:
            interventions = [SetNodeOutcome(n, s) for n, s in status_overrides.items()]
            struct = self._structural.evaluate(
                self.tick_records,
                self.structure_map,
                interventions,
                self.root_name,
                absent_nodes=absent,
            )
            if mode != MODE_CONTRACT_SIMULATION or repairs >= self.max_symbolic_repairs:
                break
            self._refresh_conditions(world, status_overrides, states=struct.states)
            # Re-evaluate after promoting newly reachable satisfied conditions.
            interventions = [SetNodeOutcome(n, s) for n, s in status_overrides.items()]
            struct = self._structural.evaluate(
                self.tick_records,
                self.structure_map,
                interventions,
                self.root_name,
                absent_nodes=absent,
            )
            progressed = False
            candidates: List[str] = []
            for name, st in struct.states.items():
                if st.status != UNKNOWN:
                    continue
                leaf = self._first_executable_leaf(name, struct)
                if leaf:
                    candidates.append(leaf)
            for name in candidates:
                if name in status_overrides:
                    continue
                if name in absent:
                    continue
                node = self.structure_map.get(name)
                if node is not None and node.node_type in COMPOSITE_NODE_TYPES:
                    continue
                contract = self._contract(name)
                if contract is None:
                    continue
                exec_status, rows = self._eval_requires(contract, world)
                if exec_status != EXEC_EXECUTABLE:
                    if exec_status == EXEC_UNKNOWN_REQS:
                        result.unresolved_requirements.extend(rows)
                    continue
                if self._is_condition(name):
                    status_overrides[name] = SUCCESS
                    progressed = True
                    # Condition promotions are bookkeeping, not symbolic repairs.
                    break
                self._apply_provides(contract, world)
                result.assumptions.append(ASSUMPTION_CONTRACT_SUCCESS)
                result.symbolically_executed.append(name)
                status_overrides[name] = SUCCESS
                result.affected_behaviors.append(name)
                progressed = True
                repairs += 1
                break
            if not progressed:
                break
        assert struct is not None
        self._refresh_conditions(world, status_overrides, states=struct.states)
        interventions = [SetNodeOutcome(n, s) for n, s in status_overrides.items()]
        struct = self._structural.evaluate(
            self.tick_records,
            self.structure_map,
            interventions,
            self.root_name,
            absent_nodes=absent,
        )
        unknown = [n for n, st in struct.states.items() if st.status == UNKNOWN]
        result.unknown_nodes = unknown
        result.structural_root_status = struct.root_status
        result.counterfactual_root_status = struct.root_status
        result.final_state = world.snapshot()
        result.changed_state_variables = dict(world.changed)
        mission = self.evaluator.evaluate(
            MissionOutcomeInputs(
                tick_records=self.tick_records,
                structure_map=self.structure_map,
                root_node_name=self.root_name,
                execution_state=world.snapshot(),
                explicit_root_status=struct.root_status,
            )
        )
        result.counterfactual_outcome = _taxonomy(
            mission.outcome, True, True
        )
        if unknown and result.counterfactual_outcome == TAXONOMY_MISSION_SUCCESS:
            pass
        if unknown and result.counterfactual_outcome not in {TAXONOMY_MISSION_SUCCESS, TAXONOMY_MISSION_FAILURE}:
            result.counterfactual_outcome = TAXONOMY_COUNTERFACTUAL_UNKNOWN
            result.evidence_strength = STRENGTH_UNKNOWN
            result.limitations.append("UNKNOWN_DOWNSTREAM")
        if mode == MODE_CONTRACT_SIMULATION and any(
            a == ASSUMPTION_CONTRACT_SUCCESS for a in result.assumptions
        ):
            if result.evidence_strength not in {STRENGTH_MULTI, STRENGTH_UNKNOWN}:
                result.evidence_strength = STRENGTH_CONTRACT
        result.counterfactual_validation = _validation(
            result.counterfactual_outcome, True, True
        )
        result.method = METHOD_SYMBOLIC_STRUCTURAL_REPAIR if struct.method == METHOD_STRUCTURAL else result.method
        if result.method == METHOD_SYMBOLIC_STATE and interventions:
            result.method = METHOD_SYMBOLIC_STRUCTURAL_REPAIR

    def _refresh_conditions(
        self,
        world: CounterfactualWorld,
        status_overrides: Dict[str, str],
        states: Optional[Mapping[str, Any]] = None,
    ) -> None:
        """Re-evaluate condition contracts after a state/effect repair.

        Promote a condition to SUCCESS when its requires hold and it is:
        - already in ``status_overrides``, or
        - observed FAILURE on the last tick, or
        - currently a reachable UNKNOWN in the structural CF state.

        Do **not** promote satisfied-but-never-executed (NOT_EXECUTED) leaves on
        completed branches — with path-qualified duplicate names that invents
        SUCCESS interventions and poisons recomputation.
        """
        last = self.tick_records[-1] if self.tick_records else None
        for name, contract in self.contracts_by_id.items():
            if name not in self.structure_map:
                continue
            if not self._is_condition(name):
                continue
            exec_status, _rows = self._eval_requires(contract, world)
            if exec_status != EXEC_EXECUTABLE:
                continue
            if name in status_overrides:
                status_overrides[name] = SUCCESS
                continue
            obs = get_node_status(last, name) if last is not None else None
            if obs == FAILURE:
                status_overrides[name] = SUCCESS
                continue
            if states is not None:
                st = states.get(name)
                if (
                    st is not None
                    and getattr(st, "status", None) == UNKNOWN
                    and getattr(st, "reachable", False)
                ):
                    status_overrides[name] = SUCCESS

    def _metrics(self, analysis: SemanticCounterfactualAnalysis) -> Dict[str, Any]:
        rows = analysis.results
        by_type: Dict[str, int] = {}
        by_val: Dict[str, int] = {}
        for r in rows:
            by_type[r.hypothesis_type or ""] = by_type.get(r.hypothesis_type or "", 0) + 1
            by_val[r.counterfactual_validation] = by_val.get(r.counterfactual_validation, 0) + 1
        return {
            "hypotheses_evaluated": len(rows),
            "hypotheses_supported": sum(1 for r in rows if r.intervention_applied),
            "hypotheses_prevent_failure": sum(1 for r in rows if r.counterfactual_validation == VAL_PREVENTS),
            "hypotheses_do_not_prevent_failure": sum(
                1 for r in rows if r.counterfactual_validation == VAL_DOES_NOT
            ),
            "hypotheses_inconclusive": sum(1 for r in rows if r.counterfactual_validation == VAL_INCONCLUSIVE),
            "hypotheses_unsupported": sum(1 for r in rows if r.counterfactual_validation == VAL_UNSUPPORTED),
            "by_hypothesis_type": by_type,
            "by_validation": by_val,
            "direct_repairs": sum(
                1
                for r in rows
                if r.evidence_strength
                in {STRENGTH_DIRECT_BEHAVIOR, STRENGTH_DIRECT_EFFECT, STRENGTH_DIRECT_STATE}
            ),
            "contract_simulations": sum(
                1 for r in analysis.contract_simulation if r.evidence_strength == STRENGTH_CONTRACT
            ),
            "multi_step_simulations": sum(1 for r in rows if r.evidence_strength == STRENGTH_MULTI),
            "unknown_downstream_count": sum(1 for r in rows if r.unknown_nodes),
            "state_variables_changed": sum(len(r.changed_state_variables) for r in rows),
            "behaviors_symbolically_executed": sum(len(r.symbolically_executed) for r in rows),
        }
