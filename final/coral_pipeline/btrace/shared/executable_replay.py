"""Phase-13 executable replay validation.

Symbolic Phase-10/11 evidence may rest on CONTRACT_SIMULATION assumptions.
Executable replay applies the corresponding repair to a *copy* of the real
BT/runtime/world and reports whether the mission failure disappears.

``ReplayIntervention`` is BTRACE's generic executable intervention proposal
(representation only). Prompt-1 formalizes that contract without changing
kinds, translation maps, or causal evaluation policy.

Prompt-2: ``translate_entry_to_intervention`` is a thin wrapper around
``HypothesisInterventionPlanner`` (see ``hypothesis_intervention``). Mapping
kinds remain frozen; no new causal capability.

This module does not rewrite Phase-11 AC truth values, Phase-12 admissibility,
or MissionExplanation.root_cause. Replay is an additive evidence layer.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Protocol, Sequence, Tuple

from btrace.shared.causal_evidence import (
    EVIDENCE_CONTRACT,
    EVIDENCE_EXECUTABLE,
    EVIDENCE_MULTI_STEP_CONTRACT,
    CausalEvidenceEntry,
    CausalEvidenceLedger,
)
from btrace.shared.mission_outcome import MissionOutcomeEvaluator, default_outcome_evaluator

# ---------------------------------------------------------------------------
# Replay validation taxonomy
# ---------------------------------------------------------------------------

VAL_CONFIRMS = "CONFIRMS_SYMBOLIC_CAUSE"
VAL_CONTRADICTS = "CONTRADICTS_SYMBOLIC_CAUSE"
VAL_INCONCLUSIVE = "INCONCLUSIVE"
VAL_UNSUPPORTED = "UNSUPPORTED"
VAL_EXECUTION_ERROR = "EXECUTION_ERROR"

REC_SYMBOLIC_REPLAY_CONTRADICTED = "SYMBOLIC_CAUSE_REPLAY_CONTRADICTED"

INIT_VERIFIED = "VERIFIED"
INIT_PARTIAL = "PARTIALLY_VERIFIED"
INIT_UNVERIFIED = "UNVERIFIED"

# Intervention kinds (framework-independent)
INT_INSERT_BEHAVIOR = "INSERT_BEHAVIOR"
INT_REPLACE_BEHAVIOR = "REPLACE_BEHAVIOR"
INT_REBIND_PARAMETER = "REBIND_PARAMETER"
INT_STATE_INIT_REPAIR = "STATE_INITIALIZATION_REPAIR"
INT_ENV_INIT_REPAIR = "ENVIRONMENT_INITIALIZATION_REPAIR"
INT_ENSURE_STATE_BEFORE_BEHAVIOR = "ENSURE_STATE_BEFORE_BEHAVIOR"
INT_REMOVE_NODE = "REMOVE_NODE"
INT_REMOVE_EXECUTION_FAULT = "REMOVE_EXECUTION_FAULT"
INT_REMOVE_EFFECT_FAULT = "REMOVE_EFFECT_FAULT"
INT_REACHABILITY = "REACHABILITY_REPAIR"
INT_ORDER = "ORDER_REPAIR"
INT_UNSUPPORTED = "UNSUPPORTED_INTERVENTION"

# Stable set of kinds recognized by the generic executable-intervention contract.
SUPPORTED_INTERVENTION_KINDS = frozenset(
    {
        INT_INSERT_BEHAVIOR,
        INT_REPLACE_BEHAVIOR,
        INT_REBIND_PARAMETER,
        INT_STATE_INIT_REPAIR,
        INT_ENV_INIT_REPAIR,
        INT_ENSURE_STATE_BEFORE_BEHAVIOR,
        INT_REMOVE_NODE,
        INT_REMOVE_EXECUTION_FAULT,
        INT_REMOVE_EFFECT_FAULT,
        INT_REACHABILITY,
        INT_ORDER,
        INT_UNSUPPORTED,
    }
)

# Documented optional metadata keys for causal provenance (when available).
# Values are never fabricated; callers may omit any key.
PROVENANCE_METADATA_KEYS = frozenset(
    {
        "hypothesis_id",
        "hypothesis_type",
        "gap_id",
        "source_gap_ids",
        "required_predicate",
        "producer",
        "consumer",
        "related_requirement",
        "translation_source",
        "inferred_not_planted_restore",
        "causal_role",
        "temporal_anchor",
        "last_true_tick",
        "first_false_tick",
        "establishment_source",
        "establishment_behavior",
        "transition_source",
        "state_variable_type",
        "writability_attestation",
        "target_node",
        "target_node_type",
        "parent_name",
        "parent_type",
        "child_index",
        "blocker_predicate",
        "justification_status",
        "contract_completeness",
        "requirement_graph_hit",
        "siblings_before",
        "siblings_after",
        "structural_path",
        "no_reference_tree",
        "original_world_unchanged",
        "original_tree_unchanged",
    }
)

OUTCOME_FAILURE = "FAILURE"
OUTCOME_SUCCESS = "SUCCESS"
OUTCOME_TIMEOUT = "TIMEOUT"
OUTCOME_RUNNING = "RUNNING"
OUTCOME_UNKNOWN = "UNKNOWN"


@dataclass
class ReplayIntervention:
    """Generic executable counterfactual intervention proposal (representation only).

    Conceptual role (Phase-13 / Prompt-1):
        A hypothesis-supported counterfactual intervention that a compatible
        CounterfactualExecutor may apply to a *copy* of the real BT/runtime/world.

    This is BTRACE's generic, domain-agnostic intervention representation for the
    executable/replay path. It does **not** plan repairs, decide causal validity,
    search over interventions, or execute them.

    Field usage is kind-dependent (not every field is populated for every kind):

    - kind: operation identifier (see INT_* / SUPPORTED_INTERVENTION_KINDS)
    - subject: primary target (behavior name, schema, etc.)
      For REPLACE_BEHAVIOR: existing behavior A to replace
    - replacement_behavior: replacement schema B (REPLACE_BEHAVIOR only)
    - binding / parameters / observed_binding: grounded parameter context
      For REPLACE_BEHAVIOR: grounded binding of B
    - insertion_before: structural placement for INSERT_BEHAVIOR
    - state_key / state_value: state or environment initialization repairs
    - effect_keys: effect-fault repair keys
    - producer / consumer: ordering / dependency context when known
    - limitations: why an intervention may be non-concrete or unfaithful
    - provenance: coarse string tags for evidence sources (not fabricated)
    - metadata: structured provenance and translator notes (see
      PROVENANCE_METADATA_KEYS); never required to be complete

    Symbolic Phase-10 still uses a parallel ``intervention_type`` string taxonomy
    on SemanticCounterfactualResult; Prompt-1 does not unify those strings.

    Compatibility:
        Keyword construction is preferred. ``kind`` may be passed positionally
        (first field). ``to_dict()`` returns a stable shallow copy of all fields.
        Mutable default fields are per-instance via ``field(default_factory=...)``.
    """

    kind: str
    subject: Optional[str] = None
    parameters: Dict[str, Any] = field(default_factory=dict)
    insertion_before: Optional[str] = None
    binding: Dict[str, Any] = field(default_factory=dict)
    observed_binding: Dict[str, Any] = field(default_factory=dict)
    state_key: Optional[str] = None
    state_value: Any = None
    effect_keys: List[str] = field(default_factory=list)
    producer: Optional[str] = None
    consumer: Optional[str] = None
    replacement_behavior: Optional[str] = None
    limitations: List[str] = field(default_factory=list)
    provenance: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize all fields; dict/list values are shallow-copied."""
        return {
            "kind": self.kind,
            "subject": self.subject,
            "parameters": dict(self.parameters),
            "insertion_before": self.insertion_before,
            "binding": dict(self.binding),
            "observed_binding": dict(self.observed_binding),
            "state_key": self.state_key,
            "state_value": self.state_value,
            "effect_keys": list(self.effect_keys),
            "producer": self.producer,
            "consumer": self.consumer,
            "replacement_behavior": self.replacement_behavior,
            "limitations": list(self.limitations),
            "provenance": list(self.provenance),
            "metadata": dict(self.metadata),
        }

    def with_provenance_metadata(self, **available: Any) -> "ReplayIntervention":
        """Return a copy merging only provided, non-None provenance metadata keys.

        Does not invent missing evidence. Unknown keys are stored under metadata
        unchanged so callers can attach generic evidence without schema churn.
        """
        meta = dict(self.metadata)
        for key, value in available.items():
            if value is None:
                continue
            meta[key] = value
        return ReplayIntervention(
            kind=self.kind,
            subject=self.subject,
            parameters=dict(self.parameters),
            insertion_before=self.insertion_before,
            binding=dict(self.binding),
            observed_binding=dict(self.observed_binding),
            state_key=self.state_key,
            state_value=self.state_value,
            effect_keys=list(self.effect_keys),
            producer=self.producer,
            consumer=self.consumer,
            replacement_behavior=self.replacement_behavior,
            limitations=list(self.limitations),
            provenance=list(self.provenance),
            metadata=meta,
        )


