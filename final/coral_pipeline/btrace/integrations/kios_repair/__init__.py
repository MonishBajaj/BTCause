"""
K1 — Neutral BTRACE → kios-main repair interface (orchestration side only).

This package is NOT part of frozen BTRACE causal inference and does NOT
invoke ORIGINAL_KIOS_MAIN repair. It only:

  * adapts frozen BTRACE diagnosis artifacts into CausalDiagnosisPackage
  * filters POSSIBLE vs CONTRADICTED vs NO TARGET
  * builds ORIGINAL vs BTRACE_ASSISTED KiosRepairContext
  * defines RepairProposal / RepairValidationResult contracts
  * renders status-preserving natural-language guidance

Runtime counterfactual execution remains in ``btrace.integrations.kios``.
"""

from btrace.integrations.kios_repair.context import (
    ARM_ASSISTED,
    ARM_BTRACE_ONLY,
    ARM_ORIGINAL,
    KiosRepairContext,
    build_assisted_context,
    build_original_context,
    to_iterative_prompt_payload,
)
from btrace.integrations.kios_repair.diagnosis_adapter import (
    build_causal_diagnosis_package,
    load_scenario_artifacts,
)
from btrace.integrations.kios_repair.dto import (
    SCHEMA_VERSION,
    CausalCandidate,
    CausalDiagnosisPackage,
    ExecutionNodeContext,
    RepairProposal,
    RepairValidationResult,
)
from btrace.integrations.kios_repair.guidance import (
    AssistedAuthority,
    resolve_assisted_authority,
    render_causal_guidance,
)
from btrace.integrations.kios_repair.possible_filter import select_possible_root_causes
from btrace.integrations.kios_repair.repairability import classify_repairability
from btrace.integrations.kios_repair.tree_utils import fingerprint_tree, structural_diff
from btrace.integrations.kios_repair.validation import validate_causal_diagnosis_package

__all__ = [
    "ARM_ASSISTED",
    "ARM_BTRACE_ONLY",
    "ARM_ORIGINAL",
    "AssistedAuthority",
    "CausalCandidate",
    "CausalDiagnosisPackage",
    "ExecutionNodeContext",
    "KiosRepairContext",
    "RepairProposal",
    "RepairValidationResult",
    "SCHEMA_VERSION",
    "build_assisted_context",
    "build_causal_diagnosis_package",
    "build_original_context",
    "classify_repairability",
    "fingerprint_tree",
    "load_scenario_artifacts",
    "render_causal_guidance",
    "resolve_assisted_authority",
    "select_possible_root_causes",
    "structural_diff",
    "to_iterative_prompt_payload",
    "validate_causal_diagnosis_package",
]
