"""Phase-11 semantic actual-cause validation.

Phase-10 PREVENTS_FAILURE means that a modeled repair is sufficient to avoid
the observed failure under the selected symbolic counterfactual mode. Phase-11
ACTUAL_CAUSE additionally requires the actual causal proposition to hold and to
satisfy the configured HP actual-cause and minimality criteria.

This module does not replace MissionExplanation.root_cause or legacy Step-4 HP.

--------------------------------------------------------------------------
HP definition audit (legacy Step-4 vs semantic Phase 11)
--------------------------------------------------------------------------

Legacy ``HalpernPearlTester._test_candidate_hp`` implements a *BTRACE-adapted*
Halpern–Pearl test over FailureNode structural variables:

- AC1: actual mission outcome is FAILURE and the candidate node failed in the
  observed trace.
- AC2 necessity: search contingencies W drawn from *other failure-node
  candidates*, increasing |W|. Empty W is tried first (but-for). Intervention
  is do(candidate=SUCCESS) via the structural counterfactual engine, freezing
  W nodes at their observed statuses. AC2 passes iff the mission outcome
  becomes SUCCESS. UNKNOWN / RUNNING / FAILURE do not pass.
- Contingency generation: all combinations of other HP failure candidates
  (global over Step-4 candidates, not a semantic slice).
- Sufficiency / AC2(b): not implemented (no check that φ remains true under
  all settings of V \\ (X ∪ W)).
- Actual-value freezes: W is frozen at observed node status.
- AC3: constant True (no subset minimality).
- Responsibility: 1 / (1 + |W|) when AC2 passes; else 0.

That is neither original HP (2005) nor full updated HP (2015). It is a
structural but-for + failure-node contingency approximation.

Semantic validation implements a *cleaner formal subset*, explicitly named:

    BTRACE_SEMANTIC_HP_2015_ADAPTED

It is an adaptation of updated-HP *necessity* (AC2(a) style) plus real AC3
minimality, not a claim of the full HP definition:

- AC1: actual mission FAILURE and the lifted proposition X=x is supported by
  the observed trace / tree / state / commit evidence. Weakly inferred
  propositions fail AC1 rather than being forced from the hypothesis label.
- AC2: empty contingency W=∅ first, using the associated Phase-10 repair.
  Necessity holds only if the counterfactual mission outcome is SUCCESS
  (Phase-10 PREVENTS_FAILURE). INCONCLUSIVE / UNKNOWN / RUNNING / FAILURE /
  UNSUPPORTED do not pass. PREVENTS_FAILURE is the input, not a complete HP
  AC2(b) sufficiency certificate.
- If W=∅ succeeds, but_for_cause=true and further W search is skipped.
- If W=∅ does not produce SUCCESS, search W restricted to the semantic causal
  slice (RequirementGraph / CausalGap / same objective / contract
  dependencies), freezing those variables at actual values. Bounded by
  max_contingency_size / max_contingency_tests. Truncation yields
  CAUSALITY_INCONCLUSIVE_SEARCH_LIMIT, not ``not a cause``.
- AC3: a conjunctive candidate is minimal iff no strict subset satisfies AC1
  and AC2. Subsets are tested by increasing size. Multiple minimal sets are
  retained.
- Responsibility: 1 / (1 + |W|) only after is_actual_cause. Same formula as
  Step-4; documented as the selected BTRACE implementation, not a unique HP
  theorem.
- Outcome variables (MissionGoal=FALSE) remain inadmissible for semantic
  causes. Legacy Step-4 target filtering is unchanged.
"""

from __future__ import annotations

import copy
from collections import Counter
from dataclasses import dataclass, field
from itertools import combinations
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from btrace.shared.causal_gap import CausalGapAnalysis
from btrace.shared.counterfactual_state import (
    METHOD_STRUCTURAL,
    METHOD_SYMBOLIC_STATE,
    TAXONOMY_MISSION_SUCCESS,
)
from btrace.shared.data_types import FailureNode, TickRecord
from btrace.shared.requirement_graph import RequirementGraphForest
from btrace.shared.semantic_counterfactual import (
    MODE_CONSERVATIVE,
    MODE_CONTRACT_SIMULATION,
    STRENGTH_CONTRACT,
    STRENGTH_MULTI,
    VAL_DOES_NOT,
    VAL_INCONCLUSIVE,
    VAL_PREVENTS,
    VAL_UNSUPPORTED,
    SemanticCounterfactualAnalysis,
    SemanticCounterfactualEngine,
    SemanticCounterfactualResult,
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
    SemanticHypothesisAnalysis,
)
from btrace.shared.state_model import ROLE_OUTCOME

HP_DEFINITION = "BTRACE_SEMANTIC_HP_2015_ADAPTED"
HP_DEFINITION_NOTE = (
    "Semantic AC2 is updated-HP-style necessity (but-for, empty W first) plus "
    "bounded semantic-slice contingencies. It does not implement original-HP "
    "or updated-HP AC2(b) sufficiency over all remaining variables. Legacy "
    "Step-4 HP remains a separate structural approximation with AC3=True. "
    "Phase-16: when the symbolic counterfactual is INCONCLUSIVE/UNKNOWN and "
    "escalation eligibility holds, executable replay may supply "
    "AC2_EVIDENCE=EXECUTABLE_REPLAY (recorded separately from SYMBOLIC_AC2). "
    "This is not full HP 2015."
)

VAR_BEHAVIOR_OUTCOME = "BEHAVIOR_OUTCOME"
VAR_BEHAVIOR_EFFECT_REALIZATION = "BEHAVIOR_EFFECT_REALIZATION"
VAR_STATE_VALUE = "STATE_VALUE"
VAR_BEHAVIOR_PRESENCE = "BEHAVIOR_PRESENCE"
VAR_NODE_PRESENCE = "NODE_PRESENCE"
VAR_BEHAVIOR_PARAMETER = "BEHAVIOR_PARAMETER"
VAR_BEHAVIOR_REACHABILITY = "BEHAVIOR_REACHABILITY"
VAR_BEHAVIOR_EXECUTED = "BEHAVIOR_EXECUTED"
VAR_BEHAVIOR_ORDER = "BEHAVIOR_ORDER"
VAR_BEHAVIOR_SELECTION = "BEHAVIOR_SELECTION"
VAR_ENVIRONMENT_STATE = "ENVIRONMENT_STATE"

ROLE_UPSTREAM = "UPSTREAM"
ROLE_INTERMEDIATE = "INTERMEDIATE_STATE"
ROLE_PROXIMATE = "PROXIMATE"
ROLE_ENVIRONMENTAL = "ENVIRONMENTAL"
ROLE_STRUCTURAL = "STRUCTURAL"

STATUS_ACTUAL_CAUSE = "ACTUAL_CAUSE"
STATUS_NOT_CAUSE = "NOT_ACTUAL_CAUSE"
STATUS_INCONCLUSIVE = "INCONCLUSIVE"
STATUS_INCONCLUSIVE_SEARCH = "CAUSALITY_INCONCLUSIVE_SEARCH_LIMIT"
STATUS_INELIGIBLE = "INELIGIBLE"
STATUS_UNTESTED = "UNTESTED"

