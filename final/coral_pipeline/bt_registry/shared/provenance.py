"""Registry provenance and trust classification (R1)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Optional

# Schema versions
SCHEMA_VERSION_CURRENT = 1  # provenance envelope on individual records
SCHEMA_VERSION_LEGACY = 0

# RegistryDocument envelope versions (v1 → v2 adds plan v2 fields + repair_lineage)
SCHEMA_VERSION_DOCUMENT_V1 = 1
SCHEMA_VERSION_DOCUMENT_V2 = 2
SCHEMA_VERSION_DOCUMENT_CURRENT = SCHEMA_VERSION_DOCUMENT_V2

# Source classes (repository-consistent names)
SOURCE_DECLARED_DOMAIN_MODEL = "DECLARED_DOMAIN_MODEL"
SOURCE_VERIFIED_PLAN = "VERIFIED_PLAN"
SOURCE_VERIFIED_SEMANTIC_IMPORT = "VERIFIED_SEMANTIC_IMPORT"
SOURCE_ADAPTER_METADATA = "ADAPTER_METADATA"
SOURCE_OBSERVED_EXECUTION = "OBSERVED_EXECUTION"
SOURCE_GENERATED_UNVERIFIED = "GENERATED_UNVERIFIED"
SOURCE_DIAGNOSTIC_HISTORY = "DIAGNOSTIC_HISTORY"
SOURCE_BENCHMARK_REFERENCE = "BENCHMARK_REFERENCE"
SOURCE_LEGACY_IMPORTED = "LEGACY_IMPORTED"
SOURCE_INFERRED = "INFERRED"

SOURCE_TYPES = frozenset(
    {
        SOURCE_DECLARED_DOMAIN_MODEL,
        SOURCE_VERIFIED_PLAN,
        SOURCE_VERIFIED_SEMANTIC_IMPORT,
        SOURCE_ADAPTER_METADATA,
        SOURCE_OBSERVED_EXECUTION,
        SOURCE_GENERATED_UNVERIFIED,
        SOURCE_DIAGNOSTIC_HISTORY,
        SOURCE_BENCHMARK_REFERENCE,
        SOURCE_LEGACY_IMPORTED,
        SOURCE_INFERRED,
    }
)

# Usage / trust classification
TRUST_SEMANTIC_CANDIDATE = "SEMANTIC_CANDIDATE"  # future semantic lookup only
TRUST_PLANNING_OK = "PLANNING_OK"  # plan reuse / ranking experience
TRUST_REPORTING_ONLY = "REPORTING_ONLY"  # dashboards / history
TRUST_EVALUATION_ONLY = "EVALUATION_ONLY"  # benchmark eval
TRUST_FORBIDDEN_CAUSAL = "FORBIDDEN_CAUSAL"  # must never enter diagnosis

TRUST_CLASSES = frozenset(
    {
        TRUST_SEMANTIC_CANDIDATE,
        TRUST_PLANNING_OK,
        TRUST_REPORTING_ONLY,
        TRUST_EVALUATION_ONLY,
        TRUST_FORBIDDEN_CAUSAL,
    }
)

# Default trust by source
DEFAULT_TRUST_BY_SOURCE: Dict[str, str] = {
    SOURCE_DECLARED_DOMAIN_MODEL: TRUST_SEMANTIC_CANDIDATE,
    SOURCE_VERIFIED_SEMANTIC_IMPORT: TRUST_SEMANTIC_CANDIDATE,
    SOURCE_ADAPTER_METADATA: TRUST_SEMANTIC_CANDIDATE,
    SOURCE_VERIFIED_PLAN: TRUST_PLANNING_OK,
    SOURCE_OBSERVED_EXECUTION: TRUST_PLANNING_OK,
    SOURCE_GENERATED_UNVERIFIED: TRUST_PLANNING_OK,
    SOURCE_INFERRED: TRUST_REPORTING_ONLY,
    SOURCE_DIAGNOSTIC_HISTORY: TRUST_FORBIDDEN_CAUSAL,
    SOURCE_BENCHMARK_REFERENCE: TRUST_EVALUATION_ONLY,
    SOURCE_LEGACY_IMPORTED: TRUST_PLANNING_OK,
}

DOMAIN_UNKNOWN = "UNKNOWN"


@dataclass
class RegistryProvenance:
    source_type: str
    domain_id: str
    created_at: datetime
    created_by: str = "bt_registry"
    source_id: Optional[str] = None
    schema_version: int = SCHEMA_VERSION_CURRENT
    trust_class: str = TRUST_PLANNING_OK
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.source_type not in SOURCE_TYPES:
            raise ValueError(f"invalid source_type: {self.source_type}")
        if self.trust_class not in TRUST_CLASSES:
            raise ValueError(f"invalid trust_class: {self.trust_class}")
        if not self.domain_id:
            raise ValueError("domain_id required on provenance")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source_type": self.source_type,
            "source_id": self.source_id,
            "created_by": self.created_by,
            "created_at": self.created_at.isoformat(),
            "domain_id": self.domain_id,
            "schema_version": int(self.schema_version),
            "trust_class": self.trust_class,
            "metadata": dict(self.metadata),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RegistryProvenance":
        return cls(
            source_type=str(data["source_type"]),
            source_id=(str(data["source_id"]) if data.get("source_id") is not None else None),
            created_by=str(data.get("created_by") or "bt_registry"),
            created_at=datetime.fromisoformat(str(data["created_at"])),
            domain_id=str(data["domain_id"]),
            schema_version=int(data.get("schema_version", SCHEMA_VERSION_CURRENT)),
            trust_class=str(data.get("trust_class") or TRUST_PLANNING_OK),
            metadata=dict(data.get("metadata") or {}),
        )


def make_provenance(
    *,
    source_type: str,
    domain_id: str,
    created_by: str = "bt_registry",
    source_id: Optional[str] = None,
    trust_class: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
    created_at: Optional[datetime] = None,
) -> RegistryProvenance:
    return RegistryProvenance(
        source_type=source_type,
        domain_id=domain_id or DOMAIN_UNKNOWN,
        created_at=created_at or datetime.now(timezone.utc),
        created_by=created_by,
        source_id=source_id,
        schema_version=SCHEMA_VERSION_CURRENT,
        trust_class=trust_class or DEFAULT_TRUST_BY_SOURCE.get(source_type, TRUST_PLANNING_OK),
        metadata=dict(metadata or {}),
    )
