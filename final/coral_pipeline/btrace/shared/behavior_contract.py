"""Behavior contracts and the provider interface.

The causal core depends on :class:`BehaviorContractProvider` only. Adapter
implementations live outside core.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Protocol, Sequence, Union

from btrace.shared.data_types import FailureNode
from btrace.shared.effect_commit import COMMIT_UNKNOWN, normalize_policy
from btrace.shared.state_model import StateEffect, StatePredicate

SOURCE_DECLARED = "DECLARED"
SOURCE_ADAPTER = "ADAPTER"
SOURCE_DECLARED_DOMAIN_MODEL = "DECLARED_DOMAIN_MODEL"
SOURCE_INFERRED = "INFERRED"
SOURCE_UNKNOWN = "UNKNOWN"

CONTRACT_SOURCES = frozenset(
    {
        SOURCE_DECLARED,
        SOURCE_ADAPTER,
        SOURCE_DECLARED_DOMAIN_MODEL,
        SOURCE_INFERRED,
        SOURCE_UNKNOWN,
    }
)

NodeRef = Union[str, FailureNode]


class ContractValidationError(ValueError):
    """Malformed contract or catalog."""


@dataclass
class BehaviorContract:
    """Declared requires/provides/reads/writes for one behavior.

    ``behavior_id`` is the stable BTRACE node identity (``FailureNode.node_name``).
    Fields may be empty. Observed runtime reads/writes are not stored here.
    """

    behavior_id: str
    requires: List[StatePredicate] = field(default_factory=list)
    provides: List[StateEffect] = field(default_factory=list)
    reads: List[str] = field(default_factory=list)
    writes: List[str] = field(default_factory=list)
    parameters: Dict[str, Any] = field(default_factory=dict)
    source: str = SOURCE_UNKNOWN
    effect_commit_policy: str = COMMIT_UNKNOWN
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.behavior_id, str) or not self.behavior_id:
            raise ContractValidationError("behavior_id must be a non-empty string")
        if self.source not in CONTRACT_SOURCES:
            raise ContractValidationError(f"invalid contract source: {self.source}")
        if not isinstance(self.parameters, dict):
            raise ContractValidationError("parameters must be a mapping")
        for key in self.parameters:
            if not isinstance(key, str):
                raise ContractValidationError("parameter keys must be strings")
        self.requires = list(self.requires or [])
        self.provides = list(self.provides or [])
        self.reads = [str(k) for k in (self.reads or [])]
        self.writes = [str(k) for k in (self.writes or [])]
        self.metadata = dict(self.metadata or {})
        self.effect_commit_policy = normalize_policy(self.effect_commit_policy)
        for pred in self.requires:
            if not isinstance(pred, StatePredicate):
                raise ContractValidationError("requires entries must be StatePredicate")
        for effect in self.provides:
            if not isinstance(effect, StateEffect):
                raise ContractValidationError("provides entries must be StateEffect")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "behavior_id": self.behavior_id,
            "requires": [item.to_dict() for item in self.requires],
            "provides": [item.to_dict() for item in self.provides],
            "reads": list(self.reads),
            "writes": list(self.writes),
            "parameters": dict(self.parameters),
            "source": self.source,
            "effect_commit_policy": self.effect_commit_policy,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "BehaviorContract":
        return cls(
            behavior_id=str(payload["behavior_id"]),
            requires=[StatePredicate.from_dict(p) for p in payload.get("requires") or []],
            provides=[StateEffect.from_dict(p) for p in payload.get("provides") or []],
            reads=list(payload.get("reads") or []),
            writes=list(payload.get("writes") or []),
            parameters=dict(payload.get("parameters") or {}),
            source=str(payload.get("source") or SOURCE_UNKNOWN),
            effect_commit_policy=str(payload.get("effect_commit_policy") or COMMIT_UNKNOWN),
            metadata=dict(payload.get("metadata") or {}),
        )


def _behavior_id(node: NodeRef) -> str:
    if isinstance(node, FailureNode):
        return node.node_name
    return str(node)


class BehaviorContractProvider(Protocol):
    """Causal core depends on this interface, never an adapter class."""

    def get_contract(self, node: NodeRef) -> Optional[BehaviorContract]:
        ...


class InMemoryBehaviorContractProvider:
    """Fake provider for core tests. No external runtime."""

    def __init__(self) -> None:
        self._contracts: Dict[str, BehaviorContract] = {}
        self._catalogue: Dict[str, BehaviorContract] = {}

    def add(self, contract: BehaviorContract) -> None:
        validate_contract(contract)
        if contract.behavior_id in self._contracts:
            raise ContractValidationError(
                f"duplicate behavior_id: {contract.behavior_id}"
            )
        self._contracts[contract.behavior_id] = contract

    def add_catalogue(self, contract: BehaviorContract) -> None:
        """Register a semantic producer/consumer that may be absent from the BT."""
        validate_contract(contract)
        self._catalogue[contract.behavior_id] = contract

    def get_contract(self, node: NodeRef) -> Optional[BehaviorContract]:
        return self._contracts.get(_behavior_id(node))

    def iter_catalogue(self) -> List[BehaviorContract]:
        merged = dict(self._catalogue)
        merged.update(self._contracts)
        return list(merged.values())

    def __len__(self) -> int:
        return len(self._contracts)


def validate_contract(contract: BehaviorContract) -> None:
    """Raise if a single contract is malformed. Empty reads/writes is valid."""
    if not isinstance(contract, BehaviorContract):
        raise ContractValidationError("not a BehaviorContract")
    contract.__post_init__()


def validate_catalog(contracts: Sequence[BehaviorContract]) -> None:
    seen: Dict[str, int] = {}
    for contract in contracts:
        validate_contract(contract)
        seen[contract.behavior_id] = seen.get(contract.behavior_id, 0) + 1
    dupes = [bid for bid, count in seen.items() if count > 1]
    if dupes:
        raise ContractValidationError(f"duplicate behavior_id: {dupes}")


def collect_contracts(
    provider: Optional[BehaviorContractProvider],
    nodes: Iterable[NodeRef],
) -> List[BehaviorContract]:
    if provider is None:
        return []
    out: List[BehaviorContract] = []
    seen = set()
    for node in nodes:
        contract = provider.get_contract(node)
        if contract is None:
            continue
        if contract.behavior_id in seen:
            continue
        seen.add(contract.behavior_id)
        out.append(contract)
    return out


def overlay_declared_vs_observed(
    structure_map: Mapping[str, FailureNode],
    contracts: Sequence[BehaviorContract],
) -> List[Dict[str, Any]]:
    """Pair observed structure-map access with declared contract access.

    Does not merge the two lists into ``FailureNode.blackboard_reads``.
    """
    by_id = {c.behavior_id: c for c in contracts}
    rows: List[Dict[str, Any]] = []
    for name, node in structure_map.items():
        contract = by_id.get(name)
        rows.append(
            {
                "behavior_id": name,
                "observed_reads": list(node.blackboard_reads or []),
                "observed_writes": list(node.blackboard_writes or []),
                "declared_requires": (
                    [p.key for p in contract.requires] if contract else []
                ),
                "declared_provides": (
                    [e.key for e in contract.provides] if contract else []
                ),
                "declared_reads": list(contract.reads) if contract else [],
                "declared_writes": list(contract.writes) if contract else [],
                "has_contract": contract is not None,
            }
        )
    return rows


def summarize_contract_coverage(
    structure_map: Mapping[str, FailureNode],
    contracts: Sequence[BehaviorContract],
) -> Dict[str, Any]:
    with_contract = {c.behavior_id for c in contracts}
    n_nodes = len(structure_map)
    n_with = sum(1 for name in structure_map if name in with_contract)
    return {
        "behavior_count": n_nodes,
        "with_contract": n_with,
        "without_contract": n_nodes - n_with,
        "requires_count": sum(len(c.requires) for c in contracts),
        "provides_count": sum(len(c.provides) for c in contracts),
        "reads_count": sum(len(c.reads) for c in contracts),
        "writes_count": sum(len(c.writes) for c in contracts),
        "by_source": _count_by(contracts, lambda c: c.source),
    }


def _count_by(contracts: Sequence[BehaviorContract], key_fn) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for contract in contracts:
        key = str(key_fn(contract))
        out[key] = out.get(key, 0) + 1
    return out