EVIDENCE_STRUCTURAL = "STRUCTURAL_COUNTERFACTUAL"
EVIDENCE_SYMBOLIC = "SYMBOLIC_STATE"
EVIDENCE_CONTRACT = "CONTRACT_SIMULATION"
EVIDENCE_MULTI_STEP = "MULTI_STEP_SIMULATION"
EVIDENCE_EXECUTABLE = "EXECUTABLE_REPLAY"
EVIDENCE_REPLAY_RESOLVED_UNKNOWN = "EXECUTABLE_REPLAY_RESOLVED_UNKNOWN"

OUTCOME_FAILURE = "FAILURE"


@dataclass
class SemanticCausalVariable:
    variable_id: str
    variable_type: str
    subject: Optional[str]
    actual_value: Any
    counterfactual_value: Any
    provenance: List[str] = field(default_factory=list)
    causal_role: Optional[str] = None
    parameter_name: Optional[str] = None
    effect_key: Optional[str] = None
    producer: Optional[str] = None
    consumer: Optional[str] = None
    ac1_supported: bool = False
    ac1_reason: Optional[str] = None
    freeze_key: Optional[str] = None
    freeze_actual: Any = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "variable_id": self.variable_id,
            "variable_type": self.variable_type,
            "subject": self.subject,
            "actual_value": self.actual_value,
            "counterfactual_value": self.counterfactual_value,
            "provenance": list(self.provenance),
            "causal_role": self.causal_role,
            "parameter_name": self.parameter_name,
            "effect_key": self.effect_key,
            "producer": self.producer,
            "consumer": self.consumer,
            "ac1_supported": self.ac1_supported,
            "ac1_reason": self.ac1_reason,
        }


@dataclass
class ContingencyVariable:
    variable_id: str
    freeze_key: str
    actual_value: Any
    relevance: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "variable_id": self.variable_id,
            "freeze_key": self.freeze_key,
            "actual_value": self.actual_value,
            "relevance": self.relevance,
        }


@dataclass
class SemanticActualCauseResult:
    hypothesis_id: str
    hypothesis_type: Optional[str]
    causal_variables: List[SemanticCausalVariable]
    ac1_passed: bool
    ac2_passed: bool
    ac3_passed: bool
    is_actual_cause: bool
    causal_status: str
    contingency: List[ContingencyVariable] = field(default_factory=list)
    but_for_cause: bool = False
    minimal_cause_sets: List[List[str]] = field(default_factory=list)
    minimal_cause_set: List[str] = field(default_factory=list)
    counterfactual_result: Optional[Dict[str, Any]] = None
    responsibility: float = 0.0
    evidence_method: Optional[str] = None
    evaluation_mode: Optional[str] = None
    assumptions: List[str] = field(default_factory=list)
    search_complete: bool = True
    search_truncated: bool = False
    eligibility: str = "UNTESTED"
    ancestry: List[Dict[str, str]] = field(default_factory=list)
    hp_definition: str = HP_DEFINITION
    note: str = (
        "PREVENTS_FAILURE is necessary evidence for semantic causality, "
        "not itself an HP actual-cause result."
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "hypothesis_id": self.hypothesis_id,
            "hypothesis_type": self.hypothesis_type,
            "causal_variables": [v.to_dict() for v in self.causal_variables],
            "ac1_passed": self.ac1_passed,
            "ac2_passed": self.ac2_passed,
            "ac3_passed": self.ac3_passed,
            "is_actual_cause": self.is_actual_cause,
            "causal_status": self.causal_status,
            "contingency": [c.to_dict() for c in self.contingency],
            "but_for_cause": self.but_for_cause,
            "minimal_cause_sets": [list(s) for s in self.minimal_cause_sets],
            "minimal_cause_set": list(self.minimal_cause_set),
            "counterfactual_result": self.counterfactual_result,
            "responsibility": self.responsibility,
            "evidence_method": self.evidence_method,
            "evaluation_mode": self.evaluation_mode,
            "assumptions": list(self.assumptions),
            "search_complete": self.search_complete,
            "search_truncated": self.search_truncated,
            "eligibility": self.eligibility,
            "ancestry": list(self.ancestry),
            "hp_definition": self.hp_definition,
            "note": self.note,
        }


@dataclass
class SemanticActualCauseAnalysis:
    analysis_available: bool = True
    hp_definition: str = HP_DEFINITION
    hp_definition_note: str = HP_DEFINITION_NOTE
    results: List[SemanticActualCauseResult] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)
    consumed_by_hp: bool = False
    note: str = (
        "Semantic actual causes are parallel to legacy Step-4 HP. "
        "They do not replace MissionExplanation.root_cause."
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "analysis_available": self.analysis_available,
            "hp_definition": self.hp_definition,
            "hp_definition_note": self.hp_definition_note,
            "results": [r.to_dict() for r in self.results],
            "metrics": dict(self.metrics),
            "consumed_by_hp": False,
            "note": self.note,
        }


def _last_state(tick_records: Sequence[TickRecord]) -> Dict[str, Any]:
    if not tick_records:
        return {}
    return dict(tick_records[-1].blackboard_state or {})


def _last_status(tick_records: Sequence[TickRecord], name: Optional[str]) -> Optional[str]:
    if not name:
        return None
    for rec in reversed(list(tick_records)):
        for ev in rec.node_events:
            if ev.node_name == name:
                return ev.status
    return None


def _mission_failed(outcome: Optional[str], tick_records: Sequence[TickRecord], root: Optional[str]) -> bool:
    if outcome == OUTCOME_FAILURE:
        return True
    if outcome in {"SUCCESS", "RUNNING", "UNKNOWN", "TIMEOUT"}:
        return False
    if root:
        st = _last_status(tick_records, root)
        return st == OUTCOME_FAILURE
    if not tick_records:
        return False
    return any(ev.status == OUTCOME_FAILURE for ev in tick_records[-1].node_events)


def _holds(state: Mapping[str, Any], key: str, required: Any = True) -> Optional[bool]:
    if key not in state:
        return None
    return state.get(key) == required


def _cf_dict(row: Optional[SemanticCounterfactualResult]) -> Optional[Dict[str, Any]]:
    return None if row is None else row.to_dict()


def _evidence_method(row: Optional[SemanticCounterfactualResult]) -> Optional[str]:
    if row is None:
        return None
    if row.evaluation_mode == MODE_CONTRACT_SIMULATION:
        if row.evidence_strength == STRENGTH_MULTI or len(row.symbolically_executed) > 1:
            return EVIDENCE_MULTI_STEP
        return EVIDENCE_CONTRACT
    if row.method == METHOD_STRUCTURAL or "STRUCTURAL" in str(row.method or ""):
        return EVIDENCE_STRUCTURAL
    if row.method == METHOD_SYMBOLIC_STATE:
        return EVIDENCE_SYMBOLIC
    return row.method


