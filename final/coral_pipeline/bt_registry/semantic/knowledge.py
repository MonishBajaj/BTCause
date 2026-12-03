"""Registry behavior-level semantic knowledge (R2).

Option B: stores a DTO that maps losslessly to/from canonical
``BehaviorContract`` / ``CatalogueEntry`` via their existing ``to_dict`` /
``from_dict`` serializers. Does not invent a parallel contract dialect.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Mapping, Optional, Sequence

from btrace.shared.behavior_contract import BehaviorContract
from btrace.shared.domain_catalogue import CatalogueEntry
from btrace.shared.semantic_types import BehaviorParameter
from btrace.shared.state_model import EFFECT_ADD, EFFECT_DELETE, StateEffect, StatePredicate

from bt_registry.shared.provenance import (
    SOURCE_ADAPTER_METADATA,
    SOURCE_DECLARED_DOMAIN_MODEL,
    SOURCE_GENERATED_UNVERIFIED,
    SOURCE_INFERRED,
    SOURCE_LEGACY_IMPORTED,
    SOURCE_VERIFIED_SEMANTIC_IMPORT,
    TRUST_SEMANTIC_CANDIDATE,
    RegistryProvenance,
    make_provenance,
)

_SOURCE_MAP = {
    SOURCE_DECLARED_DOMAIN_MODEL: SOURCE_DECLARED_DOMAIN_MODEL,
    "DECLARED": SOURCE_DECLARED_DOMAIN_MODEL,
    SOURCE_VERIFIED_SEMANTIC_IMPORT: SOURCE_VERIFIED_SEMANTIC_IMPORT,
    SOURCE_ADAPTER_METADATA: SOURCE_ADAPTER_METADATA,
    "ADAPTER": SOURCE_ADAPTER_METADATA,
    SOURCE_GENERATED_UNVERIFIED: SOURCE_GENERATED_UNVERIFIED,
    SOURCE_INFERRED: SOURCE_INFERRED,
    "INFERRED": SOURCE_INFERRED,
    SOURCE_LEGACY_IMPORTED: SOURCE_LEGACY_IMPORTED,
}

# Completeness (aligned with Prompt-3.7 / structural_constraint intent)
COMPLETENESS_COMPLETE_DECLARED = "COMPLETE_DECLARED"
COMPLETENESS_PARTIAL_DECLARED = "PARTIAL_DECLARED"
COMPLETENESS_INFERRED = "INFERRED"
COMPLETENESS_UNKNOWN = "UNKNOWN"

COMPLETENESS_VALUES = frozenset(
    {
        COMPLETENESS_COMPLETE_DECLARED,
        COMPLETENESS_PARTIAL_DECLARED,
        COMPLETENESS_INFERRED,
        COMPLETENESS_UNKNOWN,
    }
)

SEMANTIC_SCHEMA_VERSION = 1


def knowledge_id_for(domain_id: str, schema_id: str, version: int) -> str:
    return f"{domain_id}::{schema_id}::v{int(version)}"


def contract_fingerprint(contract_payload: Mapping[str, Any]) -> str:
    blob = json.dumps(contract_payload, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


@dataclass
class BehaviorKnowledgeEntry:
    """Canonical reusable behavior semantics for one domain/schema/version.

    ``contract_payload`` is exactly ``BehaviorContract.to_dict()`` so BTRACE and
    Registry share one semantic interpretation.
    """

    knowledge_id: str
    behavior_schema_id: str
    domain_id: str
    version: int
    contract_payload: Dict[str, Any]
    parameter_schema: List[str] = field(default_factory=list)
    parameters: List[Dict[str, Any]] = field(default_factory=list)
    completeness: str = COMPLETENESS_UNKNOWN
    signature: Optional[str] = None
    executable_template_ref: Optional[str] = None
    provenance: RegistryProvenance = field(
        default_factory=lambda: make_provenance(
            source_type=SOURCE_DECLARED_DOMAIN_MODEL,
            domain_id="UNKNOWN",
            trust_class=TRUST_SEMANTIC_CANDIDATE,
        )
    )
    schema_version: int = SEMANTIC_SCHEMA_VERSION
    metadata: Dict[str, Any] = field(default_factory=dict)

    def behavior_contract(self) -> BehaviorContract:
        return BehaviorContract.from_dict(self.contract_payload)

    def catalogue_entry(self) -> CatalogueEntry:
        return CatalogueEntry(
            behavior_id=self.behavior_schema_id,
            contract=self.behavior_contract(),
            parameter_schema=list(self.parameter_schema),
            parameters=[BehaviorParameter.from_dict(p) for p in self.parameters],
            signature=self.signature,
            metadata=dict(self.metadata),
            source=str(self.contract_payload.get("source") or SOURCE_DECLARED_DOMAIN_MODEL),
        )

    def requires(self) -> List[StatePredicate]:
        return list(self.behavior_contract().requires)

    def provides(self) -> List[StateEffect]:
        return [e for e in self.behavior_contract().provides if e.polarity == EFFECT_ADD]

    def deletes(self) -> List[StateEffect]:
        return [e for e in self.behavior_contract().provides if e.polarity == EFFECT_DELETE]

    def all_effects(self) -> List[StateEffect]:
        return list(self.behavior_contract().provides)

    def reads(self) -> List[str]:
        return list(self.behavior_contract().reads)

    def writes(self) -> List[str]:
        return list(self.behavior_contract().writes)

    def parameter_roles(self) -> Optional[List[str]]:
        roles = []
        missing = False
        for p in self.parameters:
            role = p.get("role")
            if role is None:
                missing = True
                roles.append(None)
            else:
                roles.append(str(role))
        if not self.parameters:
            return None
        if missing and all(r is None for r in roles):
            return None
        return [str(r) if r is not None else "" for r in roles]

    def fingerprint(self) -> str:
        return contract_fingerprint(self.contract_payload)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": int(self.schema_version),
            "knowledge_id": self.knowledge_id,
            "behavior_schema_id": self.behavior_schema_id,
            "domain_id": self.domain_id,
            "version": int(self.version),
            "contract_payload": dict(self.contract_payload),
            "parameter_schema": list(self.parameter_schema),
            "parameters": [dict(p) for p in self.parameters],
            "completeness": self.completeness,
            "signature": self.signature,
            "executable_template_ref": self.executable_template_ref,
            "provenance": self.provenance.to_dict(),
            "metadata": dict(self.metadata),
            "fingerprint": self.fingerprint(),
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> "BehaviorKnowledgeEntry":
        return cls(
            knowledge_id=str(data["knowledge_id"]),
            behavior_schema_id=str(data["behavior_schema_id"]),
            domain_id=str(data["domain_id"]),
            version=int(data.get("version", 1)),
            contract_payload=dict(data["contract_payload"]),
            parameter_schema=list(data.get("parameter_schema") or []),
            parameters=[dict(p) for p in (data.get("parameters") or [])],
            completeness=str(data.get("completeness") or COMPLETENESS_UNKNOWN),
            signature=data.get("signature"),
            executable_template_ref=data.get("executable_template_ref"),
            provenance=RegistryProvenance.from_dict(data["provenance"]),
            schema_version=int(data.get("schema_version", SEMANTIC_SCHEMA_VERSION)),
            metadata=dict(data.get("metadata") or {}),
        )

    @classmethod
    def from_catalogue_entry(
        cls,
        entry: CatalogueEntry,
        *,
        domain_id: str,
        version: int = 1,
        completeness: Optional[str] = None,
        executable_template_ref: Optional[str] = None,
        provenance: Optional[RegistryProvenance] = None,
        created_at: Optional[datetime] = None,
    ) -> "BehaviorKnowledgeEntry":
        schema_id = str(entry.behavior_id)
        source = str(entry.source or entry.contract.source or SOURCE_DECLARED_DOMAIN_MODEL)
        mapped_source = _SOURCE_MAP.get(source, SOURCE_DECLARED_DOMAIN_MODEL)
        if completeness is None:
            if mapped_source in {
                SOURCE_DECLARED_DOMAIN_MODEL,
                SOURCE_VERIFIED_SEMANTIC_IMPORT,
            }:
                completeness = COMPLETENESS_COMPLETE_DECLARED
            elif mapped_source == SOURCE_INFERRED:
                completeness = COMPLETENESS_INFERRED
            else:
                completeness = COMPLETENESS_PARTIAL_DECLARED
        prov = provenance or make_provenance(
            source_type=mapped_source,
            domain_id=domain_id,
            created_by="bt_registry.semantic.import",
            trust_class=TRUST_SEMANTIC_CANDIDATE,
            created_at=created_at,
            metadata={"catalogue_source": source},
        )
        if mapped_source in {
            SOURCE_DECLARED_DOMAIN_MODEL,
            SOURCE_VERIFIED_SEMANTIC_IMPORT,
            SOURCE_ADAPTER_METADATA,
        }:
            prov.trust_class = TRUST_SEMANTIC_CANDIDATE
        kid = knowledge_id_for(domain_id, schema_id, version)
        template = executable_template_ref
        if template is None and domain_id:
            template = f"{domain_id}://behavior/{schema_id}/v{version}"
        return cls(
            knowledge_id=kid,
            behavior_schema_id=schema_id,
            domain_id=domain_id,
            version=int(version),
            contract_payload=entry.contract.to_dict(),
            parameter_schema=list(entry.parameter_schema),
            parameters=[p.to_dict() for p in entry.parameters],
            completeness=completeness,
            signature=entry.signature,
            executable_template_ref=template,
            provenance=prov,
            metadata={
                **dict(entry.metadata or {}),
                "reads_are": "explicit_in_contract",
                "writes_are": "explicit_in_contract",
            },
        )
