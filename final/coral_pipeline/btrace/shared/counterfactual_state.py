"""Counterfactual-only node status model.

Runtime traces still use SUCCESS / FAILURE / RUNNING. UNKNOWN and
NOT_EXECUTED exist only in structural counterfactual reasoning.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

SUCCESS = "SUCCESS"
FAILURE = "FAILURE"
RUNNING = "RUNNING"
UNKNOWN = "UNKNOWN"
NOT_EXECUTED = "NOT_EXECUTED"

COUNTERFACTUAL_STATUSES = frozenset(
    {SUCCESS, FAILURE, RUNNING, UNKNOWN, NOT_EXECUTED}
)

METHOD_STRUCTURAL = "STRUCTURAL"
METHOD_SYMBOLIC_STATE = "SYMBOLIC_STATE"
METHOD_SYMBOLIC_STRUCTURAL_REPAIR = "SYMBOLIC_STRUCTURAL_REPAIR"
METHOD_UNSUPPORTED = "UNSUPPORTED"
METHOD_EXECUTABLE_REPLAY = "EXECUTABLE_REPLAY"

TAXONOMY_MISSION_SUCCESS = "MISSION_SUCCESS"
TAXONOMY_MISSION_FAILURE = "MISSION_FAILURE"
TAXONOMY_COUNTERFACTUAL_UNKNOWN = "COUNTERFACTUAL_UNKNOWN"
TAXONOMY_COUNTERFACTUAL_RUNNING = "COUNTERFACTUAL_RUNNING"
TAXONOMY_INTERVENTION_NOT_APPLICABLE = "INTERVENTION_NOT_APPLICABLE"
TAXONOMY_UNSUPPORTED_INTERVENTION = "UNSUPPORTED_INTERVENTION"

PARALLEL_ALL_SUCCESS = "ALL_SUCCESS"
PARALLEL_ONE_SUCCESS = "ONE_SUCCESS"
PARALLEL_SUCCESS_THRESHOLD = "SUCCESS_THRESHOLD"
PARALLEL_FAILURE_THRESHOLD = "FAILURE_THRESHOLD"


@dataclass
class CounterfactualNodeState:
    node_name: str
    status: str
    observed: bool = False
    intervened: bool = False
    frozen: bool = False
    executed: bool = False
    reachable: bool = False
    node_type: Optional[str] = None
    observed_status: Optional[str] = None


@dataclass
class SetNodeOutcome:
    """Force an existing represented node to a given counterfactual status."""

    node_name: str
    status: str = SUCCESS


@dataclass
class FreezeNode:
    """Hold a node at a fixed status (HP contingency W)."""

    node_name: str
    status: str


@dataclass
class ParallelPolicy:
    kind: str = PARALLEL_ALL_SUCCESS
    success_threshold: Optional[int] = None
    failure_threshold: Optional[int] = None