class SemanticCausalLifter:
    """Lift Phase-9 hypotheses to framework-independent causal variables."""

    def __init__(
        self,
        tick_records: Sequence[TickRecord],
        structure_map: Mapping[str, FailureNode],
        *,
        absent_state_means: str = "UNAVAILABLE",
        v2_effect_lift: Optional[bool] = None,
    ) -> None:
        self.tick_records = list(tick_records)
        self.structure_map = dict(structure_map)
        self.state = _last_state(self.tick_records)
        self.absent_state_means = absent_state_means
        self._v2_effect_lift = v2_effect_lift

    def lift(self, hyp: SemanticFaultHypothesis) -> List[SemanticCausalVariable]:
        typ = hyp.hypothesis_type
        if typ == HYP_EXECUTION:
            return [self._execution(hyp)]
        if typ == HYP_EFFECT:
            return self._effects(hyp)
        if typ == HYP_STATE:
            return [self._state(hyp, VAR_STATE_VALUE, ROLE_INTERMEDIATE)]
        if typ == HYP_MID_RUN_STATE_LOSS:
            return [self._mid_run_state(hyp)]
        if typ == HYP_ENV:
            var = self._state(hyp, VAR_ENVIRONMENT_STATE, ROLE_ENVIRONMENTAL)
            var.metadata["causal_role"] = "ENVIRONMENT"
            return [var]
        if typ == HYP_MISSING:
            return [self._presence(hyp)]
        if typ == HYP_UNEXPECTED_STRUCTURE:
            return [self._node_presence(hyp)]
        if typ == HYP_SUBSTITUTION:
            return [self._selection(hyp)]
        if typ == HYP_PARAM:
            return self._parameters(hyp)
        if typ == HYP_REACH:
            return [self._reachability(hyp)]
        if typ == HYP_ORDER:
            return [self._order(hyp)]
        return []

    def _execution(self, hyp: SemanticFaultHypothesis) -> SemanticCausalVariable:
        name = hyp.related_behavior or hyp.subject
        observed = _last_status(self.tick_records, name)
        supported = observed == OUTCOME_FAILURE
        return SemanticCausalVariable(
            variable_id=f"BehaviorOutcome({name})",
            variable_type=VAR_BEHAVIOR_OUTCOME,
            subject=name,
            actual_value=observed,
            counterfactual_value="SUCCESS",
            provenance=["TRACE", "PHASE10_BEHAVIOR_SUCCESS"],
            causal_role=ROLE_PROXIMATE,
            ac1_supported=supported,
            ac1_reason=None if supported else "actual_outcome_not_FAILURE",
            freeze_key=None,
        )

    def _effects(self, hyp: SemanticFaultHypothesis) -> List[SemanticCausalVariable]:
        from btrace.shared.dependency_tracing_mode import is_dependency_tracing_v2_active

        name = hyp.related_behavior or hyp.subject
        out: List[SemanticCausalVariable] = []
        use_v2_lift = (
            self._v2_effect_lift
            if self._v2_effect_lift is not None
            else is_dependency_tracing_v2_active()
        )
        if use_v2_lift:
            from btrace.shared.effect_causal_lift import lift_effect_variables

            lifted = lift_effect_variables(
                hyp,
                state=self.state,
                tick_records=self.tick_records,
                absent_state_means=self.absent_state_means,
            )
            for row in lifted:
                out.append(
                    SemanticCausalVariable(
                        variable_id=row["variable_id"],
                        variable_type=row["variable_type"],
                        subject=row["subject"],
                        actual_value=row["actual_value"],
                        counterfactual_value=row["counterfactual_value"],
                        provenance=list(row.get("provenance") or []),
                        causal_role=row.get("causal_role"),
                        effect_key=row.get("effect_key"),
                        ac1_supported=bool(row.get("ac1_supported")),
                        ac1_reason=row.get("ac1_reason"),
                        freeze_key=row.get("freeze_key"),
                        freeze_actual=row.get("freeze_actual"),
                    )
                )
            if out:
                return out
        # Legacy OFF path: iterate missing_effects only (pre-Phase 9.5 semantics).
        missing = list((hyp.evidence or {}).get("missing_effects") or [])
        commit = (hyp.evidence or {}).get("commit_observed")
        for key in missing:
            holds = _holds(self.state, key, True)
            if holds is True:
                continue
            supported = holds is False
            reason = None
            if holds is None:
                supported = bool(commit)
                reason = None if supported else "effect_state_unobserved"
            out.append(
                SemanticCausalVariable(
                    variable_id=f"EffectRealized({name},{key})",
                    variable_type=VAR_BEHAVIOR_EFFECT_REALIZATION,
                    subject=name,
                    actual_value=False,
                    counterfactual_value=True,
                    provenance=["TRACE", "COMMIT" if commit else "DECLARED", "PHASE10_EFFECT_REPAIR"],
                    causal_role=ROLE_PROXIMATE,
                    effect_key=key,
                    ac1_supported=supported,
                    ac1_reason=reason,
                    freeze_key=key,
                    freeze_actual=self.state.get(key, False),
                )
            )
        return out

    def _state(self, hyp: SemanticFaultHypothesis, vtype: str, role: str) -> SemanticCausalVariable:
        pred = (hyp.evidence or {}).get("predicate") or {}
        key = str(pred.get("key") or hyp.related_requirement or hyp.subject or "")
        required = pred.get("value", True)
        if pred.get("negated"):
            required = False if required is True else required
        observed = self.state.get(key)
        exists = key in self.state
        if not exists and self.absent_state_means == "FALSE":
            observed = False
            exists = True
        supported = exists and observed != required
        reason = None if supported else ("state_unobserved" if not exists else "actual_already_required")
        return SemanticCausalVariable(
            variable_id=f"{'EnvironmentState' if vtype == VAR_ENVIRONMENT_STATE else 'State'}({key})",
            variable_type=vtype,
            subject=key,
            actual_value=observed if exists else None,
            counterfactual_value=required,
            provenance=["OBSERVED_STATE", "PHASE10_STATE_REPAIR"],
            causal_role=role,
            ac1_supported=supported,
            ac1_reason=reason,
            freeze_key=key,
            freeze_actual=observed if exists else False,
            metadata={"state_role": (hyp.evidence or {}).get("state_role")},
        )

    def _mid_run_state(self, hyp: SemanticFaultHypothesis) -> SemanticCausalVariable:
        """RequiredStateAtConsumer(q,C)=FALSE with transition provenance retained.

        AC1: prior true, later false in loss interval, mission failure context.
        Does not claim a named mechanism failed.
        """
        ev = hyp.evidence or {}
        pred = ev.get("predicate") or {}
        key = str(pred.get("key") or hyp.related_requirement or hyp.subject or "")
        consumer = ev.get("consumer") or hyp.related_behavior
        lt = ev.get("last_true_tick")
        ff = ev.get("first_false_tick")
        prior_ok = lt is not None and self._tick_true(key, int(lt))
        lost_ok = ff is not None and self._tick_false_or_absent(key, int(ff))
        supported = bool(key and prior_ok and lost_ok)
        reason = None
        if not key:
            reason = "missing_predicate"
        elif not prior_ok:
            reason = "prior_true_not_observed"
        elif not lost_ok:
            reason = "later_false_not_observed"
        return SemanticCausalVariable(
            variable_id=f"RequiredStateAtConsumer({key},{consumer})",
            variable_type=VAR_STATE_VALUE,
            subject=key,
            actual_value=False,
            counterfactual_value=True,
            provenance=[
                "OBSERVED_STATE",
                "MID_RUN_STATE_LOSS",
                "ENSURE_STATE_BEFORE_BEHAVIOR",
            ],
            causal_role=ROLE_INTERMEDIATE,
            ac1_supported=supported,
            ac1_reason=reason,
            freeze_key=key,
            freeze_actual=False,
            metadata={
                "state_role": ev.get("state_role"),
                "temporal_subtype": "MID_RUN_STATE",
                "consumer": consumer,
                "last_true_tick": lt,
                "first_false_tick": ff,
                "prior_source": ev.get("prior_source"),
                "transition_source": ev.get("transition_source") or "UNKNOWN",
                "state_transition_proposition": (
                    f"StateTransition({key},TRUE,FALSE,({lt},{ff}])=OCCURRED"
                ),
                "intervention_aligned_proposition": (
                    f"RequiredStateAtConsumer({key},{consumer})=FALSE"
                ),
            },
        )

    def _tick_true(self, key: str, tick: int) -> bool:
        for rec in self.tick_records:
            if int(rec.tick) != int(tick):
                continue
            bb = rec.blackboard_state or {}
            return key in bb and bb.get(key) is True
        return False

    def _tick_false_or_absent(self, key: str, tick: int) -> bool:
        for rec in self.tick_records:
            if int(rec.tick) != int(tick):
                continue
            bb = rec.blackboard_state or {}
            if key not in bb:
                return True
            return bb.get(key) is False
        return False

    def _presence(self, hyp: SemanticFaultHypothesis) -> SemanticCausalVariable:
        name = hyp.related_behavior or hyp.subject
        ev = hyp.evidence or {}
        in_tree = bool(ev.get("in_current_tree"))
        membership = ev.get("tree_membership")
        executed = ev.get("executed_in_trace")
        if executed is None:
            executed = _last_status(self.tick_records, name) is not None
        present = in_tree or (name in self.structure_map and membership != "DOMAIN_ONLY")
        supported = (not present) or membership == "DOMAIN_ONLY" or ev.get("in_current_tree") is False
        return SemanticCausalVariable(
            variable_id=f"Present({name})",
            variable_type=VAR_BEHAVIOR_PRESENCE,
            subject=name,
            actual_value=False,
            counterfactual_value=True,
            provenance=["REQUIREMENT_GRAPH", "PHASE10_INSERT_AND_EXECUTE"],
            causal_role=ROLE_UPSTREAM,
            ac1_supported=bool(supported) and executed is not True,
            ac1_reason=None if (supported and executed is not True) else "behavior_present_or_executed",
        )

    def _node_presence(self, hyp: SemanticFaultHypothesis) -> SemanticCausalVariable:
        """Actual: NodePresence(N)=TRUE. Counterfactual: do(NodePresence(N)=FALSE).

        Distinct from ConditionOutcome(N)=FAILURE and from State(p)=FALSE.
        AC1: N present, reached/failed, and blocked path evidence exists.
        """
        from btrace.shared.structural_constraint import node_failed

        ev = hyp.evidence or {}
        name = ev.get("blocker_node") or hyp.subject
        present = bool(name) and (
            name in self.structure_map or ev.get("blocker_node") is not None
        )
        failed = bool(name) and node_failed(self.tick_records, str(name))
        if not failed and name and self.tick_records:
            from btrace.shared.status_lookup import get_node_status

            failed = get_node_status(self.tick_records[-1], str(name)) == "FAILURE"
        blocked = bool(ev.get("blocked_actions") or hyp.related_behavior)
        supported = bool(present and failed and blocked)
        reason = None
        if not present:
            reason = "node_not_present_in_structure"
        elif not failed:
            reason = "node_not_failed_in_trace"
        elif not blocked:
            reason = "blocked_path_missing"
        return SemanticCausalVariable(
            variable_id=f"NodePresence({name})",
            variable_type=VAR_NODE_PRESENCE,
            subject=str(name) if name else None,
            actual_value=True,
            counterfactual_value=False,
            provenance=[
                "STRUCTURE",
                "TRACE",
                "UNEXPECTED_STRUCTURE",
                "PHASE10_REMOVE_NODE",
            ],
            causal_role=ROLE_STRUCTURAL,
            ac1_supported=supported,
            ac1_reason=reason,
            metadata={
                "parent_name": ev.get("parent_name"),
                "child_index": ev.get("child_index"),
                "parent_type": ev.get("parent_type"),
                "blocker_predicate": ev.get("checked_predicate") or hyp.related_requirement,
                "blocked_path": ev.get("blocked_path") or hyp.related_behavior,
                "justification_status": ev.get("justification_status"),
                "node_absent_counterfactual": True,
                "not_condition_outcome": True,
                "not_state_predicate": True,
            },
        )

    def _selection(self, hyp: SemanticFaultHypothesis) -> SemanticCausalVariable:
        """Actual world: role/node contains A. Counterfactual: ReplaceBehavior(A,B).

        Does not claim A is wrong as an AC1 fact — only that A occupies the role.
        """
        ev = hyp.evidence or {}
        existing = ev.get("existing_behavior") or hyp.subject
        candidate = ev.get("candidate_behavior") or hyp.related_behavior
        executed = ev.get("existing_executed")
        if executed is None and existing:
            executed = _last_status(self.tick_records, str(existing)) is not None
            if executed is False and existing in self.structure_map:
                # Structure presence without a tick still supports role occupancy.
                executed = None
        in_tree = bool(existing) and (
            existing in self.structure_map
            or any(existing in name for name in self.structure_map)
        )
        occupies = bool(existing) and (executed is True or in_tree or ev.get("existing_executed") is True)
        distinct = bool(existing and candidate and str(existing) != str(candidate))
        supported = bool(occupies and distinct)
        reason = None
        if not occupies:
            reason = "existing_A_not_shown_occupying_role"
        elif not distinct:
            reason = "A_equals_B_or_incomplete"
        return SemanticCausalVariable(
            variable_id=f"BehaviorSelection({existing})",
            variable_type=VAR_BEHAVIOR_SELECTION,
            subject=str(existing) if existing else None,
            actual_value=existing,
            counterfactual_value=candidate,
            provenance=["TRACE", "STRUCTURE", "BEHAVIOR_SUBSTITUTION", "PHASE10_REPLACE_BEHAVIOR"],
            causal_role=ROLE_STRUCTURAL,
            ac1_supported=supported,
            ac1_reason=reason,
            metadata={
                "existing_behavior": existing,
                "candidate_behavior": candidate,
                "required_predicate": hyp.related_requirement or ev.get("required_predicate"),
                "consumer": ev.get("consumer"),
                "role_evidence": ev.get("role_evidence"),
            },
        )

    def _parameters(self, hyp: SemanticFaultHypothesis) -> List[SemanticCausalVariable]:
        name = hyp.related_behavior or hyp.subject
        ev = hyp.evidence or {}
        observed = dict(ev.get("observed_binding") or {})
        alt = dict(ev.get("alternative_binding") or hyp.proposed_binding or {})
        keys = list(ev.get("mismatched_parameters") or [])
        if not keys:
            keys = [k for k in alt if observed.get(k) != alt.get(k)]
        out: List[SemanticCausalVariable] = []
        for param in keys:
            actual = observed.get(param)
            required = alt.get(param)
            supported = actual != required and (param in observed or param in alt)
            out.append(
                SemanticCausalVariable(
                    variable_id=f"Parameter({name},{param})",
                    variable_type=VAR_BEHAVIOR_PARAMETER,
                    subject=name,
                    actual_value=actual,
                    counterfactual_value=required,
                    provenance=["TRACE", "UNIFICATION", "PHASE10_PARAMETER_REBIND"],
                    causal_role=ROLE_UPSTREAM,
                    parameter_name=param,
                    ac1_supported=supported,
                    ac1_reason=None if supported else "parameter_not_observed_mismatch",
                    metadata={"observed_binding": observed, "alternative_binding": alt},
                )
            )
        return out

    def _reachability(self, hyp: SemanticFaultHypothesis) -> SemanticCausalVariable:
        name = hyp.related_behavior or hyp.subject
        ev = hyp.evidence or {}
        executed = ev.get("executed")
        if executed is None:
            executed = _last_status(self.tick_records, name) is not None
        structural_unknown = ev.get("note") == "not_deciding_unreachability_mechanism" or ev.get(
            "structural_reachability"
        ) in {None, "UNKNOWN"}
        if structural_unknown or executed is False:
            return SemanticCausalVariable(
                variable_id=f"Executed({name})",
                variable_type=VAR_BEHAVIOR_EXECUTED,
                subject=name,
                actual_value=False,
                counterfactual_value=True,
                provenance=["TRACE", "PHASE10_REACHABILITY_REPAIR"],
                causal_role=ROLE_STRUCTURAL,
                ac1_supported=executed is False,
                ac1_reason=None if executed is False else "execution_not_shown_false",
                metadata={"weaker_than_reachability": True},
            )
        return SemanticCausalVariable(
            variable_id=f"Reachable({name})",
            variable_type=VAR_BEHAVIOR_REACHABILITY,
            subject=name,
            actual_value=False,
            counterfactual_value=True,
            provenance=["TRACE", "PHASE10_REACHABILITY_REPAIR"],
            causal_role=ROLE_STRUCTURAL,
            ac1_supported=False,
            ac1_reason="structural_reachability_unknown",
        )

    def _order(self, hyp: SemanticFaultHypothesis) -> SemanticCausalVariable:
        ev = hyp.evidence or {}
        producer = ev.get("behavior_a") or ev.get("producer") or hyp.related_behavior
        consumer = ev.get("behavior_b") or ev.get("consumer")
        p_tick = ev.get("producer_first_tick")
        c_tick = ev.get("consumer_tick")
        if ev.get("localization") == "structural_sequence_ordering":
            # Observed structural order violates required producer-before-consumer (or
            # consumer-before-deleter). AC1 on the order variable is supported; AC2
            # remains unsupported without an executable reorder intervention.
            return SemanticCausalVariable(
                variable_id=f"RelativeOrder({producer},{consumer})",
                variable_type=VAR_BEHAVIOR_ORDER,
                subject=str(producer),
                actual_value=ev.get("observed_relative_order"),
                counterfactual_value=ev.get("required_relative_order"),
                provenance=["TRACE", "DECLARED", "STRUCTURE", "PHASE10_ORDER_REPAIR"],
                causal_role=ROLE_STRUCTURAL,
                producer=None if producer is None else str(producer),
                consumer=None if consumer is None else str(consumer),
                ac1_supported=True,
                ac1_reason=None,
                metadata={
                    "dependency_predicate": ev.get("dependency_predicate"),
                    "dependency_type": ev.get("dependency_type"),
                    "no_reference_tree": True,
                    "intervention_supported": False,
                },
            )
        explicit = producer and consumer and p_tick is not None and c_tick is not None
        before = None if not explicit else bool(p_tick < c_tick)
        supported = explicit and before is False
        return SemanticCausalVariable(
            variable_id=f"Before({producer},{consumer})",
            variable_type=VAR_BEHAVIOR_ORDER,
            subject=str(producer),
            actual_value=before,
            counterfactual_value=True,
            provenance=["TRACE", "PHASE10_ORDER_REPAIR"],
            causal_role=ROLE_STRUCTURAL,
            producer=None if producer is None else str(producer),
            consumer=None if consumer is None else str(consumer),
            ac1_supported=bool(supported),
            ac1_reason=None if supported else "order_evidence_missing_or_already_before",
        )