# Backwards-compatible conceptual alias: same object, not a second representation.
# Prefer ReplayIntervention in new code; this name documents the proposal role.
CausalInterventionProposal = ReplayIntervention



@dataclass
class CounterfactualReplayRequest:
    cause_id: str
    intervention: ReplayIntervention
    original_bt: Optional[Any] = None
    initial_state: Optional[Dict[str, Any]] = None
    mission_specification: Optional[Dict[str, Any]] = None
    execution_limits: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    symbolic_evidence_method: Optional[str] = None
    hypothesis_id: Optional[str] = None
    hypothesis_type: Optional[str] = None
    causal_variables: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "cause_id": self.cause_id,
            "intervention": self.intervention.to_dict(),
            "original_bt_present": self.original_bt is not None,
            "initial_state_present": self.initial_state is not None,
            "mission_specification": self.mission_specification,
            "execution_limits": dict(self.execution_limits),
            "metadata": dict(self.metadata),
            "symbolic_evidence_method": self.symbolic_evidence_method,
            "hypothesis_id": self.hypothesis_id,
            "hypothesis_type": self.hypothesis_type,
            "causal_variables": list(self.causal_variables),
        }


@dataclass
class ExecutableReplayResult:
    cause_id: str
    supported: bool = False
    replay_started: bool = False
    replay_completed: bool = False
    mission_outcome: Optional[str] = None
    runtime_outcome: Optional[str] = None
    btrace_outcome: Optional[str] = None
    outcome_alignment: Optional[bool] = None
    execution_trace: Optional[List[Any]] = None
    state_changes: Dict[str, Any] = field(default_factory=dict)
    intervention_applied: bool = False
    replay_validation: str = VAL_UNSUPPORTED
    initial_state_equivalence: str = INIT_UNVERIFIED
    limitations: List[str] = field(default_factory=list)
    provenance: List[str] = field(default_factory=list)
    first_divergence_tick: Optional[int] = None
    first_divergence_behavior: Optional[str] = None
    changed_state_predicates: List[str] = field(default_factory=list)
    mission_divergence: Optional[bool] = None
    symbolic_evidence_method: Optional[str] = None
    replay_evidence_method: str = EVIDENCE_EXECUTABLE
    symbolic_replay_conflict: bool = False
    insertion_context: Optional[Dict[str, Any]] = None
    trials: List[Dict[str, Any]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        compact = []
        for rec in self.execution_trace or []:
            compact.append(
                {
                    "tick": getattr(rec, "tick", None),
                    "events": [
                        {
                            "node": getattr(ev, "node_name", None),
                            "type": getattr(ev, "node_type", None),
                            "status": getattr(ev, "status", None),
                        }
                        for ev in (getattr(rec, "node_events", None) or [])
                    ],
                }
            )
        return {
            "cause_id": self.cause_id,
            "supported": self.supported,
            "replay_started": self.replay_started,
            "replay_completed": self.replay_completed,
            "mission_outcome": self.mission_outcome,
            "runtime_outcome": self.runtime_outcome,
            "btrace_outcome": self.btrace_outcome,
            "outcome_alignment": self.outcome_alignment,
            "execution_trace_ticks": None
            if self.execution_trace is None
            else len(self.execution_trace),
            "execution_trace": compact,
            "state_changes": dict(self.state_changes),
            "intervention_applied": self.intervention_applied,
            "replay_validation": self.replay_validation,
            "initial_state_equivalence": self.initial_state_equivalence,
            "limitations": list(self.limitations),
            "provenance": list(self.provenance),
            "first_divergence_tick": self.first_divergence_tick,
            "first_divergence_behavior": self.first_divergence_behavior,
            "changed_state_predicates": list(self.changed_state_predicates),
            "mission_divergence": self.mission_divergence,
            "symbolic_evidence_method": self.symbolic_evidence_method,
            "replay_evidence_method": self.replay_evidence_method,
            "symbolic_replay_conflict": self.symbolic_replay_conflict,
            "insertion_context": self.insertion_context,
            "trials": list(self.trials),
            "metadata": {
                k: v
                for k, v in dict(self.metadata).items()
                if k != "original_tick_records"
            },
            "execution_mode": "COUNTERFACTUAL_REPLAY",
        }


class CounterfactualExecutor(Protocol):
    """Framework-independent executable counterfactual runtime."""

    def supports(self, intervention: ReplayIntervention) -> bool: ...

    def execute(self, request: CounterfactualReplayRequest) -> ExecutableReplayResult: ...


@dataclass
class ReplayContext:
    """Original-experiment snapshot used to start a counterfactual copy.

    Adapters may ignore fields they cannot support. Core never reconstructs
    this from a failed final trace.
    """

    original_bt: Any = None
    initial_state: Optional[Dict[str, Any]] = None
    mission_specification: Optional[Dict[str, Any]] = None
    execution_limits: Dict[str, Any] = field(default_factory=dict)
    original_tick_records: Optional[List[Any]] = None
    original_mission_outcome: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


def _mapping_or_attr(obj: Any, key: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _intervention_metadata(
    *,
    hyp_type: Optional[str],
    hypothesis_id: Optional[str] = None,
    **extra: Any,
) -> Dict[str, Any]:
    """Build metadata from currently available provenance only (no fabrication)."""
    meta: Dict[str, Any] = {}
    if hyp_type is not None:
        meta["hypothesis_type"] = hyp_type
    if hypothesis_id:
        meta["hypothesis_id"] = hypothesis_id
    meta["translation_source"] = "translate_entry_to_intervention"
    for key, value in extra.items():
        if value is not None:
            meta[key] = value
    return meta


def translate_entry_to_intervention(
    entry: CausalEvidenceEntry,
    *,
    hypotheses: Optional[Mapping[str, Any]] = None,
    counterfactual_by_id: Optional[Mapping[str, Any]] = None,
) -> ReplayIntervention:
    """Lift a ledger entry / causal variables into a ReplayIntervention.

    Prompt-2: thin compatibility wrapper around HypothesisInterventionPlanner.
    Mapping kinds remain frozen; symbolic Phase-10 intervention_type strings
    remain a separate backend.
    """
    # Lazy import avoids circular dependency (planner imports this module).
    from btrace.shared.hypothesis_intervention import HypothesisInterventionPlanner

    plan = HypothesisInterventionPlanner().plan(
        entry=entry,
        hypotheses=hypotheses,
        counterfactual_by_id=counterfactual_by_id,
    )
    proposal = plan.primary_proposal
    if proposal is None:
        return ReplayIntervention(
            kind=INT_UNSUPPORTED,
            subject=entry.subject,
            limitations=["no_translatable_causal_variable"],
            metadata=_intervention_metadata(
                hyp_type=(entry.metadata or {}).get("hypothesis_type"),
                hypothesis_id=entry.hypothesis_id,
            ),
        )
    # Preserve Prompt-1 public metadata key for callers/tests that read it.
    meta = dict(proposal.metadata or {})
    meta["translation_source"] = "translate_entry_to_intervention"
    meta.setdefault("planner", "HypothesisInterventionPlanner")
    return ReplayIntervention(
        kind=proposal.kind,
        subject=proposal.subject,
        parameters=dict(proposal.parameters or {}),
        binding=dict(proposal.binding or {}),
        observed_binding=dict(proposal.observed_binding or {}),
        state_key=proposal.state_key,
        state_value=proposal.state_value,
        effect_keys=list(proposal.effect_keys or []),
        producer=proposal.producer,
        consumer=proposal.consumer,
        insertion_before=proposal.insertion_before,
        replacement_behavior=proposal.replacement_behavior,
        limitations=list(proposal.limitations or []),
        provenance=list(proposal.provenance or []),
        metadata=meta,
    )


def classify_replay_outcome(
    *,
    original_outcome: Optional[str],
    replay_outcome: Optional[str],
    intervention_applied: bool,
    initial_state_equivalence: str,
    supported: bool,
    completed: bool,
    error: Optional[str] = None,
) -> Tuple[str, bool]:
    """Return (replay_validation, symbolic_replay_conflict)."""
    if error:
        return VAL_EXECUTION_ERROR, False
    if not supported:
        return VAL_UNSUPPORTED, False
    if not intervention_applied:
        return VAL_INCONCLUSIVE, False
    if not completed:
        return VAL_INCONCLUSIVE, False
    if initial_state_equivalence == INIT_UNVERIFIED:
        return VAL_INCONCLUSIVE, False
    if replay_outcome == OUTCOME_TIMEOUT:
        return VAL_INCONCLUSIVE, False
    if original_outcome == OUTCOME_FAILURE and replay_outcome == OUTCOME_SUCCESS:
        if initial_state_equivalence in {INIT_VERIFIED, INIT_PARTIAL}:
            return VAL_CONFIRMS, False
        return VAL_INCONCLUSIVE, False
    if original_outcome == OUTCOME_FAILURE and replay_outcome == OUTCOME_FAILURE:
        if initial_state_equivalence == INIT_VERIFIED and intervention_applied:
            return VAL_CONTRADICTS, True
        return VAL_INCONCLUSIVE, False
    return VAL_INCONCLUSIVE, False


@dataclass
class ExecutableReplayAnalysis:
    analysis_available: bool = True
    results: List[ExecutableReplayResult] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)
    note: str = (
        "Executable replay is an additive evidence layer. "
        "It does not rewrite Phase-11 actual_cause or Phase-12 admissibility."
    )
    consumed_by_root_selection: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "analysis_available": self.analysis_available,
            "results": [r.to_dict() for r in self.results],
            "metrics": dict(self.metrics),
            "note": self.note,
            "consumed_by_root_selection": False,
        }


