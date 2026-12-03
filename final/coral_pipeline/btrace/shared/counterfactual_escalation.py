"""Phase-16 counterfactual escalation: resolve SYMBOLIC UNKNOWN via executable replay.

Policy change only for inconclusive symbolic counterfactuals. Does not escalate
symbolic FAILURE by default, does not weaken AC1, and does not skip AC3.
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
from itertools import combinations
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from btrace.shared.causal_evidence import CausalEvidenceEntry, SOURCE_SEMANTIC
from btrace.shared.executable_replay import (
    EVIDENCE_EXECUTABLE,
    INIT_PARTIAL,
    INIT_UNVERIFIED,
    INIT_VERIFIED,
    INT_REACHABILITY,
    INT_ORDER,
    INT_REMOVE_NODE,
    INT_STATE_INIT_REPAIR,
    INT_UNSUPPORTED,
    OUTCOME_FAILURE,
    OUTCOME_SUCCESS,
    VAL_CONTRADICTS,
    VAL_EXECUTION_ERROR,
    VAL_INCONCLUSIVE,
    VAL_UNSUPPORTED,
    CounterfactualExecutor,
    CounterfactualReplayRequest,
    ExecutableReplayResult,
    ReplayContext,
    ReplayIntervention,
    classify_replay_outcome,
    translate_entry_to_intervention,
)
from btrace.shared.semantic_causality import (
    HP_DEFINITION,
    STATUS_ACTUAL_CAUSE,
    STATUS_INCONCLUSIVE,
    STATUS_INCONCLUSIVE_SEARCH,
    STATUS_NOT_CAUSE,
    SemanticActualCauseAnalysis,
    SemanticActualCauseAnalyzer,
    SemanticActualCauseResult,
    SemanticCausalVariable,
)
from btrace.shared.semantic_counterfactual import (
    VAL_DOES_NOT,
    VAL_INCONCLUSIVE as CF_VAL_INCONCLUSIVE,
    VAL_PREVENTS,
    VAL_UNSUPPORTED as CF_VAL_UNSUPPORTED,
    SemanticCounterfactualAnalysis,
    SemanticCounterfactualResult,
)
from btrace.shared.semantic_fault import (
    HYP_MISSING,
    HYP_UNMODELED,
    SemanticFaultHypothesis,
    SemanticHypothesisAnalysis,
)
from btrace.shared.state_model import ROLE_OUTCOME

RESOLVED_SUCCESS = "RESOLVED_SUCCESS_BY_REPLAY"
RESOLVED_FAILURE = "RESOLVED_FAILURE_BY_REPLAY"
REPLAY_INCONCLUSIVE = "REPLAY_INCONCLUSIVE"
REPLAY_UNSUPPORTED = "REPLAY_UNSUPPORTED"
NOT_ELIGIBLE = "NOT_ELIGIBLE"
SYMBOLIC_ALREADY_DECIDED = "SYMBOLIC_ALREADY_DECIDED"

AC2_EXECUTABLE_REPLAY = "EXECUTABLE_REPLAY"
AC2_SATISFIED_REPLAY = "SATISFIED_REPLAY"
AC2_VIOLATED_REPLAY = "VIOLATED_REPLAY"
AC2_INCONCLUSIVE_SYMBOLIC = "INCONCLUSIVE_SYMBOLIC"
AC2_INCONCLUSIVE_REPLAY = "INCONCLUSIVE_REPLAY"
AC2_UNSUPPORTED = "UNSUPPORTED"

EVIDENCE_REPLAY_RESOLVED_UNKNOWN = "EXECUTABLE_REPLAY_RESOLVED_UNKNOWN"
VAL_RESOLVED_UNKNOWN = "REPLAY_RESOLVED_SYMBOLIC_UNKNOWN"

ALLOW_INIT_PARTIAL_FOR_AC2 = True
MAX_AC3_REPLAY_SUBSETS = 16


@dataclass
class EscalationGate:
    name: str
    passed: bool
    detail: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {"name": self.name, "passed": self.passed, "detail": self.detail}


@dataclass
class CounterfactualEscalationEligibility:
    eligible: bool
    gates: List[EscalationGate] = field(default_factory=list)
    reason: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "eligible": self.eligible,
            "gates": [g.to_dict() for g in self.gates],
            "reason": self.reason,
        }


@dataclass
class CounterfactualEscalationResult:
    hypothesis_id: str
    symbolic_result: Optional[str]
    symbolic_validation: Optional[str]
    eligibility: CounterfactualEscalationEligibility
    replay_attempted: bool = False
    replay_result: Optional[str] = None
    replay_outcome: Optional[str] = None
    resolved_counterfactual_status: str = NOT_ELIGIBLE
    evidence_method: Optional[str] = None
    assumptions: List[str] = field(default_factory=list)
    initial_state_equivalence: Optional[str] = None
    limitations: List[str] = field(default_factory=list)
    intervention_kind: Optional[str] = None
    ac2_evidence: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "hypothesis_id": self.hypothesis_id,
            "symbolic_result": self.symbolic_result,
            "symbolic_validation": self.symbolic_validation,
            "eligibility": self.eligibility.to_dict(),
            "replay_attempted": self.replay_attempted,
            "replay_result": self.replay_result,
            "replay_outcome": self.replay_outcome,
            "resolved_counterfactual_status": self.resolved_counterfactual_status,
            "evidence_method": self.evidence_method,
            "assumptions": list(self.assumptions),
            "initial_state_equivalence": self.initial_state_equivalence,
            "limitations": list(self.limitations),
            "intervention_kind": self.intervention_kind,
            "ac2_evidence": self.ac2_evidence,
            "metadata": dict(self.metadata),
        }


@dataclass
class CounterfactualEscalationAnalysis:
    analysis_available: bool = True
    results: List[CounterfactualEscalationResult] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)
    note: str = (
        "Phase-16 escalation: executable replay may resolve SYMBOLIC UNKNOWN "
        "counterfactuals for AC2 evidence. Symbolic FAILURE does not escalate by "
        "default. AC1 and AC3 remain required."
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "analysis_available": self.analysis_available,
            "results": [r.to_dict() for r in self.results],
            "metrics": dict(self.metrics),
            "note": self.note,
        }


def _cf_for(
    cf_analysis: SemanticCounterfactualAnalysis, hypothesis_id: str
) -> Optional[SemanticCounterfactualResult]:
    for row in cf_analysis.results:
        if row.hypothesis_id == hypothesis_id:
            return row
    return None


def _is_symbolic_unknown(cf: Optional[SemanticCounterfactualResult]) -> bool:
    if cf is None:
        return True
    if cf.counterfactual_validation == VAL_DOES_NOT:
        return False
    if cf.counterfactual_validation == VAL_PREVENTS:
        return False
    if cf.counterfactual_validation == CF_VAL_UNSUPPORTED:
        return True
    if cf.counterfactual_validation == CF_VAL_INCONCLUSIVE:
        return True
    outcome = str(cf.counterfactual_outcome or "")
    if outcome in {"MISSION_FAILURE"}:
        return False
    if outcome in {"COUNTERFACTUAL_UNKNOWN", "COUNTERFACTUAL_RUNNING", "INTERVENTION_NOT_APPLICABLE"}:
        return True
    if outcome in {"MISSION_SUCCESS"}:
        return False
    return True


def _is_symbolic_failure(cf: Optional[SemanticCounterfactualResult]) -> bool:
    if cf is None:
        return False
    if cf.counterfactual_validation == VAL_DOES_NOT:
        return True
    return str(cf.counterfactual_outcome or "") == "MISSION_FAILURE"


def _is_symbolic_success(cf: Optional[SemanticCounterfactualResult]) -> bool:
    if cf is None:
        return False
    if cf.counterfactual_validation == VAL_PREVENTS:
        return True
    return str(cf.counterfactual_outcome or "") == "MISSION_SUCCESS"


def _action_schema(name: str) -> Optional[str]:
    text = re.sub(r"@(\d+(?:/\d+)*)$", "", str(name or ""))
    m = re.match(r"action:\s*([A-Za-z0-9_]+)\(", text)
    return None if m is None else m.group(1)


def _action_args(name: str) -> List[str]:
    text = re.sub(r"@(\d+(?:/\d+)*)$", "", str(name or ""))
    m = re.search(r"\((.*)\)\s*$", text)
    if m is None:
        return []
    return [a.strip() for a in m.group(1).split(",") if a.strip()]


def _executed_action_names(tick_records: Optional[Sequence[Any]]) -> List[str]:
    out: List[str] = []
    seen = set()
    for tick in tick_records or []:
        events = getattr(tick, "node_events", None)
        if events is None and isinstance(tick, Mapping):
            events = tick.get("node_events") or tick.get("events") or []
        for ev in events or []:
            name = getattr(ev, "node_name", None) or getattr(ev, "name", None)
            if name is None and isinstance(ev, Mapping):
                name = ev.get("node_name") or ev.get("name")
            if not name or not str(name).startswith("action:"):
                continue
            key = str(name)
            if key not in seen:
                seen.add(key)
                out.append(key)
    return out


def _structural_replacement_required(
    hyp: SemanticFaultHypothesis,
    tick_records: Optional[Sequence[Any]],
) -> bool:
    """InsertAndExecute != Replace(wrong, inferred) when a substitute action ran."""
    if hyp.hypothesis_type != HYP_MISSING:
        return False
    schema = hyp.related_behavior or hyp.subject
    if not schema:
        return False
    bind_vals = {str(v) for v in (hyp.proposed_binding or {}).values() if v is not None}
    if not bind_vals:
        ev = hyp.evidence or {}
        branch = ev.get("branch") if isinstance(ev, Mapping) else None
        if isinstance(branch, Mapping):
            bind_vals = {str(v) for v in (branch.get("binding") or {}).values() if v is not None}
    for action in _executed_action_names(tick_records):
        other = _action_schema(action)
        if other is None or other == schema:
            continue
        shared = len(bind_vals & set(_action_args(action)))
        if shared >= 2:
            return True
    return False


def intervention_from_hypothesis(
    hyp: SemanticFaultHypothesis,
    ac_row: SemanticActualCauseResult,
    cf: Optional[SemanticCounterfactualResult],
) -> ReplayIntervention:
    """Prompt-2: thin wrapper; mapping owned by HypothesisInterventionPlanner."""
    entry = CausalEvidenceEntry(
        cause_id=f"escalation:{hyp.hypothesis_id}",
        source=SOURCE_SEMANTIC,
        causal_variables=[v.to_dict() for v in ac_row.causal_variables],
        subject=hyp.subject or hyp.related_behavior,
        hypothesis_id=hyp.hypothesis_id,
        metadata={"hypothesis_type": hyp.hypothesis_type},
    )
    return translate_entry_to_intervention(
        entry,
        hypotheses={hyp.hypothesis_id: hyp},
        counterfactual_by_id={hyp.hypothesis_id: cf} if cf is not None else None,
    )


def evaluate_escalation_eligibility(
    hyp: SemanticFaultHypothesis,
    ac_row: SemanticActualCauseResult,
    cf: Optional[SemanticCounterfactualResult],
    intervention: ReplayIntervention,
    *,
    executor: Optional[CounterfactualExecutor],
    tick_records: Optional[Sequence[Any]] = None,
) -> CounterfactualEscalationEligibility:
    gates: List[EscalationGate] = []

    def gate(name: str, passed: bool, detail: str = "") -> None:
        gates.append(EscalationGate(name, passed, detail))

    gate("semantic_hypothesis_exists", True, hyp.hypothesis_id)
    gate("ac1_supported", bool(ac_row.ac1_passed), "actual-world proposition must hold")

    role = (hyp.evidence or {}).get("semantic_role")
    gate(
        "not_explanandum_outcome",
        role != ROLE_OUTCOME and hyp.hypothesis_type != HYP_UNMODELED,
        f"role={role} type={hyp.hypothesis_type}",
    )

    already = _is_symbolic_success(cf)
    gate("symbolic_not_already_success", not already, "use existing Phase-11 path")

    failure = _is_symbolic_failure(cf)
    gate(
        "symbolic_not_definitive_failure",
        not failure,
        "Phase-16 does not escalate symbolic FAILURE by default",
    )

    unknown = _is_symbolic_unknown(cf) and not failure and not already
    gate(
        "symbolic_unknown_or_inconclusive",
        unknown
        or (
            ac_row.causal_status in {STATUS_INCONCLUSIVE, STATUS_INCONCLUSIVE_SEARCH}
            and not failure
        ),
        f"validation={None if cf is None else cf.counterfactual_validation} "
        f"outcome={None if cf is None else cf.counterfactual_outcome}",
    )

    from btrace.shared.sequence_order_intervention import has_executable_sequence_plan

    if intervention.kind in {INT_REACHABILITY, INT_ORDER}:
        concrete = has_executable_sequence_plan(intervention)
    else:
        concrete = intervention.kind not in {
            INT_UNSUPPORTED,
        } and not any(
            "AMBIGUOUS" in x or "ungrounded" in x for x in (intervention.limitations or [])
        )
    gate(
        "intervention_concrete",
        concrete,
        f"kind={intervention.kind} limitations={intervention.limitations}",
    )

    # Faithfulness gates below share predicates with InterventionAdmissibilityEvaluator
    # (Prompt-2). Escalation timing gates (AC1 / symbolic SUCCESS|FAILURE / executor)
    # remain local to this function and are not decided by intervention admissibility.
    semantics_ok = True
    semantics_detail = ""
    if intervention.kind == INT_STATE_INIT_REPAIR:
        tick = (hyp.evidence or {}).get("failure_tick")
        if tick is not None and int(tick) > 0:
            semantics_ok = False
            semantics_detail = "REPLAY_INTERVENTION_SEMANTICS_MISMATCH: mid-run state fault"
    gate("intervention_semantics_compatible", semantics_ok, semantics_detail)

    # Prompt-8: REMOVE_NODE must pass InterventionAdmissibilityEvaluator gates.
    if intervention.kind == INT_REMOVE_NODE:
        from btrace.shared.hypothesis_intervention import (
            ADM_ADMISSIBLE,
            InterventionAdmissibilityEvaluator,
        )

        adm = InterventionAdmissibilityEvaluator().evaluate(
            hyp, intervention, tick_records=tick_records
        )
        gate(
            "remove_node_admissible",
            adm.status == ADM_ADMISSIBLE,
            adm.reason,
        )

    replacement = _structural_replacement_required(hyp, tick_records)
    gate(
        "no_structural_replacement_required",
        not replacement,
        "STRUCTURAL_REPLACEMENT_REQUIRED" if replacement else "ok",
    )

    if executor is None:
        gate("executor_available", False, "no CounterfactualExecutor")
    else:
        supported = bool(executor.supports(intervention))
        gate("executor_supports_intervention", supported, intervention.kind)

    failed = [g for g in gates if not g.passed]
    eligible = len(failed) == 0
    reason = "eligible" if eligible else (failed[0].name if not failed[0].detail else f"{failed[0].name}:{failed[0].detail}")
    if not semantics_ok:
        reason = "REPLAY_INTERVENTION_SEMANTICS_MISMATCH"
    if replacement:
        reason = "STRUCTURAL_REPLACEMENT_REQUIRED"
    return CounterfactualEscalationEligibility(eligible=eligible, gates=gates, reason=reason)


class CounterfactualEscalationAnalyzer:
    """Escalate SYMBOLIC UNKNOWN counterfactuals to executable replay."""

    def __init__(
        self,
        *,
        executor: Optional[CounterfactualExecutor] = None,
        replay_context: Optional[ReplayContext] = None,
        original_mission_outcome: Optional[str] = None,
        tick_records: Optional[Sequence[Any]] = None,
    ) -> None:
        self.executor = executor
        self.replay_context = replay_context
        self.original_mission_outcome = original_mission_outcome or OUTCOME_FAILURE
        self.tick_records = list(tick_records or [])

    def analyze(
        self,
        hypotheses: SemanticHypothesisAnalysis,
        cf_analysis: SemanticCounterfactualAnalysis,
        ac_analysis: SemanticActualCauseAnalysis,
    ) -> CounterfactualEscalationAnalysis:
        out = CounterfactualEscalationAnalysis()
        if self.executor is None:
            out.analysis_available = False
            out.note = "No executor; escalation skipped."
            out.metrics = {"escalation_candidates": 0, "escalation_attempted": 0}
            return out

        hyp_map = {h.hypothesis_id: h for h in hypotheses.hypotheses}
        results: List[CounterfactualEscalationResult] = []
        for ac_row in ac_analysis.results:
            if ac_row.is_actual_cause:
                continue
            if not ac_row.ac1_passed:
                continue
            if ac_row.causal_status not in {STATUS_INCONCLUSIVE, STATUS_INCONCLUSIVE_SEARCH}:
                if ac_row.eligibility != "search_inconclusive":
                    continue
            hyp = hyp_map.get(ac_row.hypothesis_id)
            if hyp is None:
                continue
            cf = _cf_for(cf_analysis, ac_row.hypothesis_id)
            if _is_symbolic_success(cf):
                results.append(
                    CounterfactualEscalationResult(
                        hypothesis_id=ac_row.hypothesis_id,
                        symbolic_result=None if cf is None else cf.counterfactual_outcome,
                        symbolic_validation=None if cf is None else cf.counterfactual_validation,
                        eligibility=CounterfactualEscalationEligibility(
                            eligible=False,
                            gates=[EscalationGate("symbolic_already_success", False)],
                            reason="symbolic_already_decided",
                        ),
                        resolved_counterfactual_status=SYMBOLIC_ALREADY_DECIDED,
                    )
                )
                continue
            if _is_symbolic_failure(cf):
                results.append(
                    CounterfactualEscalationResult(
                        hypothesis_id=ac_row.hypothesis_id,
                        symbolic_result=None if cf is None else cf.counterfactual_outcome,
                        symbolic_validation=None if cf is None else cf.counterfactual_validation,
                        eligibility=CounterfactualEscalationEligibility(
                            eligible=False,
                            gates=[
                                EscalationGate(
                                    "symbolic_not_definitive_failure",
                                    False,
                                    "do not escalate symbolic FAILURE",
                                )
                            ],
                            reason="symbolic_failure_no_default_escalation",
                        ),
                        resolved_counterfactual_status=SYMBOLIC_ALREADY_DECIDED,
                    )
                )
                continue

            intervention = intervention_from_hypothesis(hyp, ac_row, cf)
            eligibility = evaluate_escalation_eligibility(
                hyp,
                ac_row,
                cf,
                intervention,
                executor=self.executor,
                tick_records=self.tick_records,
            )
            row = CounterfactualEscalationResult(
                hypothesis_id=ac_row.hypothesis_id,
                symbolic_result=None if cf is None else cf.counterfactual_outcome,
                symbolic_validation=None if cf is None else cf.counterfactual_validation,
                eligibility=eligibility,
                intervention_kind=intervention.kind,
                assumptions=["EXECUTABLE_REPLAY_ESCALATION"],
            )
            if not eligibility.eligible:
                if eligibility.reason == "STRUCTURAL_REPLACEMENT_REQUIRED":
                    row.resolved_counterfactual_status = NOT_ELIGIBLE
                    row.limitations.append("STRUCTURAL_REPLACEMENT_REQUIRED")
                elif eligibility.reason.startswith("executor_supports") or eligibility.reason.startswith(
                    "executor_available"
                ):
                    row.resolved_counterfactual_status = REPLAY_UNSUPPORTED
                elif eligibility.reason == "REPLAY_INTERVENTION_SEMANTICS_MISMATCH":
                    row.resolved_counterfactual_status = NOT_ELIGIBLE
                    row.limitations.append("REPLAY_INTERVENTION_SEMANTICS_MISMATCH")
                else:
                    row.resolved_counterfactual_status = NOT_ELIGIBLE
                row.limitations.append(eligibility.reason)
                results.append(row)
                continue

            row.replay_attempted = True
            replay = self._run_replay(ac_row, hyp, intervention)
            row.replay_outcome = replay.mission_outcome
            row.initial_state_equivalence = replay.initial_state_equivalence
            row.limitations.extend(list(replay.limitations or []))
            row.metadata["replay"] = {
                "replay_validation": replay.replay_validation,
                "mission_outcome": replay.mission_outcome,
                "initial_state_equivalence": replay.initial_state_equivalence,
                "supported": replay.supported,
            }

            init_ok = replay.initial_state_equivalence == INIT_VERIFIED or (
                ALLOW_INIT_PARTIAL_FOR_AC2 and replay.initial_state_equivalence == INIT_PARTIAL
            )
            if not replay.supported or replay.replay_validation == VAL_UNSUPPORTED:
                row.resolved_counterfactual_status = REPLAY_UNSUPPORTED
                row.replay_result = VAL_UNSUPPORTED
                row.ac2_evidence = AC2_UNSUPPORTED
            elif (
                replay.replay_validation in {VAL_INCONCLUSIVE, VAL_EXECUTION_ERROR}
                or not init_ok
                or not replay.replay_completed
            ):
                row.resolved_counterfactual_status = REPLAY_INCONCLUSIVE
                row.replay_result = replay.replay_validation
                row.ac2_evidence = AC2_INCONCLUSIVE_REPLAY
                if not init_ok:
                    row.limitations.append("INIT_UNVERIFIED_or_insufficient_for_AC2")
            elif replay.mission_outcome == OUTCOME_SUCCESS and init_ok:
                row.resolved_counterfactual_status = RESOLVED_SUCCESS
                row.replay_result = VAL_RESOLVED_UNKNOWN
                row.evidence_method = EVIDENCE_REPLAY_RESOLVED_UNKNOWN
                row.ac2_evidence = AC2_EXECUTABLE_REPLAY
            elif replay.mission_outcome == OUTCOME_FAILURE and init_ok:
                row.resolved_counterfactual_status = RESOLVED_FAILURE
                row.replay_result = VAL_CONTRADICTS
                row.ac2_evidence = AC2_VIOLATED_REPLAY
            else:
                row.resolved_counterfactual_status = REPLAY_INCONCLUSIVE
                row.replay_result = replay.replay_validation
                row.ac2_evidence = AC2_INCONCLUSIVE_REPLAY
            results.append(row)

        out.results = results
        out.metrics = {
            "escalation_candidates": len(results),
            "escalation_eligible": sum(1 for r in results if r.eligibility.eligible),
            "escalation_attempted": sum(1 for r in results if r.replay_attempted),
            "resolved_success": sum(
                1 for r in results if r.resolved_counterfactual_status == RESOLVED_SUCCESS
            ),
            "resolved_failure": sum(
                1 for r in results if r.resolved_counterfactual_status == RESOLVED_FAILURE
            ),
            "replay_inconclusive": sum(
                1 for r in results if r.resolved_counterfactual_status == REPLAY_INCONCLUSIVE
            ),
            "not_eligible": sum(
                1 for r in results if r.resolved_counterfactual_status == NOT_ELIGIBLE
            ),
        }
        return out

    def _run_replay(
        self,
        ac_row: SemanticActualCauseResult,
        hyp: SemanticFaultHypothesis,
        intervention: ReplayIntervention,
    ) -> ExecutableReplayResult:
        ctx = self.replay_context
        request = CounterfactualReplayRequest(
            cause_id=f"escalation:{ac_row.hypothesis_id}",
            intervention=intervention,
            original_bt=copy.deepcopy(None if ctx is None else ctx.original_bt),
            initial_state=copy.deepcopy(None if ctx is None else ctx.initial_state),
            mission_specification=dict(
                {} if ctx is None or not ctx.mission_specification else ctx.mission_specification
            ),
            execution_limits=dict(
                {"loop_max": 40}
                if ctx is None or not ctx.execution_limits
                else ctx.execution_limits
            ),
            metadata={
                **({} if ctx is None else dict(ctx.metadata or {})),
                "original_mission_outcome": self.original_mission_outcome,
                "execution_mode": "COUNTERFACTUAL_ESCALATION_REPLAY",
                "original_tick_records": []
                if ctx is None
                else list(ctx.original_tick_records or []),
                "hypothesis_type": hyp.hypothesis_type,
                "phase16_escalation": True,
            },
            symbolic_evidence_method="SYMBOLIC_UNKNOWN",
            hypothesis_id=ac_row.hypothesis_id,
            hypothesis_type=hyp.hypothesis_type,
            causal_variables=[v.to_dict() for v in ac_row.causal_variables],
        )
        assert self.executor is not None
        if not self.executor.supports(intervention):
            return ExecutableReplayResult(
                cause_id=request.cause_id,
                supported=False,
                replay_validation=VAL_UNSUPPORTED,
                limitations=list(intervention.limitations) or ["executor_unsupported"],
            )
        result = self.executor.execute(request)
        if result.replay_validation is None or result.replay_validation == VAL_INCONCLUSIVE:
            validation, conflict = classify_replay_outcome(
                original_outcome=self.original_mission_outcome,
                replay_outcome=result.mission_outcome,
                intervention_applied=result.intervention_applied,
                initial_state_equivalence=result.initial_state_equivalence or INIT_UNVERIFIED,
                supported=result.supported,
                completed=result.replay_completed,
            )
            result.replay_validation = validation
            result.symbolic_replay_conflict = conflict
        return result


def _subset_replay_prevents(
    analyzer_esc: CounterfactualEscalationAnalyzer,
    hyp: SemanticFaultHypothesis,
    ac_row: SemanticActualCauseResult,
    subset: Sequence[SemanticCausalVariable],
    semantic_analyzer: SemanticActualCauseAnalyzer,
) -> bool:
    clone = semantic_analyzer._clone_for_subset(hyp, subset)
    if clone is None:
        return False
    subset_row = SemanticActualCauseResult(
        hypothesis_id=f"{ac_row.hypothesis_id}#subset",
        hypothesis_type=ac_row.hypothesis_type,
        causal_variables=list(subset),
        ac1_passed=True,
        ac2_passed=False,
        ac3_passed=False,
        is_actual_cause=False,
        causal_status=STATUS_INCONCLUSIVE,
    )
    intervention = intervention_from_hypothesis(clone, subset_row, None)
    if analyzer_esc.executor is None or not analyzer_esc.executor.supports(intervention):
        return False
    replay = analyzer_esc._run_replay(subset_row, clone, intervention)
    init_ok = replay.initial_state_equivalence == INIT_VERIFIED or (
        ALLOW_INIT_PARTIAL_FOR_AC2 and replay.initial_state_equivalence == INIT_PARTIAL
    )
    return bool(
        replay.supported
        and replay.replay_completed
        and init_ok
        and replay.mission_outcome == OUTCOME_SUCCESS
    )


def _ac3_with_replay(
    hyp: SemanticFaultHypothesis,
    variables: Sequence[SemanticCausalVariable],
    mode: str,
    semantic_analyzer: SemanticActualCauseAnalyzer,
    escalation_analyzer: Optional[CounterfactualEscalationAnalyzer],
    ac_row: SemanticActualCauseResult,
) -> Tuple[bool, List[List[str]], Optional[str]]:
    ids = [v.variable_id for v in variables]
    if len(variables) <= 1:
        return True, [ids], None
    ac3_sym, minimal_sym = semantic_analyzer._ac3(hyp, variables, mode)
    if not ac3_sym and minimal_sym:
        return False, minimal_sym, "SYMBOLIC_SUBSET"
    if escalation_analyzer is None or escalation_analyzer.executor is None:
        return ac3_sym, minimal_sym if minimal_sym else [ids], "SYMBOLIC_ONLY"

    minimal: List[List[str]] = []
    tests = 0
    for size in range(1, len(variables)):
        for combo in combinations(variables, size):
            if tests >= MAX_AC3_REPLAY_SUBSETS:
                return False, minimal or [ids], "AC3_REPLAY_SEARCH_INCOMPLETE"
            if not all(v.ac1_supported for v in combo):
                continue
            tests += 1
            if _subset_replay_prevents(
                escalation_analyzer, hyp, ac_row, combo, semantic_analyzer
            ):
                combo_ids = [v.variable_id for v in combo]
                if not any(set(m) < set(combo_ids) for m in minimal):
                    minimal = [m for m in minimal if not set(combo_ids) < set(m)]
                    if combo_ids not in minimal:
                        minimal.append(combo_ids)
    if minimal:
        return False, minimal, "REPLAY_SUBSET"
    return True, [ids], "REPLAY_FULL_SET_MINIMAL"


def apply_escalation_to_actual_causes(
    ac_analysis: SemanticActualCauseAnalysis,
    escalation: CounterfactualEscalationAnalysis,
    analyzer: SemanticActualCauseAnalyzer,
    hypotheses: SemanticHypothesisAnalysis,
    *,
    escalation_analyzer: Optional[CounterfactualEscalationAnalyzer] = None,
) -> SemanticActualCauseAnalysis:
    """Promote replay-resolved UNKNOWN cases through AC2/AC3 without rewriting HP core."""
    by_id = {r.hypothesis_id: r for r in escalation.results}
    hyp_map = {h.hypothesis_id: h for h in hypotheses.hypotheses}
    updated: List[SemanticActualCauseResult] = []

    for row in ac_analysis.results:
        esc = by_id.get(row.hypothesis_id)
        if esc is None:
            updated.append(row)
            continue

        cf = dict(row.counterfactual_result or {})
        cf["phase16_escalation"] = esc.to_dict()
        cf["symbolic_ac2"] = AC2_INCONCLUSIVE_SYMBOLIC

        if esc.resolved_counterfactual_status == RESOLVED_FAILURE:
            cf["replay_ac2"] = AC2_VIOLATED_REPLAY
            cf["ac2_evidence"] = AC2_EXECUTABLE_REPLAY
            from btrace.shared.causal_state_consistency import (
                TRANSITION_REPLAY_CONTRADICTION,
                record_escalation_transition,
            )

            record_escalation_transition(
                cf,
                prior_actual_cause=bool(row.is_actual_cause),
                new_actual_cause=False,
                reason=TRANSITION_REPLAY_CONTRADICTION,
            )
            updated.append(
                SemanticActualCauseResult(
                    **{
                        **row.__dict__,
                        "ac2_passed": False,
                        "ac3_passed": False,
                        "is_actual_cause": False,
                        "causal_status": STATUS_NOT_CAUSE,
                        "counterfactual_result": cf,
                        "responsibility": 0.0,
                        "note": (
                            "Phase-16: executable replay of the do-intervention yielded "
                            "mission FAILURE; replay_ac2=VIOLATED. Symbolic AC2 remained "
                            "inconclusive."
                        ),
                    }
                )
            )
            continue

        if esc.resolved_counterfactual_status != RESOLVED_SUCCESS:
            updated.append(
                SemanticActualCauseResult(**{**row.__dict__, "counterfactual_result": cf})
            )
            continue

        hyp = hyp_map.get(row.hypothesis_id)
        if hyp is None or not row.ac1_passed:
            updated.append(row)
            continue

        mode = row.evaluation_mode or "CONTRACT_SIMULATION"
        ac3, minimal_sets, ac3_method = _ac3_with_replay(
            hyp, row.causal_variables, mode, analyzer, escalation_analyzer, row
        )
        ids = [v.variable_id for v in row.causal_variables]
        ac2 = True
        is_cause = bool(row.ac1_passed and ac2 and ac3)
        chosen = minimal_sets[0] if minimal_sets else (ids if is_cause else [])
        cf["replay_ac2"] = AC2_SATISFIED_REPLAY
        cf["ac2_evidence"] = AC2_EXECUTABLE_REPLAY
        cf["ac3_method"] = ac3_method
        note = (
            "Phase-16: symbolic AC2 remained INCONCLUSIVE; executable replay of the "
            "do-intervention yielded mission SUCCESS under verified/partial initial-state "
            "equivalence, supplying AC2_EVIDENCE=EXECUTABLE_REPLAY. This is not a claim "
            "that the symbolic model established AC2. AC3 still required."
        )
        if ac3_method == "AC3_REPLAY_SEARCH_INCOMPLETE" and not is_cause:
            status = STATUS_INCONCLUSIVE
            note += " AC3 replay subset search was incomplete."
        elif is_cause:
            status = STATUS_ACTUAL_CAUSE
        else:
            status = STATUS_NOT_CAUSE

        updated.append(
            SemanticActualCauseResult(
                hypothesis_id=row.hypothesis_id,
                hypothesis_type=row.hypothesis_type,
                causal_variables=list(row.causal_variables),
                ac1_passed=True,
                ac2_passed=True,
                ac3_passed=bool(ac3),
                is_actual_cause=is_cause,
                causal_status=status,
                contingency=list(row.contingency),
                but_for_cause=True,
                minimal_cause_sets=minimal_sets,
                minimal_cause_set=list(chosen),
                counterfactual_result=cf,
                responsibility=(1.0 / (1.0 + len(row.contingency))) if is_cause else 0.0,
                evidence_method=EVIDENCE_REPLAY_RESOLVED_UNKNOWN,
                evaluation_mode=row.evaluation_mode,
                assumptions=list(row.assumptions) + ["AC2_EVIDENCE_EXECUTABLE_REPLAY"],
                search_complete=row.search_complete
                and ac3_method != "AC3_REPLAY_SEARCH_INCOMPLETE",
                search_truncated=row.search_truncated
                or ac3_method == "AC3_REPLAY_SEARCH_INCOMPLETE",
                eligibility="eligible_replay_resolved_unknown",
                ancestry=list(row.ancestry),
                hp_definition=HP_DEFINITION,
                note=note,
            )
        )
        if row.ac1_passed and ac2 and not ac3 and minimal_sets:
            for mset in minimal_sets:
                keep = set(mset)
                rvars = [v for v in row.causal_variables if v.variable_id in keep]
                updated.append(
                    SemanticActualCauseResult(
                        hypothesis_id=f"{row.hypothesis_id}#minimal",
                        hypothesis_type=row.hypothesis_type,
                        causal_variables=rvars,
                        ac1_passed=True,
                        ac2_passed=True,
                        ac3_passed=True,
                        is_actual_cause=True,
                        causal_status=STATUS_ACTUAL_CAUSE,
                        contingency=list(row.contingency),
                        but_for_cause=True,
                        minimal_cause_sets=[list(mset)],
                        minimal_cause_set=list(mset),
                        counterfactual_result=cf,
                        responsibility=1.0 / (1.0 + len(row.contingency)),
                        evidence_method=EVIDENCE_REPLAY_RESOLVED_UNKNOWN,
                        evaluation_mode=row.evaluation_mode,
                        assumptions=list(row.assumptions)
                        + ["AC2_EVIDENCE_EXECUTABLE_REPLAY"],
                        search_complete=True,
                        eligibility="eligible_replay_resolved_minimal_subset",
                        hp_definition=HP_DEFINITION,
                        note=note + " Minimal subset recovered via Phase-16 AC3.",
                    )
                )

    metrics = dict(ac_analysis.metrics or {})
    metrics["phase16_replay_resolved_actual_causes"] = sum(
        1
        for r in updated
        if r.is_actual_cause and r.evidence_method == EVIDENCE_REPLAY_RESOLVED_UNKNOWN
    )
    metrics["phase16_escalation"] = escalation.metrics
    return SemanticActualCauseAnalysis(
        analysis_available=ac_analysis.analysis_available,
        hp_definition=ac_analysis.hp_definition,
        hp_definition_note=(
            ac_analysis.hp_definition_note
            + " Phase-16: when symbolic AC2 is INCONCLUSIVE, eligible executable replay "
            "may supply AC2_EVIDENCE=EXECUTABLE_REPLAY (symbolic_ac2 remains inconclusive; "
            "replay_ac2 recorded separately). AC3 still required."
        ),
        results=updated,
        metrics=metrics,
        note=ac_analysis.note,
        consumed_by_hp=ac_analysis.consumed_by_hp,
    )


def attach_escalation_replay_to_ledger(
    ledger: Any,
    escalation: CounterfactualEscalationAnalysis,
) -> None:
    """Attach Phase-16 escalation replay provenance onto ledger entries."""
    by_hyp = {r.hypothesis_id: r for r in escalation.results}
    for entry in ledger.entries:
        hyp_id = entry.hypothesis_id
        if not hyp_id or hyp_id not in by_hyp:
            continue
        esc = by_hyp[hyp_id]
        if esc.resolved_counterfactual_status != RESOLVED_SUCCESS:
            continue
        entry.replay_validation = VAL_RESOLVED_UNKNOWN
        entry.replay_outcome = esc.replay_outcome
        entry.initial_state_equivalence = esc.initial_state_equivalence
        entry.metadata = dict(entry.metadata or {})
        entry.metadata["phase16_escalation"] = esc.to_dict()
        entry.metadata["replay_confirmation_status"] = VAL_RESOLVED_UNKNOWN
        if EVIDENCE_EXECUTABLE not in entry.provenance:
            entry.provenance = list(entry.provenance) + [
                EVIDENCE_EXECUTABLE,
                EVIDENCE_REPLAY_RESOLVED_UNKNOWN,
            ]
        entry.needs_stronger_validation = False