class SemanticActualCauseAnalyzer:
    def __init__(
        self,
        tick_records: Sequence[TickRecord],
        structure_map: Mapping[str, FailureNode],
        engine: SemanticCounterfactualEngine,
        *,
        requirement_graph: Optional[RequirementGraphForest] = None,
        gap_analysis: Optional[CausalGapAnalysis] = None,
        mission_outcome: Optional[str] = None,
        root_node_name: Optional[str] = None,
        max_contingency_size: int = 2,
        max_contingency_tests: int = 32,
        max_conjunction_size: int = 2,
        absent_state_means: str = "UNAVAILABLE",
    ) -> None:
        self.tick_records = list(tick_records)
        self.structure_map = dict(structure_map)
        self.engine = engine
        self.requirement_graph = requirement_graph
        self.gap_analysis = gap_analysis
        self.mission_outcome = mission_outcome
        self.root_node_name = root_node_name
        self.max_contingency_size = max_contingency_size
        self.max_contingency_tests = max_contingency_tests
        self.max_conjunction_size = max_conjunction_size
        self.lifter = SemanticCausalLifter(
            tick_records, structure_map, absent_state_means=absent_state_means
        )

    def analyze(
        self,
        hypotheses: SemanticHypothesisAnalysis,
        counterfactuals: SemanticCounterfactualAnalysis,
    ) -> SemanticActualCauseAnalysis:
        mission_fail = _mission_failed(self.mission_outcome, self.tick_records, self.root_node_name)
        by_id_cons = {r.hypothesis_id: r for r in counterfactuals.results}
        by_id_sim = {r.hypothesis_id: r for r in counterfactuals.contract_simulation}
        lifted: Dict[str, List[SemanticCausalVariable]] = {}
        for hyp in hypotheses.hypotheses:
            lifted[hyp.hypothesis_id] = self.lifter.lift(hyp)

        results: List[SemanticActualCauseResult] = []
        for hyp in hypotheses.hypotheses:
            cons = by_id_cons.get(hyp.hypothesis_id)
            sim = by_id_sim.get(hyp.hypothesis_id)
            primary, reduced = self._validate_one(
                hyp, lifted[hyp.hypothesis_id], cons, sim, mission_fail
            )
            results.append(primary)
            results.extend(reduced)

        self._annotate_ancestry(hypotheses.hypotheses, results)
        extra = self._cross_hypothesis_conjunctions(hypotheses.hypotheses, results, by_id_cons, by_id_sim)
        results.extend(extra)
        out = SemanticActualCauseAnalysis(results=results)
        out.metrics = self._metrics(results, hypotheses)
        return out

    def _pick_cf(
        self,
        cons: Optional[SemanticCounterfactualResult],
        sim: Optional[SemanticCounterfactualResult],
    ) -> Tuple[Optional[SemanticCounterfactualResult], str]:
        if cons is not None and cons.counterfactual_validation == VAL_PREVENTS:
            return cons, "eligible"
        if sim is not None and sim.counterfactual_validation == VAL_PREVENTS:
            return sim, "eligible"
        if cons is not None and cons.counterfactual_validation == VAL_DOES_NOT:
            return cons, "not_eligible_does_not_prevent"
        if sim is not None and sim.counterfactual_validation == VAL_DOES_NOT:
            return sim, "not_eligible_does_not_prevent"
        if cons is not None and cons.counterfactual_validation == VAL_UNSUPPORTED:
            return cons, "not_eligible_unsupported"
        if sim is not None and sim.counterfactual_validation == VAL_UNSUPPORTED:
            return sim, "not_eligible_unsupported"
        picked = sim if sim is not None else cons
        return picked, "search_inconclusive"

    def _validate_one(
        self,
        hyp: SemanticFaultHypothesis,
        variables: List[SemanticCausalVariable],
        cons: Optional[SemanticCounterfactualResult],
        sim: Optional[SemanticCounterfactualResult],
        mission_fail: bool,
        *,
        skip_cross: bool = False,
    ) -> Tuple[SemanticActualCauseResult, List[SemanticActualCauseResult]]:
        picked, eligibility = self._pick_cf(cons, sim)
        role_out = ((hyp.evidence or {}).get("semantic_role") == ROLE_OUTCOME)
        if hyp.hypothesis_type == HYP_UNMODELED or role_out:
            eligibility = "not_eligible_inadmissible"

        ac1_vars = bool(variables) and all(v.ac1_supported for v in variables)
        ac1 = bool(mission_fail and ac1_vars)
        # Derivative STATE/MID_RUN symptoms explained by structural ordering must not
        # become confident actual causes (prevents wrong attribution of downstream state).
        if hyp.hypothesis_type in {HYP_STATE, HYP_MID_RUN_STATE_LOSS} and (
            hyp.evidence or {}
        ).get("derivative_of_ordering"):
            return (
                SemanticActualCauseResult(
                    hypothesis_id=hyp.hypothesis_id,
                    hypothesis_type=hyp.hypothesis_type,
                    causal_variables=variables,
                    ac1_passed=ac1,
                    ac2_passed=False,
                    ac3_passed=False,
                    is_actual_cause=False,
                    causal_status=STATUS_NOT_CAUSE,
                    counterfactual_result=_cf_dict(picked) if picked is not None else None,
                    eligibility="not_eligible_derivative_of_ordering",
                    evidence_method=_evidence_method(picked) if picked is not None else None,
                    evaluation_mode=None if picked is None else picked.evaluation_mode,
                    assumptions=[] if picked is None else list(picked.assumptions),
                    search_complete=True,
                ),
                [],
            )
        if hyp.hypothesis_type == HYP_ORDER and picked is not None:
            if picked.counterfactual_validation in {VAL_UNSUPPORTED, VAL_INCONCLUSIVE}:
                return (
                    SemanticActualCauseResult(
                        hypothesis_id=hyp.hypothesis_id,
                        hypothesis_type=hyp.hypothesis_type,
                        causal_variables=variables,
                        ac1_passed=ac1,
                        ac2_passed=False,
                        ac3_passed=False,
                        is_actual_cause=False,
                        causal_status=STATUS_INCONCLUSIVE,
                        counterfactual_result=_cf_dict(picked),
                        eligibility=eligibility,
                        evidence_method=_evidence_method(picked),
                        evaluation_mode=None if picked is None else picked.evaluation_mode,
                        assumptions=[] if picked is None else list(picked.assumptions),
                        search_complete=True,
                    ),
                    [],
                )

        if eligibility not in {"eligible", "search_inconclusive"}:
            status = STATUS_INELIGIBLE
            if eligibility == "not_eligible_does_not_prevent":
                status = STATUS_NOT_CAUSE
            elif eligibility in {"not_eligible_inconclusive", "not_eligible_unsupported"}:
                status = STATUS_INCONCLUSIVE
            return (
                SemanticActualCauseResult(
                    hypothesis_id=hyp.hypothesis_id,
                    hypothesis_type=hyp.hypothesis_type,
                    causal_variables=variables,
                    ac1_passed=ac1,
                    ac2_passed=False,
                    ac3_passed=False,
                    is_actual_cause=False,
                    causal_status=status,
                    counterfactual_result=_cf_dict(picked),
                    eligibility=eligibility,
                    evidence_method=_evidence_method(picked),
                    evaluation_mode=None if picked is None else picked.evaluation_mode,
                    assumptions=[] if picked is None else list(picked.assumptions),
                    search_complete=True,
                ),
                [],
            )

        mode = picked.evaluation_mode if picked is not None else MODE_CONSERVATIVE
        ac2, but_for, contingency, search_complete, truncated = self._ac2(
            hyp, picked, variables, mode
        )
        if truncated and not ac2:
            return (
                SemanticActualCauseResult(
                    hypothesis_id=hyp.hypothesis_id,
                    hypothesis_type=hyp.hypothesis_type,
                    causal_variables=variables,
                    ac1_passed=ac1,
                    ac2_passed=False,
                    ac3_passed=False,
                    is_actual_cause=False,
                    causal_status=STATUS_INCONCLUSIVE_SEARCH,
                    but_for_cause=but_for,
                    contingency=contingency,
                    counterfactual_result=_cf_dict(picked),
                    eligibility=eligibility,
                    evidence_method=_evidence_method(picked),
                    evaluation_mode=mode,
                    assumptions=[] if picked is None else list(picked.assumptions),
                    search_complete=False,
                    search_truncated=True,
                ),
                [],
            )

        if not ac2 and eligibility == "search_inconclusive":
            return (
                SemanticActualCauseResult(
                    hypothesis_id=hyp.hypothesis_id,
                    hypothesis_type=hyp.hypothesis_type,
                    causal_variables=variables,
                    ac1_passed=ac1,
                    ac2_passed=False,
                    ac3_passed=False,
                    is_actual_cause=False,
                    causal_status=STATUS_INCONCLUSIVE,
                    but_for_cause=but_for,
                    contingency=contingency,
                    counterfactual_result=_cf_dict(picked),
                    eligibility=eligibility,
                    evidence_method=_evidence_method(picked),
                    evaluation_mode=mode,
                    assumptions=[] if picked is None else list(picked.assumptions),
                    search_complete=search_complete,
                    search_truncated=truncated,
                ),
                [],
            )

        ac3 = False
        minimal_sets: List[List[str]] = []
        if ac1 and ac2:
            ac3, minimal_sets = self._ac3(hyp, variables, mode)
        ids = [v.variable_id for v in variables]
        is_cause = bool(ac1 and ac2 and ac3)
        status = STATUS_ACTUAL_CAUSE if is_cause else STATUS_NOT_CAUSE
        resp = 1.0 / (1.0 + len(contingency)) if is_cause else 0.0
        chosen = minimal_sets[0] if minimal_sets else (ids if is_cause else [])
        primary = SemanticActualCauseResult(
            hypothesis_id=hyp.hypothesis_id,
            hypothesis_type=hyp.hypothesis_type,
            causal_variables=variables,
            ac1_passed=ac1,
            ac2_passed=ac2,
            ac3_passed=ac3,
            is_actual_cause=is_cause,
            causal_status=status,
            contingency=contingency,
            but_for_cause=but_for,
            minimal_cause_sets=minimal_sets,
            minimal_cause_set=chosen,
            counterfactual_result=_cf_dict(picked),
            responsibility=resp,
            evidence_method=_evidence_method(picked),
            evaluation_mode=mode,
            assumptions=[] if picked is None else list(picked.assumptions),
            search_complete=search_complete,
            search_truncated=truncated,
            eligibility=eligibility,
        )
        reduced: List[SemanticActualCauseResult] = []
        if ac1 and ac2 and not ac3:
            for mset in minimal_sets:
                keep = set(mset)
                rvars = [v for v in variables if v.variable_id in keep]
                reduced.append(
                    SemanticActualCauseResult(
                        hypothesis_id=f"{hyp.hypothesis_id}#minimal",
                        hypothesis_type=hyp.hypothesis_type,
                        causal_variables=rvars,
                        ac1_passed=True,
                        ac2_passed=True,
                        ac3_passed=True,
                        is_actual_cause=True,
                        causal_status=STATUS_ACTUAL_CAUSE,
                        contingency=contingency,
                        but_for_cause=but_for,
                        minimal_cause_sets=[list(mset)],
                        minimal_cause_set=list(mset),
                        counterfactual_result=_cf_dict(picked),
                        responsibility=1.0 / (1.0 + len(contingency)),
                        evidence_method=_evidence_method(picked),
                        evaluation_mode=mode,
                        assumptions=[] if picked is None else list(picked.assumptions),
                        search_complete=search_complete,
                        eligibility="eligible_minimal_subset",
                    )
                )
        return primary, reduced

    def _prevents(self, row: Optional[SemanticCounterfactualResult]) -> bool:
        if row is None:
            return False
        if row.counterfactual_validation == VAL_PREVENTS:
            return True
        return row.counterfactual_outcome == TAXONOMY_MISSION_SUCCESS

    def _ac2(
        self,
        hyp: SemanticFaultHypothesis,
        picked: SemanticCounterfactualResult,
        variables: Sequence[SemanticCausalVariable],
        mode: str,
    ) -> Tuple[bool, bool, List[ContingencyVariable], bool, bool]:
        tests = 0
        if self._prevents(picked):
            return True, True, [], True, False
        tests += 1
        slice_w = self._slice_contingencies(hyp, variables)
        max_size = min(self.max_contingency_size, len(slice_w))
        for size in range(1, max_size + 1):
            for combo in combinations(slice_w, size):
                if tests >= self.max_contingency_tests:
                    return False, False, [], False, True
                freeze = {c.freeze_key: c.actual_value for c in combo if c.freeze_key}
                row = self.engine.evaluate(hyp, mode=mode, freeze_actual=freeze)
                tests += 1
                if self._prevents(row):
                    return True, False, list(combo), True, False
        remaining = False
        if len(slice_w) > max_size:
            remaining = True
        truncated = remaining or tests >= self.max_contingency_tests
        if truncated and not self._prevents(picked):
            return False, False, [], False, True
        return False, False, [], True, False

    def _slice_contingencies(
        self,
        hyp: SemanticFaultHypothesis,
        variables: Sequence[SemanticCausalVariable],
    ) -> List[ContingencyVariable]:
        own_keys = {v.freeze_key for v in variables if v.freeze_key}
        out: List[ContingencyVariable] = []
        seen = set()
        obj = hyp.objective or hyp.related_requirement
        rg_nodes = set(hyp.source_requirement_graph_nodes or [])
        if self.gap_analysis is not None:
            for gap in self.gap_analysis.gaps:
                pred = None if gap.state_predicate is None else gap.state_predicate.key
                same_obj = bool(obj and pred == obj)
                same_behavior = gap.producer_behavior == hyp.related_behavior or (
                    gap.consumer_behavior == hyp.related_behavior
                )
                if not (same_obj or same_behavior):
                    continue
                if not pred or pred in own_keys or pred in seen:
                    continue
                seen.add(pred)
                actual = _last_state(self.tick_records).get(pred)
                out.append(
                    ContingencyVariable(
                        variable_id=f"W:{pred}",
                        freeze_key=pred,
                        actual_value=actual,
                        relevance="same_affected_state_chain" if same_obj else "same_behavior_dependency",
                    )
                )
        if self.requirement_graph is not None:
            for node in self.requirement_graph.nodes.values():
                if node.node_id in rg_nodes and node.predicate is not None:
                    key = node.predicate.key
                    if key in own_keys or key in seen:
                        continue
                    seen.add(key)
                    out.append(
                        ContingencyVariable(
                            variable_id=f"W:{key}",
                            freeze_key=key,
                            actual_value=_last_state(self.tick_records).get(key),
                            relevance="same_requirement_graph_path",
                        )
                    )
        return out

    def _ac3(
        self,
        hyp: SemanticFaultHypothesis,
        variables: Sequence[SemanticCausalVariable],
        mode: str,
    ) -> Tuple[bool, List[List[str]]]:
        ids = [v.variable_id for v in variables]
        if len(variables) <= 1:
            return True, [ids]
        minimal: List[List[str]] = []
        for size in range(1, len(variables)):
            for combo in combinations(variables, size):
                if not all(v.ac1_supported for v in combo):
                    continue
                if self._subset_prevents(hyp, combo, mode):
                    combo_ids = [v.variable_id for v in combo]
                    if not any(set(m) < set(combo_ids) for m in minimal):
                        minimal = [m for m in minimal if not set(combo_ids) < set(m)]
                        if combo_ids not in minimal:
                            minimal.append(combo_ids)
        if minimal:
            return False, minimal
        return True, [ids]

    def _subset_prevents(
        self,
        hyp: SemanticFaultHypothesis,
        subset: Sequence[SemanticCausalVariable],
        mode: str,
    ) -> bool:
        clone = self._clone_for_subset(hyp, subset)
        if clone is None:
            return False
        row = self.engine.evaluate(clone, mode=mode)
        return self._prevents(row)

    def _clone_for_subset(
        self,
        hyp: SemanticFaultHypothesis,
        subset: Sequence[SemanticCausalVariable],
    ) -> Optional[SemanticFaultHypothesis]:
        clone = copy.deepcopy(hyp)
        if hyp.hypothesis_type == HYP_EFFECT:
            clone.evidence = dict(hyp.evidence or {})
            clone.evidence["missing_effects"] = [v.effect_key for v in subset if v.effect_key]
            return clone
        if hyp.hypothesis_type == HYP_PARAM:
            clone.evidence = dict(hyp.evidence or {})
            params = [v.parameter_name for v in subset if v.parameter_name]
            observed = dict((hyp.evidence or {}).get("observed_binding") or {})
            alt_full = dict((hyp.evidence or {}).get("alternative_binding") or hyp.proposed_binding or {})
            new_alt = dict(observed)
            for p in params:
                if p in alt_full:
                    new_alt[p] = alt_full[p]
            clone.evidence["mismatched_parameters"] = list(params)
            clone.evidence["alternative_binding"] = new_alt
            clone.proposed_binding = new_alt
            return clone
        if len(subset) == 1:
            return clone
        return None

    def _annotate_ancestry(
        self,
        hyps: Sequence[SemanticFaultHypothesis],
        results: Sequence[SemanticActualCauseResult],
    ) -> None:
        by_id = {h.hypothesis_id: h for h in hyps}
        state_by_key: Dict[str, str] = {}
        presence_by_req: Dict[str, str] = {}
        for hyp in hyps:
            if hyp.hypothesis_type in {HYP_STATE, HYP_ENV} and hyp.related_requirement:
                state_by_key[hyp.related_requirement] = hyp.hypothesis_id
            if hyp.hypothesis_type in {HYP_MISSING, HYP_SUBSTITUTION, HYP_EXECUTION, HYP_PARAM} and hyp.related_requirement:
                presence_by_req.setdefault(hyp.related_requirement, hyp.hypothesis_id)
        for row in results:
            hyp = by_id.get(row.hypothesis_id)
            if hyp is None:
                continue
            if hyp.hypothesis_type in {HYP_STATE, HYP_ENV} and hyp.related_requirement:
                up = presence_by_req.get(hyp.related_requirement)
                if up and up != hyp.hypothesis_id:
                    row.ancestry.append(
                        {"from_hypothesis": up, "to_hypothesis": hyp.hypothesis_id, "relation": "produces_state"}
                    )
            if hyp.related_behavior and hyp.hypothesis_type in {
                HYP_EXECUTION,
                HYP_EFFECT,
                HYP_MISSING,
                HYP_SUBSTITUTION,
            }:
                row.ancestry.append(
                    {
                        "from_hypothesis": hyp.hypothesis_id,
                        "to": "mission_failure",
                        "relation": "proximate_or_upstream",
                    }
                )

    def _cross_hypothesis_conjunctions(
        self,
        hyps: Sequence[SemanticFaultHypothesis],
        results: Sequence[SemanticActualCauseResult],
        by_cons: Mapping[str, SemanticCounterfactualResult],
        by_sim: Mapping[str, SemanticCounterfactualResult],
    ) -> List[SemanticActualCauseResult]:
        extra: List[SemanticActualCauseResult] = []
        cause_ids = {r.hypothesis_id for r in results if r.is_actual_cause}
        ac1_ids = {r.hypothesis_id for r in results if r.ac1_passed}
        members = [
            h
            for h in hyps
            if h.hypothesis_id in ac1_ids
            and h.hypothesis_id not in cause_ids
            and h.hypothesis_type
            in {HYP_STATE, HYP_ENV, HYP_MISSING, HYP_PARAM, HYP_EXECUTION, HYP_EFFECT}
        ]
        if len(members) < 2:
            return extra
        max_size = min(self.max_conjunction_size, len(members))
        found: List[Tuple[SemanticFaultHypothesis, ...]] = []
        for size in range(2, max_size + 1):
            for combo in combinations(members, size):
                if any(set(x.hypothesis_id for x in f) < set(h.hypothesis_id for h in combo) for f in found):
                    continue
                if any(h.hypothesis_id in cause_ids for h in combo):
                    continue
                mode = MODE_CONSERVATIVE
                for h in combo:
                    sim = by_sim.get(h.hypothesis_id)
                    if sim is not None and sim.counterfactual_validation == VAL_PREVENTS:
                        mode = MODE_CONTRACT_SIMULATION
                        break
                    cons = by_cons.get(h.hypothesis_id)
                    if cons is not None and cons.evaluation_mode == MODE_CONTRACT_SIMULATION:
                        mode = MODE_CONTRACT_SIMULATION
                joint = self.engine.evaluate_many(list(combo), mode=mode)
                if not self._prevents(joint):
                    continue
                singles_ok = False
                for h in combo:
                    one = self.engine.evaluate(h, mode=mode)
                    if self._prevents(one):
                        singles_ok = True
                        break
                if singles_ok:
                    continue
                found.append(combo)
                variables: List[SemanticCausalVariable] = []
                for h in combo:
                    variables.extend(self.lifter.lift(h))
                extra.append(
                    SemanticActualCauseResult(
                        hypothesis_id="+".join(h.hypothesis_id for h in combo),
                        hypothesis_type="CONJUNCTIVE",
                        causal_variables=variables,
                        ac1_passed=True,
                        ac2_passed=True,
                        ac3_passed=True,
                        is_actual_cause=True,
                        causal_status=STATUS_ACTUAL_CAUSE,
                        but_for_cause=False,
                        minimal_cause_sets=[[v.variable_id for v in variables]],
                        minimal_cause_set=[v.variable_id for v in variables],
                        counterfactual_result=_cf_dict(joint),
                        responsibility=1.0,
                        evidence_method=_evidence_method(joint),
                        evaluation_mode=mode,
                        assumptions=list(joint.assumptions),
                        eligibility="eligible_conjunction",
                        search_complete=True,
                    )
                )
        return extra

    def _metrics(
        self,
        results: Sequence[SemanticActualCauseResult],
        hypotheses: SemanticHypothesisAnalysis,
    ) -> Dict[str, Any]:
        statuses = Counter(r.causal_status for r in results)
        eligible = [
            r
            for r in results
            if r.eligibility in {"eligible", "eligible_minimal_subset", "eligible_conjunction", "search_inconclusive"}
            or r.is_actual_cause
        ]
        causes = [r for r in results if r.is_actual_cause]
        ac1_fail = sum(1 for r in eligible if not r.ac1_passed)
        ac2_fail = sum(1 for r in eligible if r.ac1_passed and not r.ac2_passed)
        ac3_fail = sum(1 for r in eligible if r.ac1_passed and r.ac2_passed and not r.ac3_passed)
        singleton = sum(1 for r in causes if len(r.minimal_cause_set) == 1)
        conjunctive = sum(1 for r in causes if len(r.minimal_cause_set) > 1)
        multi_min = sum(1 for r in causes if len(r.minimal_cause_sets) > 1)
        cont_sizes = [len(r.contingency) for r in causes]
        by_type = Counter(r.hypothesis_type for r in causes if r.hypothesis_type)
        by_ev = Counter(r.evidence_method for r in causes if r.evidence_method)
        return {
            "semantic_hypotheses_total": len(hypotheses.hypotheses),
            "semantic_hypotheses_eligible": len(eligible),
            "semantic_actual_causes": len(causes),
            "semantic_not_causes": statuses.get(STATUS_NOT_CAUSE, 0),
            "semantic_inconclusive": statuses.get(STATUS_INCONCLUSIVE, 0)
            + statuses.get(STATUS_INCONCLUSIVE_SEARCH, 0),
            "ac1_failures": ac1_fail,
            "ac2_failures": ac2_fail,
            "ac3_failures": ac3_fail,
            "singleton_causes": singleton,
            "conjunctive_causes": conjunctive,
            "multiple_minimal_cause_sets": multi_min,
            "average_contingency_size": None if not cont_sizes else sum(cont_sizes) / len(cont_sizes),
            "max_contingency_size_observed": 0 if not cont_sizes else max(cont_sizes),
            "search_truncations": sum(1 for r in results if r.search_truncated),
            "causes_by_hypothesis_type": dict(by_type),
            "causes_by_evidence_method": dict(by_ev),
            "hp_definition": HP_DEFINITION,
        }

    def validate_constructed(
        self,
        hyp: SemanticFaultHypothesis,
        cf: SemanticCounterfactualResult,
        *,
        mission_failed: bool = True,
    ) -> SemanticActualCauseResult:
        """Test helper: validate a constructed hypothesis against a CF result."""
        variables = self.lifter.lift(hyp)
        primary, reduced = self._validate_one(hyp, variables, cf, None, mission_failed)
        return reduced[0] if reduced else primary