class InMemoryCounterfactualExecutor:
    """Deterministic fake executor for core tests (framework-independent)."""

    def __init__(
        self,
        *,
        outcomes_by_kind: Optional[Mapping[str, str]] = None,
        unsupported_kinds: Optional[Sequence[str]] = None,
        force_error: bool = False,
        initial_equivalence: str = INIT_VERIFIED,
        require_initial_state: bool = True,
        outcome_resolver: Optional[Any] = None,
        incomplete: bool = False,
    ) -> None:
        self.outcomes_by_kind = dict(outcomes_by_kind or {})
        self.unsupported_kinds = set(unsupported_kinds or ())
        self.force_error = force_error
        self.initial_equivalence = initial_equivalence
        self.require_initial_state = require_initial_state
        self.outcome_resolver = outcome_resolver
        self.incomplete = incomplete
        self.last_request: Optional[CounterfactualReplayRequest] = None

    def supports(self, intervention: ReplayIntervention) -> bool:
        if intervention.kind in self.unsupported_kinds or intervention.kind == INT_UNSUPPORTED:
            return False
        if intervention.limitations and "AMBIGUOUS" in " ".join(intervention.limitations):
            return False
        return True

    def execute(self, request: CounterfactualReplayRequest) -> ExecutableReplayResult:
        self.last_request = request
        intervention = request.intervention
        result = ExecutableReplayResult(
            cause_id=request.cause_id,
            symbolic_evidence_method=request.symbolic_evidence_method,
            provenance=["IN_MEMORY_EXECUTOR"],
        )
        if self.force_error:
            result.replay_started = True
            result.replay_validation = VAL_EXECUTION_ERROR
            result.limitations.append("forced_execution_error")
            return result
        if not self.supports(intervention):
            result.supported = False
            result.replay_validation = VAL_UNSUPPORTED
            result.limitations.extend(intervention.limitations or ["unsupported_by_executor"])
            return result
        result.supported = True
        result.replay_started = True
        if self.require_initial_state and request.initial_state is None:
            result.initial_state_equivalence = INIT_UNVERIFIED
            result.replay_validation = VAL_INCONCLUSIVE
            result.limitations.append("missing_initial_state")
            return result
        result.initial_state_equivalence = self.initial_equivalence
        result.intervention_applied = True
        if self.incomplete:
            result.replay_completed = False
            result.mission_outcome = None
            result.replay_validation = VAL_INCONCLUSIVE
            result.limitations.append("partial_or_timeout")
            return result
        result.replay_completed = True
        if callable(self.outcome_resolver):
            outcome = self.outcome_resolver(request)
        else:
            outcome = self.outcomes_by_kind.get(intervention.kind, OUTCOME_SUCCESS)
        result.runtime_outcome = outcome
        result.mission_outcome = outcome
        result.btrace_outcome = outcome
        result.outcome_alignment = True
        if intervention.kind == INT_INSERT_BEHAVIOR:
            result.insertion_context = {
                "subject": intervention.subject,
                "insertion_before": intervention.insertion_before,
                "binding": dict(intervention.binding),
            }
        if intervention.kind == INT_REPLACE_BEHAVIOR:
            result.insertion_context = {
                "subject": intervention.subject,
                "replacement_behavior": intervention.replacement_behavior,
                "binding": dict(intervention.binding),
                "operation": "REPLACE",
                "inferred_not_planted_restore": True,
            }
        if intervention.kind == INT_REMOVE_NODE:
            meta = dict(intervention.metadata or {})
            result.insertion_context = {
                "subject": intervention.subject,
                "operation": "REMOVE",
                "parent_name": meta.get("parent_name"),
                "child_index": meta.get("child_index"),
                "inferred_not_planted_restore": True,
                "node_absent": True,
                "not_force_success": True,
            }
            result.metadata["remove_context"] = dict(result.insertion_context)
        if intervention.kind == INT_REBIND_PARAMETER:
            result.metadata["preserved_observed"] = dict(intervention.observed_binding)
            result.metadata["applied_parameters"] = dict(intervention.parameters)
        original = (request.metadata or {}).get("original_mission_outcome", OUTCOME_FAILURE)
        validation, conflict = classify_replay_outcome(
            original_outcome=str(original),
            replay_outcome=outcome,
            intervention_applied=True,
            initial_state_equivalence=result.initial_state_equivalence,
            supported=True,
            completed=True,
        )
        result.replay_validation = validation
        result.symbolic_replay_conflict = conflict
        result.mission_divergence = original != outcome
        return result


