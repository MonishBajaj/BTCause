"""Generic behavior-role / transition descriptors (Prompt 3.7).

Derived from structured contracts and optional adapter parameter metadata.
Never interprets behavior_id / schema strings as semantic labels.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set

from btrace.shared.behavior_contract import (
    SOURCE_DECLARED,
    SOURCE_DECLARED_DOMAIN_MODEL,
    SOURCE_UNKNOWN,
    BehaviorContract,
)
from btrace.shared.domain_catalogue import CatalogueEntry, apply_binding_to_text
from btrace.shared.semantic_types import BehaviorParameter
from btrace.shared.state_model import EFFECT_ADD, EFFECT_DELETE, StateEffect

SOURCE_ADAPTER_METADATA = "ADAPTER_METADATA"
SOURCE_BEHAVIOR_CONTRACT = "BEHAVIOR_CONTRACT"
SOURCE_DECLARED_EFFECT = "DECLARED_EFFECT"
SOURCE_CATALOGUE_PARAMETERS = "CATALOGUE_PARAMETERS"
SOURCE_ROLE_OCCUPANT = "EXISTING_ROLE_OCCUPANT"
SOURCE_CAUSAL_FRONTIER = "CAUSAL_FRONTIER"

COMPLETENESS_FULL = "FULL"
COMPLETENESS_PARTIAL = "PARTIAL"
COMPLETENESS_UNKNOWN = "UNKNOWN"

ROLE_COMPAT_EXACT = "EXACT"
ROLE_COMPAT_PARTIAL = "PARTIAL"
ROLE_COMPAT_INCOMPATIBLE = "INCOMPATIBLE"
ROLE_COMPAT_UNKNOWN = "UNKNOWN"


@dataclass
class TransitionSignature:
    """Structured ADD/DELETE effect pattern from a contract (not a human label)."""

    adds: List[str] = field(default_factory=list)
    deletes: List[str] = field(default_factory=list)
    source: str = SOURCE_BEHAVIOR_CONTRACT
    provenance: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "adds": list(self.adds),
            "deletes": list(self.deletes),
            "source": self.source,
            "provenance": dict(self.provenance),
        }


@dataclass
class BehaviorRoleDescriptor:
    """Descriptive role evidence for one behavior schema/instance."""

    behavior_id: str
    schema_id: Optional[str] = None
    parameter_roles: Optional[List[str]] = None
    parameter_types: Optional[List[Optional[str]]] = None
    consumed_predicates: List[str] = field(default_factory=list)
    produced_predicates: List[str] = field(default_factory=list)
    deleted_predicates: List[str] = field(default_factory=list)
    reads: List[str] = field(default_factory=list)
    writes: List[str] = field(default_factory=list)
    transition: Optional[TransitionSignature] = None
    completeness: str = COMPLETENESS_UNKNOWN
    source: str = SOURCE_UNKNOWN
    provenance: Dict[str, Any] = field(default_factory=dict)

    def role_set(self) -> Optional[Set[str]]:
        if self.parameter_roles is None:
            return None
        return {str(r) for r in self.parameter_roles if r}

    def to_dict(self) -> Dict[str, Any]:
        return {
            "behavior_id": self.behavior_id,
            "schema_id": self.schema_id,
            "parameter_roles": None if self.parameter_roles is None else list(self.parameter_roles),
            "parameter_types": None if self.parameter_types is None else list(self.parameter_types),
            "consumed_predicates": list(self.consumed_predicates),
            "produced_predicates": list(self.produced_predicates),
            "deleted_predicates": list(self.deleted_predicates),
            "reads": list(self.reads),
            "writes": list(self.writes),
            "transition": None if self.transition is None else self.transition.to_dict(),
            "completeness": self.completeness,
            "source": self.source,
            "provenance": dict(self.provenance),
        }


@dataclass
class ProducerRoleSignature:
    """Required local producer-role shape (not a named behavior)."""

    required_establish: Set[str] = field(default_factory=set)
    must_preserve: Set[str] = field(default_factory=set)
    expected_parameter_roles: Optional[Set[str]] = None
    grounded_entities: Set[str] = field(default_factory=set)
    consumer: Optional[str] = None
    existing_schema: Optional[str] = None
    provenance: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "required_establish": sorted(self.required_establish),
            "must_preserve": sorted(self.must_preserve),
            "expected_parameter_roles": (
                None
                if self.expected_parameter_roles is None
                else sorted(self.expected_parameter_roles)
            ),
            "grounded_entities": sorted(self.grounded_entities),
            "consumer": self.consumer,
            "existing_schema": self.existing_schema,
            "provenance": dict(self.provenance),
        }


def transition_from_contract(contract: BehaviorContract) -> TransitionSignature:
    adds: List[str] = []
    deletes: List[str] = []
    for effect in contract.provides or []:
        key = str(effect.key)
        if effect.polarity == EFFECT_DELETE:
            deletes.append(key)
        else:
            adds.append(key)
    return TransitionSignature(
        adds=adds,
        deletes=deletes,
        source=SOURCE_BEHAVIOR_CONTRACT,
        provenance={
            "contract_source": contract.source,
            "effect_source": SOURCE_DECLARED_EFFECT,
        },
    )


def descriptor_from_contract(
    contract: BehaviorContract,
    *,
    parameters: Sequence[BehaviorParameter] = (),
    schema_id: Optional[str] = None,
) -> BehaviorRoleDescriptor:
    """Build a role descriptor from declared contract (+ optional param specs)."""
    roles: Optional[List[str]] = None
    types: Optional[List[Optional[str]]] = None
    role_source = SOURCE_UNKNOWN
    if parameters:
        role_vals = []
        type_vals: List[Optional[str]] = []
        any_role = False
        any_type = False
        for p in parameters:
            r = p.role if p.role is not None else None
            if r:
                any_role = True
                role_vals.append(str(r))
            else:
                role_vals.append(str(p.name))
            type_vals.append(p.type)
            if p.type:
                any_type = True
        roles = role_vals if any_role else None
        types = type_vals if any_type else None
        role_source = SOURCE_CATALOGUE_PARAMETERS
        # Adapter may stamp parameter metadata source.
        for p in parameters:
            meta_src = (p.metadata or {}).get("source")
            if meta_src:
                role_source = SOURCE_ADAPTER_METADATA
                break

    transition = transition_from_contract(contract)
    produced = list(transition.adds)
    deleted = list(transition.deletes)
    consumed = [str(p.key) for p in (contract.requires or [])]

    completeness = COMPLETENESS_UNKNOWN
    if roles is not None or produced or deleted or consumed:
        completeness = COMPLETENESS_PARTIAL if roles is None else COMPLETENESS_FULL
        if roles is None and not (produced or deleted):
            completeness = COMPLETENESS_UNKNOWN

    return BehaviorRoleDescriptor(
        behavior_id=str(contract.behavior_id),
        schema_id=schema_id or (contract.metadata or {}).get("schema_id"),
        parameter_roles=roles,
        parameter_types=types,
        consumed_predicates=consumed,
        produced_predicates=produced,
        deleted_predicates=deleted,
        reads=list(contract.reads or []),
        writes=list(contract.writes or []),
        transition=transition,
        completeness=completeness,
        source=contract.source or SOURCE_UNKNOWN,
        provenance={
            "parameter_role_source": role_source,
            "transition_source": SOURCE_BEHAVIOR_CONTRACT,
            "contract_source": contract.source,
        },
    )


def descriptor_from_catalogue_entry(entry: CatalogueEntry) -> BehaviorRoleDescriptor:
    return descriptor_from_contract(
        entry.contract,
        parameters=list(entry.parameters or []),
        schema_id=entry.behavior_id,
    )


def build_producer_role_signature(
    *,
    required_predicate: str,
    frontier_predicates: Iterable[str] = (),
    must_preserve: Iterable[str] = (),
    consumer: Optional[str] = None,
    existing_schema: Optional[str] = None,
    existing_descriptor: Optional[BehaviorRoleDescriptor] = None,
    grounded_entities: Iterable[str] = (),
) -> ProducerRoleSignature:
    """Local required role shape from frontier + optional occupant schema roles."""
    establish = {str(p) for p in frontier_predicates if p}
    if required_predicate:
        establish.add(str(required_predicate))
    expected_roles: Optional[Set[str]] = None
    prov: Dict[str, Any] = {
        "required_establish_source": SOURCE_CAUSAL_FRONTIER,
        "must_preserve_source": SOURCE_CAUSAL_FRONTIER if list(must_preserve) else SOURCE_UNKNOWN,
    }
    if existing_descriptor is not None:
        role_set = existing_descriptor.role_set()
        if role_set:
            expected_roles = set(role_set)
            prov["expected_parameter_roles_source"] = SOURCE_ROLE_OCCUPANT
            prov["existing_descriptor_source"] = existing_descriptor.source
        else:
            prov["expected_parameter_roles_source"] = SOURCE_UNKNOWN
    else:
        prov["expected_parameter_roles_source"] = SOURCE_UNKNOWN

    return ProducerRoleSignature(
        required_establish=establish,
        must_preserve={str(p) for p in must_preserve if p},
        expected_parameter_roles=expected_roles,
        grounded_entities={str(e) for e in grounded_entities if e},
        consumer=consumer,
        existing_schema=existing_schema,
        provenance=prov,
    )


def compare_parameter_roles(
    candidate_roles: Optional[Set[str]],
    expected_roles: Optional[Set[str]],
) -> str:
    """Exact / partial / incompatible / unknown — never uses behavior names."""
    if candidate_roles is None or expected_roles is None:
        return ROLE_COMPAT_UNKNOWN
    if not candidate_roles and not expected_roles:
        return ROLE_COMPAT_UNKNOWN
    if candidate_roles == expected_roles:
        return ROLE_COMPAT_EXACT
    if candidate_roles & expected_roles:
        return ROLE_COMPAT_PARTIAL
    return ROLE_COMPAT_INCOMPATIBLE


def grounded_deletes(
    delete_templates: Sequence[str],
    binding: Mapping[str, Any],
) -> Set[str]:
    out: Set[str] = set()
    bind = {str(k): str(v) for k, v in dict(binding or {}).items()}
    for template in delete_templates or []:
        grounded = apply_binding_to_text(str(template), bind)
        if grounded and not str(grounded).startswith("?"):
            # Still has placeholders → incomplete grounding of this delete.
            if "?" in grounded:
                continue
            out.add(str(grounded))
    return out


def preserve_conflict(
    deleted: Set[str],
    must_preserve: Set[str],
) -> bool:
    if not must_preserve or not deleted:
        return False
    return bool(set(deleted) & set(must_preserve))
