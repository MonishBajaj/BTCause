"""Descriptive semantic-capability metadata. Not used for causal decisions."""

from __future__ import annotations

from typing import Any, Dict, Mapping, Optional, Sequence

from btrace.shared.behavior_contract import BehaviorContractProvider, collect_contracts
from btrace.shared.data_types import FailureNode, TickRecord
from btrace.shared.domain_catalogue import DomainBehaviorCatalogue
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.effect_commit import COMMIT_UNKNOWN, collect_commits

LEVEL_TRACE_ONLY = "TRACE_ONLY"
LEVEL_STATE_AWARE = "STATE_AWARE"
LEVEL_CONTRACT_AWARE = "CONTRACT_AWARE"
LEVEL_WORLD_MODEL_AWARE = "WORLD_MODEL_AWARE"


def detect_semantic_capabilities(
    *,
    tick_records: Optional[Sequence[TickRecord]] = None,
    structure_map: Optional[Mapping[str, FailureNode]] = None,
    behavior_contract_provider: Optional[BehaviorContractProvider] = None,
    state_view: Optional[ExecutionStateView] = None,
    world_model: bool = False,
    counterfactual_executor: bool = False,
    domain_catalogue: Optional[DomainBehaviorCatalogue] = None,
) -> Dict[str, Any]:
    records = list(tick_records or [])
    has_snapshots = bool(state_view is not None) or any(
        (rec.blackboard_state or rec.blackboard_updates) for rec in records
    )
    contracts = collect_contracts(
        behavior_contract_provider, (structure_map or {}).values()
    )
    has_contracts = bool(contracts)
    has_catalogue = domain_catalogue is not None and bool(domain_catalogue.iter_behaviors())
    commits = collect_commits(records)
    known_policy = any(
        getattr(c, "effect_commit_policy", COMMIT_UNKNOWN) not in (None, COMMIT_UNKNOWN)
        for c in contracts
    )
    if world_model:
        level = LEVEL_WORLD_MODEL_AWARE
    elif has_contracts:
        level = LEVEL_CONTRACT_AWARE
    elif has_snapshots:
        level = LEVEL_STATE_AWARE
    else:
        level = LEVEL_TRACE_ONLY
    return {
        "level": level,
        "state_snapshots": has_snapshots,
        "behavior_contracts": has_contracts,
        "tree_contracts": has_contracts,
        "domain_catalogue": has_catalogue,
        "effect_commit_semantics": known_policy,
        "effect_commit_events": bool(commits),
        "world_model": bool(world_model),
        "counterfactual_executor": bool(counterfactual_executor),
        "consumed_by_hp": False,
    }