class ExecutableReplayAnalyzer:
    """Run executable replay for Phase-12 needs_stronger_validation causes."""

    def __init__(
        self,
        executor: Optional[CounterfactualExecutor] = None,
        *,
        also_replay_structural_controls: bool = False,
        control_cause_ids: Optional[Sequence[str]] = None,
        original_mission_outcome: Optional[str] = None,
        original_bt: Any = None,
        initial_state: Optional[Mapping[str, Any]] = None,
        mission_specification: Optional[Mapping[str, Any]] = None,
        hypotheses: Optional[Mapping[str, Any]] = None,
        counterfactuals_by_id: Optional[Mapping[str, Any]] = None,
        execution_limits: Optional[Mapping[str, Any]] = None,
        executor_metadata: Optional[Mapping[str, Any]] = None,
        original_tick_records: Optional[Sequence[Any]] = None,
        outcome_evaluator: Optional[MissionOutcomeEvaluator] = None,
        replay_context: Optional[ReplayContext] = None,
    ) -> None:
        ctx = replay_context
        self.executor = executor
        self.also_replay_structural_controls = also_replay_structural_controls
        self.control_cause_ids = set(control_cause_ids or [])
        self.original_mission_outcome = original_mission_outcome or (
            ctx.original_mission_outcome if ctx else None
        ) or OUTCOME_FAILURE
        self.original_bt = original_bt if original_bt is not None else (ctx.original_bt if ctx else None)
        self.initial_state = dict(initial_state) if initial_state else (
            dict(ctx.initial_state) if ctx and ctx.initial_state else None
        )
        self.mission_specification = dict(mission_specification or (
            ctx.mission_specification if ctx and ctx.mission_specification else {}
        ))
        self.hypotheses = dict(hypotheses or {})
        self.counterfactuals_by_id = dict(counterfactuals_by_id or {})
        self.execution_limits = dict(execution_limits or (
            ctx.execution_limits if ctx and ctx.execution_limits else {"loop_max": 40}
        ))
        self.executor_metadata = dict(executor_metadata or {})
        if ctx is not None:
            merged = dict(ctx.metadata or {})
            merged.update(self.executor_metadata)
            self.executor_metadata = merged
        if self.executor_metadata.get("replay_structural_controls"):
            self.also_replay_structural_controls = True
        self.original_tick_records = list(original_tick_records or (
            ctx.original_tick_records if ctx and ctx.original_tick_records else []
        ))
        self.outcome_evaluator = outcome_evaluator or default_outcome_evaluator()

    def analyze(self, ledger: CausalEvidenceLedger) -> ExecutableReplayAnalysis:
        out = ExecutableReplayAnalysis()
        if self.executor is None:
            out.analysis_available = False
            out.note = "No CounterfactualExecutor provided; replay skipped."
            out.metrics = self._metrics([])
            return out

        candidates = self._select_candidates(ledger)
        results: List[ExecutableReplayResult] = []
        for entry in candidates:
            intervention = translate_entry_to_intervention(
                entry,
                hypotheses=self.hypotheses,
                counterfactual_by_id=self.counterfactuals_by_id,
            )
            if self.original_bt is not None and intervention.kind in {INT_ORDER, INT_REACHABILITY}:
                from btrace.shared.sequence_order_intervention import (
                    enrich_intervention_with_sequence_plan,
                )

                intervention = enrich_intervention_with_sequence_plan(
                    intervention,
                    hyp_type=(entry.metadata or {}).get("hypothesis_type"),
                    tree=copy.deepcopy(self.original_bt),
                    control_context=(intervention.metadata or {}).get("sequence_control_context"),
                )
            request = CounterfactualReplayRequest(
                cause_id=entry.cause_id,
                intervention=intervention,
                original_bt=copy.deepcopy(self.original_bt),
                initial_state=copy.deepcopy(self.initial_state),
                mission_specification=dict(self.mission_specification),
                execution_limits=dict(self.execution_limits),
                metadata={
                    **self.executor_metadata,
                    "original_mission_outcome": self.original_mission_outcome,
                    "execution_mode": "COUNTERFACTUAL_REPLAY",
                    "original_tick_records": self.original_tick_records,
                    "hypothesis_type": (entry.metadata or {}).get("hypothesis_type"),
                    "structural_control": entry.cause_id in self.control_cause_ids
                    or (
                        self.also_replay_structural_controls
                        and entry.evidence_method == "STRUCTURAL_COUNTERFACTUAL"
                    ),
                },
                symbolic_evidence_method=entry.evidence_method,
                hypothesis_id=entry.hypothesis_id,
                hypothesis_type=(entry.metadata or {}).get("hypothesis_type"),
                causal_variables=list(entry.causal_variables),
            )
            try:
                if not self.executor.supports(intervention):
                    result = ExecutableReplayResult(
                        cause_id=entry.cause_id,
                        supported=False,
                        replay_validation=VAL_UNSUPPORTED,
                        symbolic_evidence_method=entry.evidence_method,
                        limitations=list(intervention.limitations)
                        or ["executor_does_not_support_intervention"],
                        provenance=["EXECUTABLE_REPLAY_ANALYZER"],
                    )
                else:
                    result = self.executor.execute(request)
                    from btrace.shared.replay_validation_semantics import (
                        finalize_executable_replay_result,
                    )

                    result = finalize_executable_replay_result(
                        result,
                        original_outcome=self.original_mission_outcome,
                    )
            except Exception as exc:  # pragma: no cover - adapter errors
                result = ExecutableReplayResult(
                    cause_id=entry.cause_id,
                    supported=True,
                    replay_started=True,
                    replay_validation=VAL_EXECUTION_ERROR,
                    symbolic_evidence_method=entry.evidence_method,
                    limitations=[f"execution_error:{type(exc).__name__}:{exc}"],
                    provenance=["EXECUTABLE_REPLAY_ANALYZER"],
                )
            if result.symbolic_evidence_method is None:
                result.symbolic_evidence_method = entry.evidence_method
            result.metadata.setdefault(
                "hypothesis_type", (entry.metadata or {}).get("hypothesis_type")
            )
            result.metadata.setdefault("intervention_kind", intervention.kind)
            result.metadata.setdefault(
                "structural_control", bool((request.metadata or {}).get("structural_control"))
            )
            if result.replay_validation == VAL_CONTRADICTS:
                result.symbolic_replay_conflict = True
            results.append(result)
            self._attach_to_entry(entry, result)

        out.results = results
        out.metrics = self._metrics(results)
        return out

    def _select_candidates(self, ledger: CausalEvidenceLedger) -> List[CausalEvidenceEntry]:
        by_id = {e.cause_id: e for e in ledger.entries}
        selected: List[CausalEvidenceEntry] = []
        seen = set()
        for cid in ledger.needs_stronger_validation:
            entry = by_id.get(cid)
            if entry is None or cid in seen:
                continue
            if entry.evidence_method in {EVIDENCE_CONTRACT, EVIDENCE_MULTI_STEP_CONTRACT} or entry.needs_stronger_validation:
                selected.append(entry)
                seen.add(cid)
        if self.also_replay_structural_controls or self.control_cause_ids:
            for entry in ledger.entries:
                if entry.cause_id in seen:
                    continue
                structural = entry.evidence_method == "STRUCTURAL_COUNTERFACTUAL"
                if entry.cause_id in self.control_cause_ids or (
                    self.also_replay_structural_controls
                    and entry.actual_cause
                    and structural
                ):
                    selected.append(entry)
                    seen.add(entry.cause_id)
        return selected

    def _attach_to_entry(self, entry: CausalEvidenceEntry, result: ExecutableReplayResult) -> None:
        """Add replay evidence without mutating AC truth fields."""
        entry.replay_validation = result.replay_validation
        entry.replay_outcome = result.mission_outcome
        entry.initial_state_equivalence = result.initial_state_equivalence
        entry.replay_trace_reference = (result.metadata or {}).get("replay_trace_reference")
        entry.symbolic_replay_conflict = bool(result.symbolic_replay_conflict)
        entry.metadata = dict(entry.metadata or {})
        entry.metadata["replay"] = {
            "replay_validation": result.replay_validation,
            "replay_outcome": result.mission_outcome,
            "runtime_outcome": result.runtime_outcome,
            "initial_state_equivalence": result.initial_state_equivalence,
            "intervention_applied": result.intervention_applied,
            "symbolic_evidence_method": result.symbolic_evidence_method,
            "replay_evidence_method": EVIDENCE_EXECUTABLE,
            "symbolic_replay_conflict": result.symbolic_replay_conflict,
            "limitations": list(result.limitations),
            "insertion_context": result.insertion_context,
        }
        if result.replay_validation == VAL_CONFIRMS:
            if EVIDENCE_EXECUTABLE not in entry.provenance:
                entry.provenance = list(entry.provenance) + [EVIDENCE_EXECUTABLE]
        if result.symbolic_replay_conflict:
            entry.metadata["symbolic_replay_conflict"] = True
            entry.metadata["reconciliation_status"] = REC_SYMBOLIC_REPLAY_CONTRADICTED
            # Phase-11 actual_cause is left unchanged for ablation history.

    def _metrics(self, results: Sequence[ExecutableReplayResult]) -> Dict[str, Any]:
        by_type: Dict[str, Dict[str, int]] = {}
        confirmed = contradicted = inconclusive = unsupported = errors = supported = 0
        init_v = init_p = init_u = 0
        structural_agree = structural_conflict = 0
        for r in results:
            if r.supported:
                supported += 1
            if r.replay_validation == VAL_CONFIRMS:
                confirmed += 1
            elif r.replay_validation == VAL_CONTRADICTS:
                contradicted += 1
            elif r.replay_validation == VAL_INCONCLUSIVE:
                inconclusive += 1
            elif r.replay_validation == VAL_UNSUPPORTED:
                unsupported += 1
            elif r.replay_validation == VAL_EXECUTION_ERROR:
                errors += 1
            if r.initial_state_equivalence == INIT_VERIFIED:
                init_v += 1
            elif r.initial_state_equivalence == INIT_PARTIAL:
                init_p += 1
            else:
                init_u += 1
            kind = str((r.metadata or {}).get("hypothesis_type") or "unknown")
            bucket = by_type.setdefault(
                kind,
                {"candidates": 0, "confirmed": 0, "contradicted": 0, "inconclusive": 0, "unsupported": 0},
            )
            bucket["candidates"] += 1
            if r.replay_validation == VAL_CONFIRMS:
                bucket["confirmed"] += 1
            elif r.replay_validation == VAL_CONTRADICTS:
                bucket["contradicted"] += 1
            elif r.replay_validation == VAL_INCONCLUSIVE:
                bucket["inconclusive"] += 1
            elif r.replay_validation == VAL_UNSUPPORTED:
                bucket["unsupported"] += 1
            if (r.metadata or {}).get("structural_control"):
                if r.replay_validation == VAL_CONFIRMS:
                    structural_agree += 1
                elif r.replay_validation == VAL_CONTRADICTS:
                    structural_conflict += 1
        return {
            "replay_candidates": len(results),
            "replay_supported": supported,
            "replay_confirmed": confirmed,
            "replay_contradicted": contradicted,
            "replay_inconclusive": inconclusive,
            "replay_unsupported": unsupported,
            "replay_execution_errors": errors,
            "by_cause_type": by_type,
            "initial_state_verified": init_v,
            "initial_state_partial": init_p,
            "initial_state_unverified": init_u,
            "symbolic_vs_replay_agreement": confirmed,
            "symbolic_vs_replay_conflict": contradicted,
            "structural_control_agreement": structural_agree,
            "structural_control_conflict": structural_conflict,
        }


