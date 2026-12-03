"""BehaviorKnowledgeProvider — read-only semantic knowledge interface (R3).

BTRACE may later consume this without knowing whether knowledge came from
DomainBehaviorCatalogue, Registry, or another source. R3 does **not** route
causal diagnosis through Registry.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Protocol, Sequence, runtime_checkable

from btrace.shared.behavior_contract import BehaviorContract
from btrace.shared.domain_catalogue import CatalogueEntry
from btrace.shared.state_model import StatePredicate

# ---------------------------------------------------------------------------
# Modes (R3). REGISTRY_ACTIVE is intentionally absent.
# ---------------------------------------------------------------------------

MODE_DIRECT_CATALOGUE = "DIRECT_CATALOGUE"
MODE_CATALOGUE_PROVIDER = "CATALOGUE_PROVIDER"
MODE_REGISTRY_PASSIVE_PROVIDER = "REGISTRY_PASSIVE_PROVIDER"

PROVIDER_MODES = frozenset(
    {
        MODE_DIRECT_CATALOGUE,
        MODE_CATALOGUE_PROVIDER,
        MODE_REGISTRY_PASSIVE_PROVIDER,
    }
)

# Future authority order (documentation / audit only in R3)
SOURCE_PRIORITY = (
    "declared_domain_catalogue",
    "verified_registry_semantic_import",
    "partial_or_inferred_registry_semantic",
)

# Conflict statuses for multi-provider audit (no silent merge / voting)
CONFLICT_CONSISTENT = "CONSISTENT"
CONFLICT_REGISTRY_SUPPLEMENT = "REGISTRY_SUPPLEMENT"
CONFLICT_CONFLICT = "CONFLICT"
CONFLICT_UNKNOWN = "UNKNOWN"

CONFLICT_STATUSES = frozenset(
    {
        CONFLICT_CONSISTENT,
        CONFLICT_REGISTRY_SUPPLEMENT,
        CONFLICT_CONFLICT,
        CONFLICT_UNKNOWN,
    }
)

# Methods / concepts that MUST NOT appear on BehaviorKnowledgeProvider
FORBIDDEN_PROVIDER_METHODS = frozenset(
    {
        "get_best_tree_for_goal",
        "get_most_successful_behavior",
        "get_success_rate",
        "get_previous_root_cause",
        "get_reference_tree",
        "get_node_signature",
        "get_expected_repair",
        "find_successful_plan_difference",
        "suggest_root_cause",
        "suggest_repair",
        "register_behavior",
        "write_root_cause",
        "update_success",
        "mutate_contract",
        "record_execution",
    }
)


@dataclass(frozen=True)
class KnowledgeAudit:
    """Audit metadata — must not drive BTRACE ranking in R3."""

    provider_id: str
    source_type: str
    trust_class: str
    completeness: str
    domain_id: str
    version: Optional[int] = None
    knowledge_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "source_type": self.source_type,
            "trust_class": self.trust_class,
            "completeness": self.completeness,
            "domain_id": self.domain_id,
            "version": self.version,
            "knowledge_id": self.knowledge_id,
            "metadata": dict(self.metadata),
        }


@dataclass
class BehaviorKnowledgeResult:
    """Canonical catalogue entry + audit (no parallel contract dialect)."""

    entry: CatalogueEntry
    audit: KnowledgeAudit

    def behavior_contract(self) -> BehaviorContract:
        return self.entry.contract

    def to_dict(self) -> Dict[str, Any]:
        return {"entry": self.entry.to_dict(), "audit": self.audit.to_dict()}


@dataclass
class ProducerKnowledgeHit:
    schema_id: str
    binding: Dict[str, str]
    audit: KnowledgeAudit
    entry: Optional[CatalogueEntry] = None
    parameter_grounding_status: Optional[str] = None
    unbound_parameters: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_id": self.schema_id,
            "binding": dict(self.binding),
            "parameter_grounding_status": self.parameter_grounding_status,
            "unbound_parameters": list(self.unbound_parameters),
            "audit": self.audit.to_dict(),
            "entry": None if self.entry is None else self.entry.to_dict(),
        }


@dataclass
class ConsumerKnowledgeHit:
    schema_id: str
    binding: Dict[str, str]
    audit: KnowledgeAudit
    entry: Optional[CatalogueEntry] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_id": self.schema_id,
            "binding": dict(self.binding),
            "audit": self.audit.to_dict(),
            "entry": None if self.entry is None else self.entry.to_dict(),
        }


@dataclass
class ProviderConflictReport:
    schema_id: str
    domain_id: str
    status: str
    left_provider_id: str
    right_provider_id: str
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_id": self.schema_id,
            "domain_id": self.domain_id,
            "status": self.status,
            "left_provider_id": self.left_provider_id,
            "right_provider_id": self.right_provider_id,
            "details": dict(self.details),
        }


@runtime_checkable
class BehaviorKnowledgeProvider(Protocol):
    """Read-only semantic knowledge surface for behaviors.

    Implementations must not expose planning/experience/diagnostic APIs.
    """

    provider_id: str

    def get_catalogue_entry(
        self,
        schema_id: str,
        domain_id: Optional[str] = None,
        version: Optional[int] = None,
    ) -> Optional[BehaviorKnowledgeResult]:
        ...

    def get_behavior_contract(
        self,
        schema_id: str,
        domain_id: Optional[str] = None,
        version: Optional[int] = None,
    ) -> Optional[BehaviorContract]:
        ...

    def find_producers(
        self,
        predicate: StatePredicate,
        domain_id: Optional[str] = None,
        max_results: Optional[int] = None,
    ) -> List[ProducerKnowledgeHit]:
        ...

    def find_consumers(
        self,
        predicate: StatePredicate,
        domain_id: Optional[str] = None,
        max_results: Optional[int] = None,
    ) -> List[ConsumerKnowledgeHit]:
        ...

    def get_parameter_roles(
        self,
        schema_id: str,
        domain_id: Optional[str] = None,
        version: Optional[int] = None,
    ) -> Optional[List[Optional[str]]]:
        ...

    def get_executable_template_ref(
        self,
        schema_id: str,
        domain_id: Optional[str] = None,
        version: Optional[int] = None,
    ) -> Optional[str]:
        ...

    def list_behavior_schemas(
        self, domain_id: Optional[str] = None
    ) -> List[str]:
        ...


def assert_provider_has_no_forbidden_methods(provider: Any) -> None:
    """Raise AssertionError if unsafe / write methods are present."""
    present = []
    for name in sorted(FORBIDDEN_PROVIDER_METHODS):
        if hasattr(provider, name) and callable(getattr(provider, name, None)):
            present.append(name)
    if present:
        raise AssertionError(
            f"BehaviorKnowledgeProvider exposes forbidden methods: {present}"
        )


def assert_protocol_is_read_only() -> None:
    """Static check: protocol annotations must not include write methods."""
    names = set(getattr(BehaviorKnowledgeProvider, "__annotations__", {}) or {})
    # Protocol methods live on the class body; inspect dir of Protocol members
    protocol_methods = {
        n
        for n in dir(BehaviorKnowledgeProvider)
        if not n.startswith("_") and callable(getattr(BehaviorKnowledgeProvider, n, None))
    }
    # Also collect from __protocol_attrs__ if available
    banned = FORBIDDEN_PROVIDER_METHODS & (names | protocol_methods)
    if banned:
        raise AssertionError(f"protocol includes forbidden methods: {sorted(banned)}")
