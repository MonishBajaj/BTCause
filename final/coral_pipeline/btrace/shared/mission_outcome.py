"""Canonical mission-outcome semantics for BTRACE.

Framework-agnostic. Reads tick records, optional goal predicates, and optional
termination evidence. Does not import any domain runtime.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

from btrace.shared.data_types import FailureNode, TickRecord
from btrace.shared.status_lookup import get_node_status, structural_root_name

SUCCESS = "SUCCESS"
FAILURE = "FAILURE"
RUNNING = "RUNNING"
UNKNOWN = "UNKNOWN"

MISSION_OUTCOMES = frozenset({SUCCESS, FAILURE, RUNNING, UNKNOWN})

ROOT_STATUS = "ROOT_STATUS"
GOAL_FORMULA = "GOAL_FORMULA"
ROOT_AND_GOAL = "ROOT_AND_GOAL"
CUSTOM = "CUSTOM"
LEGACY_SUCCESS_LEAF = "LEGACY_SUCCESS_LEAF"

COMPLETION_POLICIES = frozenset(
    {ROOT_STATUS, GOAL_FORMULA, ROOT_AND_GOAL, CUSTOM, LEGACY_SUCCESS_LEAF}
)

TIMEOUT = "TIMEOUT"
ABORT = "ABORT"
ERROR = "ERROR"
COMPLETE = "COMPLETE"

FATAL_TERMINATION = frozenset({TIMEOUT, ABORT, ERROR})


def _truthy(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    return bool(value)


def last_tick(tick_records: Sequence[TickRecord]) -> Optional[TickRecord]:
    if not tick_records:
        return None
    return max(tick_records, key=lambda rec: rec.tick)


def _blackboard(tick: Optional[TickRecord], override: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    if override is not None:
        return dict(override)
    if tick is None:
        return {}
    return dict(getattr(tick, "blackboard_state", None) or {})


def evaluate_goal_predicates(
    blackboard: Mapping[str, Any],
    goal_predicates: Optional[Sequence[str]],
) -> Optional[bool]:
    """True iff every supplied predicate is present and truthy.

    ``None`` means no formula was provided, so the goal cannot be evaluated.
    A provided formula with a missing or false key is ``False``.
    """
    if not goal_predicates:
        return None
    for key in goal_predicates:
        if key not in blackboard or not _truthy(blackboard[key]):
            return False
    return True


@dataclass
class MissionOutcomeInputs:
    tick_records: List[TickRecord]
    structure_map: Dict[str, FailureNode] = field(default_factory=dict)
    root_node_name: Optional[str] = None
    goal_predicates: Optional[Sequence[str]] = None
    termination_status: Optional[str] = None
    execution_state: Optional[Mapping[str, Any]] = None
    explicit_root_status: Optional[str] = None


@dataclass
class MissionOutcomeResult:
    outcome: str
    policy: str
    root_status: Optional[str] = None
    goal_satisfied: Optional[bool] = None
    termination_status: Optional[str] = None
    source: str = "unknown"
    root_node_name: Optional[str] = None


CustomOutcomeFn = Callable[[MissionOutcomeInputs, "MissionOutcomeResult"], str]


class MissionOutcomeEvaluator:
    """Single definition of φ for HP, Explainer, and evaluation."""

    def __init__(
        self,
        policy: str = ROOT_STATUS,
        *,
        custom_fn: Optional[CustomOutcomeFn] = None,
        allow_legacy_success_leaf: bool = False,
    ) -> None:
        if policy not in COMPLETION_POLICIES:
            raise ValueError(f"unsupported completion policy: {policy!r}")
        if policy == CUSTOM and custom_fn is None:
            raise ValueError("CUSTOM policy requires custom_fn")
        self.policy = policy
        self.custom_fn = custom_fn
        # Production causal analysis must not silently use the SUCCESS-leaf rule.
        self.allow_legacy_success_leaf = bool(allow_legacy_success_leaf) or (
            policy == LEGACY_SUCCESS_LEAF
        )

    def evaluate(self, inputs: MissionOutcomeInputs) -> MissionOutcomeResult:
        last = last_tick(inputs.tick_records)
        root_name = inputs.root_node_name or structural_root_name(inputs.structure_map)
        if inputs.explicit_root_status is not None:
            root_status = inputs.explicit_root_status
        else:
            root_status = get_node_status(last, root_name) if last is not None and root_name else None
        blackboard = _blackboard(last, inputs.execution_state)
        goal_ok = evaluate_goal_predicates(blackboard, inputs.goal_predicates)
        termination = inputs.termination_status
        base = MissionOutcomeResult(
            outcome=UNKNOWN,
            policy=self.policy,
            root_status=root_status,
            goal_satisfied=goal_ok,
            termination_status=termination,
            source="unknown",
            root_node_name=root_name,
        )

        if self.policy == CUSTOM:
            assert self.custom_fn is not None
            base.outcome = self.custom_fn(inputs, base)
            base.source = "custom"
            return base

        if self.policy == GOAL_FORMULA:
            return self._apply_termination(self._from_goals(base, goal_ok), termination)

        if self.policy == ROOT_AND_GOAL:
            return self._apply_termination(
                self._from_root_and_goal(base, root_status, goal_ok),
                termination,
            )

        if self.policy == LEGACY_SUCCESS_LEAF or (
            self.allow_legacy_success_leaf and root_status is None
        ):
            legacy = self._legacy_success_leaf(inputs, base)
            if legacy.outcome != UNKNOWN:
                return legacy

        return self._apply_termination(self._from_root(base, root_status), termination)

    def evaluate_ticks(
        self,
        tick_records: List[TickRecord],
        structure_map: Dict[str, FailureNode],
        *,
        root_node_name: Optional[str] = None,
        goal_predicates: Optional[Sequence[str]] = None,
        termination_status: Optional[str] = None,
        execution_state: Optional[Mapping[str, Any]] = None,
        explicit_root_status: Optional[str] = None,
    ) -> str:
        return self.evaluate(
            MissionOutcomeInputs(
                tick_records=tick_records,
                structure_map=structure_map,
                root_node_name=root_node_name,
                goal_predicates=goal_predicates,
                termination_status=termination_status,
                execution_state=execution_state,
                explicit_root_status=explicit_root_status,
            )
        ).outcome

    def _from_root(
        self, base: MissionOutcomeResult, root_status: Optional[str]
    ) -> MissionOutcomeResult:
        if root_status in (SUCCESS, FAILURE, RUNNING, UNKNOWN):
            base.outcome = root_status
            base.source = "root_status"
            return base
        if root_status == "NOT_EXECUTED":
            base.outcome = UNKNOWN
            base.source = "root_status"
            return base
        base.outcome = UNKNOWN
        base.source = "unknown"
        return base

    def _from_goals(
        self, base: MissionOutcomeResult, goal_ok: Optional[bool]
    ) -> MissionOutcomeResult:
        if goal_ok is True:
            base.outcome = SUCCESS
            base.source = "goal_formula"
            return base
        if goal_ok is False:
            base.outcome = FAILURE
            base.source = "goal_formula"
            return base
        base.outcome = UNKNOWN
        base.source = "unknown"
        return base

    def _from_root_and_goal(
        self,
        base: MissionOutcomeResult,
        root_status: Optional[str],
        goal_ok: Optional[bool],
    ) -> MissionOutcomeResult:
        if root_status == FAILURE or goal_ok is False:
            base.outcome = FAILURE
            base.source = "root_and_goal"
            return base
        if root_status == SUCCESS and goal_ok is True:
            base.outcome = SUCCESS
            base.source = "root_and_goal"
            return base
        if root_status == RUNNING:
            base.outcome = RUNNING
            base.source = "root_and_goal"
            return base
        base.outcome = UNKNOWN
        base.source = "unknown"
        return base

    def _apply_termination(
        self, result: MissionOutcomeResult, termination: Optional[str]
    ) -> MissionOutcomeResult:
        """Map incomplete executions to FAILURE. Never override SUCCESS/FAILURE."""
        if result.outcome in (SUCCESS, FAILURE):
            return result
        if termination in FATAL_TERMINATION:
            result.outcome = FAILURE
            result.source = "termination"
            result.termination_status = termination
        return result

    def _legacy_success_leaf(
        self, inputs: MissionOutcomeInputs, base: MissionOutcomeResult
    ) -> MissionOutcomeResult:
        last = last_tick(inputs.tick_records)
        if last is None:
            return base
        for event in last.node_events or []:
            if event.status == SUCCESS:
                base.outcome = SUCCESS
                base.source = "legacy_success_leaf"
                return base
        return base


_DEFAULT_EVALUATOR = MissionOutcomeEvaluator(policy=ROOT_STATUS)


def default_outcome_evaluator() -> MissionOutcomeEvaluator:
    return _DEFAULT_EVALUATOR


def evaluate_mission_outcome(
    tick_records: List[TickRecord],
    structure_map: Dict[str, FailureNode],
    *,
    root_node_name: Optional[str] = None,
    evaluator: Optional[MissionOutcomeEvaluator] = None,
    goal_predicates: Optional[Sequence[str]] = None,
    termination_status: Optional[str] = None,
    execution_state: Optional[Mapping[str, Any]] = None,
    explicit_root_status: Optional[str] = None,
) -> str:
    ev = evaluator or _DEFAULT_EVALUATOR
    return ev.evaluate_ticks(
        tick_records,
        structure_map,
        root_node_name=root_node_name,
        goal_predicates=goal_predicates,
        termination_status=termination_status,
        execution_state=execution_state,
        explicit_root_status=explicit_root_status,
    )


def outcomes_aligned(runtime_outcome: Optional[str], btrace_outcome: Optional[str]) -> bool:
    if runtime_outcome is None or btrace_outcome is None:
        return False
    return runtime_outcome == btrace_outcome