def attach_replay_fields_to_ledger_dict(ledger: Dict[str, Any], analysis: ExecutableReplayAnalysis) -> Dict[str, Any]:
    """Return a ledger dict with replay metadata merged into matching entries."""
    out = copy.deepcopy(ledger)
    by_id = {r.cause_id: r for r in analysis.results}
    for entry in out.get("entries") or []:
        result = by_id.get(entry.get("cause_id"))
        if result is None:
            continue
        meta = dict(entry.get("metadata") or {})
        meta["replay"] = {
            "replay_validation": result.replay_validation,
            "replay_outcome": result.mission_outcome,
            "runtime_outcome": result.runtime_outcome,
            "initial_state_equivalence": result.initial_state_equivalence,
            "intervention_applied": result.intervention_applied,
            "symbolic_evidence_method": result.symbolic_evidence_method,
            "replay_evidence_method": EVIDENCE_EXECUTABLE,
            "symbolic_replay_conflict": result.symbolic_replay_conflict,
            "limitations": list(result.limitations),
            "insertion_context": result.insertion_context,
        }
        entry["metadata"] = meta
        entry["replay_validation"] = result.replay_validation
        entry["replay_outcome"] = result.mission_outcome
        entry["initial_state_equivalence"] = result.initial_state_equivalence
        entry["replay_trace_reference"] = None
        if result.replay_validation == VAL_CONFIRMS:
            prov = list(entry.get("provenance") or [])
            if EVIDENCE_EXECUTABLE not in prov:
                prov.append(EVIDENCE_EXECUTABLE)
            entry["provenance"] = prov
        if result.symbolic_replay_conflict:
            entry["symbolic_replay_conflict"] = True
    out["executable_replay_metrics"] = dict(analysis.metrics)
    return out
