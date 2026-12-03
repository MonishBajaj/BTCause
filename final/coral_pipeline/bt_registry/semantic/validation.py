"""Validation for Registry behavior semantic knowledge (R2)."""

from __future__ import annotations

import re
from typing import Set

from btrace.shared.behavior_contract import BehaviorContract, validate_contract
from btrace.shared.state_model import EFFECT_ADD, EFFECT_DELETE

from bt_registry.semantic.knowledge import (
    COMPLETENESS_VALUES,
    SEMANTIC_SCHEMA_VERSION,
    BehaviorKnowledgeEntry,
)
from bt_registry.shared.provenance import TRUST_CLASSES, TRUST_FORBIDDEN_CAUSAL
from bt_registry.shared.validation import RegistryValidationError

_PLACEHOLDER = re.compile(r"\?([A-Za-z_][A-Za-z0-9_]*)")
_TERM = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\((.*)\)$")


def _placeholders_in(text: str) -> Set[str]:
    return set(_PLACEHOLDER.findall(str(text)))


def validate_behavior_knowledge(entry: BehaviorKnowledgeEntry) -> None:
    if not str(entry.behavior_schema_id or "").strip():
        raise RegistryValidationError("behavior_schema_id must be non-empty")
    if not str(entry.domain_id or "").strip():
        raise RegistryValidationError("domain_id must be non-empty")
    if int(entry.version) < 1:
        raise RegistryValidationError("version must be >= 1")
    if entry.schema_version > SEMANTIC_SCHEMA_VERSION:
        raise RegistryValidationError(
            f"unsupported semantic schema_version: {entry.schema_version}"
        )
    if entry.completeness not in COMPLETENESS_VALUES:
        raise RegistryValidationError(f"invalid completeness: {entry.completeness}")
    if entry.provenance.trust_class not in TRUST_CLASSES:
        raise RegistryValidationError("invalid trust_class")
    if entry.provenance.trust_class == TRUST_FORBIDDEN_CAUSAL:
        raise RegistryValidationError(
            "behavior knowledge must not use FORBIDDEN_CAUSAL trust"
        )
    # Forbidden diagnostic fields
    for banned in ("root_cause", "expected_repair", "benchmark_label", "known_failure_solution"):
        if banned in entry.metadata or banned in entry.contract_payload:
            raise RegistryValidationError(
                f"behavior knowledge must not contain diagnostic field: {banned}"
            )

    contract = BehaviorContract.from_dict(entry.contract_payload)
    validate_contract(contract)

    names = list(entry.parameter_schema)
    if len(names) != len(set(names)):
        raise RegistryValidationError("parameter_schema must be unique")
    param_names = [str(p.get("name")) for p in entry.parameters]
    if len(param_names) != len(set(param_names)):
        raise RegistryValidationError("parameters must have unique names")
    for p in entry.parameters:
        name = str(p.get("name") or "")
        if not name:
            raise RegistryValidationError("parameter name must be non-empty")
        role = p.get("role")
        if role is not None and str(role) and name not in names and str(role) != name:
            # Role may equal parameter name (KIOS style); if role string is a
            # parameter name it must exist.
            if str(role) in names or str(role) == name:
                pass
            # Opaque roles are allowed without being parameter names.

    declared = set(names) | {str(p.get("name")) for p in entry.parameters}
    used: Set[str] = set()
    for pred in contract.requires:
        used |= _placeholders_in(pred.key)
    for effect in contract.provides:
        if effect.polarity not in {EFFECT_ADD, EFFECT_DELETE}:
            raise RegistryValidationError(f"invalid effect polarity: {effect.polarity}")
        used |= _placeholders_in(effect.key)
    # Every placeholder variable should be declared (or empty schema allows free placeholders)
    if declared:
        unknown = sorted(used - declared)
        if unknown:
            raise RegistryValidationError(
                f"undeclared parameter(s) in requires/effects: {unknown}"
            )

    # Contradictory exact ADD+DELETE on same key+value
    adds = {(e.key, e.value) for e in contract.provides if e.polarity == EFFECT_ADD}
    deletes = {(e.key, e.value) for e in contract.provides if e.polarity == EFFECT_DELETE}
    both = adds & deletes
    if both:
        raise RegistryValidationError(
            f"contradictory ADD/DELETE effects for: {sorted(both)[:5]}"
        )

    expected_id = f"{entry.domain_id}::{entry.behavior_schema_id}::v{entry.version}"
    if entry.knowledge_id != expected_id:
        raise RegistryValidationError(
            f"knowledge_id mismatch: {entry.knowledge_id} != {expected_id}"
        )
