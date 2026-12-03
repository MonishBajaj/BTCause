"""Frozen BTRACE / Registry module boundary map (R0 documentation as data).

Does not hard-code content hashes. Tests assert import isolation and that
production causal modules are not edited by R0 work.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List

_CORAL = Path(__file__).resolve().parents[2]
_BTRACE = _CORAL / "btrace"
_REGISTRY = _CORAL / "bt_registry"


@dataclass(frozen=True)
class ModuleBoundary:
    module: str
    path: str
    responsibility: str
    allowed_future_modification: str
    frozen: bool
    registry_related: bool
    btrace_related: bool


# Production causal core — FROZEN for Registry track.
FROZEN_CAUSAL_MODULES: tuple[ModuleBoundary, ...] = (
    ModuleBoundary(
        "btrace.shared.causal_gap / causal_gap_analyzer",
        "btrace/shared/causal_gap.py;btrace/shared/causal_gap_analyzer.py",
        "Causal gap detection from execution evidence",
        "NO — additive adapters only outside core",
        True,
        False,
        True,
    ),
    ModuleBoundary(
        "btrace.shared.semantic_fault",
        "btrace/shared/semantic_fault.py",
        "Semantic hypothesis generation",
        "NO",
        True,
        False,
        True,
    ),
    ModuleBoundary(
        "btrace.shared.hypothesis_intervention",
        "btrace/shared/hypothesis_intervention.py",
        "Hypothesis-specific intervention planning + admissibility",
        "NO",
        True,
        False,
        True,
    ),
    ModuleBoundary(
        "btrace.shared.semantic_counterfactual",
        "btrace/shared/semantic_counterfactual.py",
        "Symbolic counterfactual evaluation",
        "NO",
        True,
        False,
        True,
    ),
    ModuleBoundary(
        "btrace.shared.counterfactual_escalation / executable_replay",
        "btrace/shared/counterfactual_escalation.py;btrace/shared/executable_replay.py",
        "Replay escalation decisions",
        "NO",
        True,
        False,
        True,
    ),
    ModuleBoundary(
        "btrace.shared.semantic_causality",
        "btrace/shared/semantic_causality.py",
        "Semantic AC1/AC2/AC3 actual-cause evaluation",
        "NO",
        True,
        False,
        True,
    ),
    ModuleBoundary(
        "btrace.shared.causal_evidence",
        "btrace/shared/causal_evidence.py",
        "CausalEvidenceLedger",
        "NO",
        True,
        False,
        True,
    ),
    ModuleBoundary(
        "btrace.shared.final_causal_diagnosis",
        "btrace/shared/final_causal_diagnosis.py",
        "Topology-first final root-cause diagnosis",
        "NO",
        True,
        False,
        True,
    ),
    ModuleBoundary(
        "btrace.shared.structural_tree_ops / structural_constraint",
        "btrace/shared/structural_tree_ops.py;btrace/shared/structural_constraint.py",
        "Structural interventions (REPLACE/REMOVE/INSERT)",
        "NO",
        True,
        False,
        True,
    ),
    ModuleBoundary(
        "btrace.shared.temporal_counterfactual",
        "btrace/shared/temporal_counterfactual.py",
        "Temporal / mid-run interventions",
        "NO",
        True,
        False,
        True,
    ),
    ModuleBoundary(
        "btrace.shared.domain_catalogue / behavior_contract",
        "btrace/shared/domain_catalogue.py;btrace/shared/behavior_contract.py",
        "Declared domain semantics (SoT for contracts)",
        "ADDITIVE provider interface only; do not replace with Registry trees",
        True,
        False,
        True,
    ),
    ModuleBoundary(
        "btrace.shared.requirement_graph",
        "btrace/shared/requirement_graph.py",
        "Requirement/dependency reasoning",
        "NO",
        True,
        False,
        True,
    ),
    ModuleBoundary(
        "btrace.shared.semantic_frontier / behavior_role / producer_role_disambiguation",
        "btrace/shared/semantic_frontier.py;btrace/shared/behavior_role.py;"
        "btrace/shared/producer_role_disambiguation.py",
        "Context / role disambiguation",
        "NO",
        True,
        False,
        True,
    ),
)

REGISTRY_MODULES: tuple[ModuleBoundary, ...] = (
    ModuleBoundary(
        "bt_registry.shared.data_types",
        "bt_registry/shared/data_types.py",
        "BTCard / ExecutionRecord schema",
        "YES — schema/provenance cleanup allowed in later R phases",
        False,
        True,
        False,
    ),
    ModuleBoundary(
        "bt_registry.store",
        "bt_registry/store/registry_store.py;bt_registry/store/tree_storage.py",
        "JSON card + BTML filesystem persistence",
        "YES — storage/provenance improvements",
        False,
        True,
        False,
    ),
    ModuleBoundary(
        "bt_registry.semantic.candidate_discovery",
        "bt_registry/semantic/candidate_discovery.py",
        "R4 RegistryDiscoveryCatalogue — gap-first producer merge (orchestration wrap)",
        "YES — discovery only; must not alter AC/final",
        False,
        True,
        False,
    ),
    ModuleBoundary(
        "bt_registry.semantic.provider",
        "bt_registry/semantic/provider.py;bt_registry/semantic/catalogue_provider.py;"
        "bt_registry/semantic/registry_provider.py;bt_registry/semantic/provider_audit.py",
        "R3 BehaviorKnowledgeProvider adapters (catalogue + Registry); not routed to causal core",
        "YES — R4 may route catalogue-only; Registry active candidates later",
        False,
        True,
        False,
    ),
    ModuleBoundary(
        "bt_registry.semantic",
        "bt_registry/semantic/",
        "Behavior-level semantic knowledge (R2) — contracts DTO, indexes, import",
        "YES — Registry-side only; must not feed diagnosis until later phases",
        False,
        True,
        False,
    ),
    ModuleBoundary(
        "bt_registry.matching.structural",
        "bt_registry/matching/structural.py",
        "Goal Jaccard + historical ranking (planning retrieval)",
        "YES — planning-only; must not feed diagnosis",
        False,
        True,
        False,
    ),
    ModuleBoundary(
        "bt_registry.retriever",
        "bt_registry/retriever.py",
        "get_or_plan_tree planning front-end",
        "YES — planning path only",
        False,
        True,
        False,
    ),
    ModuleBoundary(
        "bt_registry.adapters.vh_symbolic_adapter",
        "bt_registry/adapters/vh_symbolic_adapter.py",
        "VH registration; uses structure_map_from_btml for signatures only",
        "YES — keep coupling utility-only",
        False,
        True,
        True,  # weak util import from btrace integrations
    ),
    ModuleBoundary(
        "bt_registry.feedback.writeback",
        "bt_registry/feedback/writeback.py",
        "Execution outcome writeback (includes optional root_cause)",
        "YES — quarantine diagnosis fields in later phase",
        False,
        True,
        False,
    ),
    ModuleBoundary(
        "bt_registry.safety",
        "bt_registry/safety/",
        "R0 OFF/PASSIVE mode + forbidden-flow firewall",
        "YES — R0 safety layer",
        False,
        True,
        False,
    ),
)

# Relative paths under coral_pipeline/btrace/shared that R0 must not modify.
FROZEN_SHARED_RELPATHS: tuple[str, ...] = (
    "causal_gap.py",
    "causal_gap_analyzer.py",
    "semantic_fault.py",
    "hypothesis_intervention.py",
    "semantic_counterfactual.py",
    "counterfactual_escalation.py",
    "executable_replay.py",
    "semantic_causality.py",
    "causal_evidence.py",
    "final_causal_diagnosis.py",
    "structural_tree_ops.py",
    "structural_constraint.py",
    "temporal_counterfactual.py",
    "domain_catalogue.py",
    "behavior_contract.py",
    "requirement_graph.py",
    "semantic_frontier.py",
    "behavior_role.py",
    "producer_role_disambiguation.py",
)


def frozen_shared_paths() -> List[Path]:
    return [_BTRACE / "shared" / name for name in FROZEN_SHARED_RELPATHS]


def boundary_table() -> List[Dict[str, Any]]:
    return [asdict(row) for row in (FROZEN_CAUSAL_MODULES + REGISTRY_MODULES)]


def coral_root() -> Path:
    return _CORAL
