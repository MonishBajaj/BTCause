"""K1 neutral DTOs — JSON-serializable, schema-versioned, no live object pointers."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

SCHEMA_VERSION = "k1.1.0"
STRUCTURAL_EXTENSION_KEY = "structural_interventions"

# Evaluation-only keys that must never enter CausalDiagnosisPackage
FORBIDDEN_ORACLE_KEYS = frozenset(
    {
        "expected_root_cause",
        "planted_mutation",
        "oracle_blame",
        "ground_truth_repair",
        "reference_tree",
        "expected_repair",
    }
)

# Package final status (binary: has selected primary vs abstention)
FINAL_CONFIRMED = "CONFIRMED"
FINAL_UNKNOWN = "UNKNOWN"

# Candidate causal_status
STATUS_CONFIRMED = "CONFIRMED"
STATUS_POSSIBLE = "POSSIBLE"
STATUS_POSSIBLE_UNCONFIRMED = "POSSIBLE_UNCONFIRMED"
STATUS_INCONCLUSIVE = "INCONCLUSIVE"
STATUS_CONTRADICTED = "CONTRADICTED"

# Adapter-only guidance reasons (not BTRACE causal statuses)
GUIDANCE_SYMBOLIC_NOT_CONFIRMED = (
    "SYMBOLIC_CAUSAL_TEST_NOT_CONFIRMED_NO_EXECUTABLE_CONTRADICTION"
)
GUIDANCE_INCONCLUSIVE = "SYMBOLIC_CAUSAL_TEST_INCONCLUSIVE"

# Repairability
REPAIR_DIRECT = "DIRECTLY_REPAIRABLE"
REPAIR_HINT = "REPAIR_HINT_ONLY"
REPAIR_CF_ONLY = "COUNTERFACTUAL_ONLY"
REPAIR_NONE = "NO_REPAIR_HINT"

# Experiment arms
SOURCE_ORIGINAL = "ORIGINAL_KIOS_MAIN"
SOURCE_ASSISTED = "BTRACE_ASSISTED_KIOS"

GUIDANCE_CONFIRMED = "CONFIRMED"
GUIDANCE_POSSIBLE = "POSSIBLE"
GUIDANCE_NONE = "NONE"

PROVENANCE_RUNTIME = "RUNTIME_EXECUTION"
PROVENANCE_BTRACE = "BTRACE_DIAGNOSIS"


def _to_jsonable(obj: Any) -> Any:
    if hasattr(obj, "to_dict"):
        return obj.to_dict()
    if isinstance(obj, list):
        return [_to_jsonable(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _to_jsonable(v) for k, v in obj.items()}
    return obj


@dataclass
class ExecutionNodeContext:
    """Where the BT visibly failed/stopped — execution context, not causal authority."""

    name: Optional[str] = None
    identifier: Optional[Any] = None
    node_type: Optional[str] = None
    status: Optional[str] = None
    summary: Optional[str] = None
    tick: Optional[int] = None
    structural_path: Optional[str] = None
    raw: Dict[str, Any] = field(default_factory=dict)
    provenance: str = PROVENANCE_RUNTIME

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "identifier": self.identifier,
            "node_type": self.node_type,
            "status": self.status,
            "summary": self.summary,
            "tick": self.tick,
            "structural_path": self.structural_path,
            "raw": dict(self.raw or {}),
            "provenance": self.provenance,
        }

    @classmethod
    def from_failed_node_dict(cls, node: Optional[Dict[str, Any]]) -> Optional["ExecutionNodeContext"]:
        if not node:
            return None
        name = node.get("name")
        node_type = None
        if isinstance(name, str) and ":" in name:
            node_type = name.split(":", 1)[0].strip()
        return cls(
            name=name,
            identifier=node.get("identifier"),
            node_type=node_type,
            status=node.get("status"),
            summary=node.get("summary"),
            tick=node.get("tick"),
            structural_path=node.get("structural_path"),
            raw=dict(node),
            provenance=PROVENANCE_RUNTIME,
        )


@dataclass
class CausalCandidate:
    """One causal explanation — confirmed, possible, inconclusive, or contradicted."""

    hypothesis_id: Optional[str] = None
    hypothesis_type: Optional[str] = None
    cause_type: Optional[str] = None
    subject: Optional[str] = None
    implicated_node: Optional[str] = None
    implicated_state: Optional[str] = None
    observed_value: Optional[str] = None
    counterfactual_value: Optional[str] = None
    binding: Dict[str, Any] = field(default_factory=dict)
    producer: Optional[str] = None
    consumer: Optional[str] = None
    supporting_gap_ids: List[str] = field(default_factory=list)
    causal_status: str = STATUS_POSSIBLE
    btrace_causal_status: Optional[str] = None
    guidance_reason: Optional[str] = None
    validated_intervention_kind: Optional[str] = None
    validated_intervention_payload: Dict[str, Any] = field(default_factory=dict)
    repairability: str = REPAIR_NONE
    evidence_summary: str = ""
    limitations: List[str] = field(default_factory=list)
    provenance: List[str] = field(default_factory=list)
    cause_id: Optional[str] = None
    display: Optional[str] = None
    replay_status: Optional[str] = None
    execution_validation: Optional[str] = None
    selection_eligibility: Optional[str] = None
    actual_proposition: Optional[str] = None
    counterfactual_repair: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "hypothesis_id": self.hypothesis_id,
            "hypothesis_type": self.hypothesis_type,
            "cause_type": self.cause_type,
            "subject": self.subject,
            "implicated_node": self.implicated_node,
            "implicated_state": self.implicated_state,
            "observed_value": self.observed_value,
            "counterfactual_value": self.counterfactual_value,
            "binding": dict(self.binding or {}),
            "producer": self.producer,
            "consumer": self.consumer,
            "supporting_gap_ids": list(self.supporting_gap_ids or []),
            "causal_status": self.causal_status,
            "btrace_causal_status": self.btrace_causal_status,
            "guidance_reason": self.guidance_reason,
            "validated_intervention_kind": self.validated_intervention_kind,
            "validated_intervention_payload": dict(self.validated_intervention_payload or {}),
            "repairability": self.repairability,
            "evidence_summary": self.evidence_summary,
            "limitations": list(self.limitations or []),
            "provenance": list(self.provenance or []),
            "cause_id": self.cause_id,
            "display": self.display,
            "replay_status": self.replay_status,
            "execution_validation": self.execution_validation,
            "selection_eligibility": self.selection_eligibility,
            "actual_proposition": self.actual_proposition,
            "counterfactual_repair": self.counterfactual_repair,
        }


@dataclass
class CausalDiagnosisPackage:
    """BTRACE → repair interface package. Does not require a confirmed cause."""

    diagnosis_id: str
    trace_run_id: Optional[str]
    final_status: str
    confirmed_root_cause: Optional[CausalCandidate]
    possible_root_causes: List[CausalCandidate]
    excluded_root_causes: List[CausalCandidate]
    failed_execution_node: Optional[ExecutionNodeContext]
    limitations: List[str] = field(default_factory=list)
    provenance: List[str] = field(default_factory=list)
    schema_version: str = SCHEMA_VERSION
    primary_root_cause_v2: Optional[str] = None
    validation_class: Optional[str] = None
    causal_guidance_available: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)
    structural_interventions: List[Any] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "diagnosis_id": self.diagnosis_id,
            "trace_run_id": self.trace_run_id,
            "final_status": self.final_status,
            "confirmed_root_cause": (
                self.confirmed_root_cause.to_dict() if self.confirmed_root_cause else None
            ),
            "possible_root_causes": [c.to_dict() for c in self.possible_root_causes],
            "excluded_root_causes": [c.to_dict() for c in self.excluded_root_causes],
            "failed_execution_node": (
                self.failed_execution_node.to_dict() if self.failed_execution_node else None
            ),
            "limitations": list(self.limitations or []),
            "provenance": list(self.provenance or []),
            "schema_version": self.schema_version,
            "primary_root_cause_v2": self.primary_root_cause_v2,
            "validation_class": self.validation_class,
            "causal_guidance_available": self.causal_guidance_available,
            "metadata": dict(self.metadata or {}),
            "structural_interventions": [_to_jsonable(x) for x in self.structural_interventions],
        }


@dataclass
class RepairProposal:
    """Future kios-main repair output contract (K1 defines only; not produced by live LLM)."""

    repair_id: str
    source: str
    diagnosis_id: Optional[str] = None
    guidance_status: str = GUIDANCE_NONE
    addressed_causal_candidate_ids: List[str] = field(default_factory=list)
    original_tree_fingerprint: Optional[str] = None
    repaired_tree: Optional[Dict[str, Any]] = None
    operations: List[Dict[str, Any]] = field(default_factory=list)
    rationale: str = ""
    attempts: int = 0
    provenance: List[str] = field(default_factory=list)
    schema_version: str = SCHEMA_VERSION
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RepairValidationResult:
    """Future repair execution validation. Must never mutate BTRACE final_status."""

    repair_id: str
    execution_id: Optional[str] = None
    mission_result: Optional[str] = None
    success: bool = False
    trace_reference: Optional[str] = None
    final_world_state: Optional[Dict[str, Any]] = None
    attempts: int = 0
    failure_reason: Optional[str] = None
    edit_metrics: Dict[str, Any] = field(default_factory=dict)
    provenance: List[str] = field(default_factory=list)
    schema_version: str = SCHEMA_VERSION
    # Explicit non-feedback marker for audits
    updates_btrace_diagnosis: bool = False

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["updates_btrace_diagnosis"] = False
        return d


@dataclass
class AttemptLogRecord:
    """Future attempt log contract (no secrets)."""

    attempt_index: int
    experiment_arm: str
    diagnosis_id: Optional[str] = None
    causal_candidate_ids_supplied: List[str] = field(default_factory=list)
    input_tree_fingerprint: Optional[str] = None
    failed_node_name: Optional[str] = None
    world_fingerprint: Optional[str] = None
    prompt_fingerprint: Optional[str] = None
    model_response_fingerprint: Optional[str] = None
    output_tree_fingerprint: Optional[str] = None
    execution_result: Optional[str] = None
    schema_version: str = SCHEMA_VERSION

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
