"""Domain behavior catalogue independent of the current behavior tree.

Three populations stay distinct:

* DOMAIN_BEHAVIORS — schemas/contracts available in the domain
* TREE_BEHAVIORS — nodes present in the current BT
* EXECUTED_BEHAVIORS — nodes that appear in the observed trace
"""

from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Protocol, Sequence, Set, Tuple

from btrace.shared.behavior_contract import BehaviorContract, SOURCE_DECLARED_DOMAIN_MODEL
from btrace.shared.semantic_index import effect_satisfies_predicate
from btrace.shared.semantic_types import BehaviorParameter
from btrace.shared.state_model import StateEffect, StatePredicate

POPULATION_DOMAIN = "DOMAIN_BEHAVIORS"
POPULATION_TREE = "TREE_BEHAVIORS"
POPULATION_EXECUTED = "EXECUTED_BEHAVIORS"

GROUNDING_GROUNDED = "GROUNDED"
GROUNDING_PARTIALLY_GROUNDED = "PARTIALLY_GROUNDED"
GROUNDING_UNGROUNDED = "UNGROUNDED"
GROUNDING_AMBIGUOUS = "AMBIGUOUS"

_PLACEHOLDER = re.compile(r"\?([A-Za-z_][A-Za-z0-9_]*)")
_TERM = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\((.*)\)$")


def is_placeholder(token: str) -> bool:
    return str(token).startswith("?")


def placeholder_name(token: str) -> Optional[str]:
    if is_placeholder(token):
        return str(token)[1:]
    match = _PLACEHOLDER.fullmatch(str(token))
    return match.group(1) if match else None


def parse_term(key: str) -> Tuple[str, List[str]]:
    text = str(key).strip()
    match = _TERM.match(text)
    if not match:
        return text, []
    inner = match.group(2).strip()
    if not inner:
        return match.group(1), []
    return match.group(1), [p.strip() for p in inner.split(",") if p.strip()]


def unify_terms(schema_key: str, observed_key: str) -> Optional[Dict[str, str]]:
    """Unify a schema term (may contain ``?p``) with a ground term.

    Returns a binding or None. Does not invent values for unused schema params.
    """
    s_fun, s_args = parse_term(schema_key)
    o_fun, o_args = parse_term(observed_key)
    if s_fun != o_fun or len(s_args) != len(o_args):
        if not s_args and not o_args and schema_key == observed_key:
            return {}
        if schema_key == observed_key:
            return {}
        return None
    binding: Dict[str, str] = {}
    for schema_arg, observed_arg in zip(s_args, o_args):
        name = placeholder_name(schema_arg)
        if name:
            previous = binding.get(name)
            if previous is not None and previous != observed_arg:
                return None
            binding[name] = observed_arg
            continue
        if schema_arg != observed_arg:
            return None
    return binding


def apply_binding_to_text(text: str, binding: Mapping[str, Any]) -> str:
    out = str(text)
    for name, value in binding.items():
        out = out.replace(f"?{name}", str(value))
    return out


def apply_binding_to_contract(contract: BehaviorContract, binding: Mapping[str, Any]) -> BehaviorContract:
    payload = contract.to_dict()

    def rewrite_pred(item: Mapping[str, Any]) -> Dict[str, Any]:
        data = dict(item)
        data["key"] = apply_binding_to_text(str(data.get("key")), binding)
        return data

    payload["requires"] = [rewrite_pred(p) for p in payload.get("requires") or []]
    payload["provides"] = [rewrite_pred(p) for p in payload.get("provides") or []]
    payload["reads"] = [apply_binding_to_text(k, binding) for k in payload.get("reads") or []]
    payload["writes"] = [apply_binding_to_text(k, binding) for k in payload.get("writes") or []]
    parameters = dict(payload.get("parameters") or {})
    for name, value in binding.items():
        parameters[name] = value
    payload["parameters"] = parameters
    payload["behavior_id"] = apply_binding_to_text(str(payload.get("behavior_id")), binding)
    metadata = dict(payload.get("metadata") or {})
    metadata["grounding_binding"] = dict(binding)
    payload["metadata"] = metadata
    return BehaviorContract.from_dict(payload)


@dataclass
class CatalogueEntry:
    """Schema-level domain behavior. Not an instantiated BT node."""

    behavior_id: str
    contract: BehaviorContract
    parameter_schema: List[str] = field(default_factory=list)
    parameters: List[BehaviorParameter] = field(default_factory=list)
    signature: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    source: str = SOURCE_DECLARED_DOMAIN_MODEL

    def to_dict(self) -> Dict[str, Any]:
        return {
            "behavior_id": self.behavior_id,
            "contract": self.contract.to_dict(),
            "parameter_schema": list(self.parameter_schema),
            "parameters": [p.to_dict() for p in self.parameters],
            "signature": self.signature,
            "metadata": dict(self.metadata),
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "CatalogueEntry":
        return cls(
            behavior_id=str(payload["behavior_id"]),
            contract=BehaviorContract.from_dict(payload["contract"]),
            parameter_schema=list(payload.get("parameter_schema") or []),
            parameters=[BehaviorParameter.from_dict(p) for p in payload.get("parameters") or []],
            signature=payload.get("signature"),
            metadata=dict(payload.get("metadata") or {}),
            source=str(payload.get("source") or SOURCE_DECLARED_DOMAIN_MODEL),
        )


@dataclass
class ProducerCandidate:
    behavior: str
    contract_source: str
    in_domain_catalogue: bool
    in_current_tree: bool
    executed_in_trace: bool
    parameter_grounding_status: str
    parameter_binding: Dict[str, str] = field(default_factory=dict)
    unbound_parameters: List[str] = field(default_factory=list)
    schema_id: Optional[str] = None
    populations: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "behavior": self.behavior,
            "schema_id": self.schema_id,
            "contract_source": self.contract_source,
            "in_domain_catalogue": self.in_domain_catalogue,
            "in_current_tree": self.in_current_tree,
            "executed_in_trace": self.executed_in_trace,
            "parameter_grounding_status": self.parameter_grounding_status,
            "parameter_binding": dict(self.parameter_binding),
            "unbound_parameters": list(self.unbound_parameters),
            "populations": list(self.populations),
        }


def grounding_status(entry: CatalogueEntry, binding: Mapping[str, Any]) -> str:
    needed = list(entry.parameter_schema)
    if not needed:
        placeholders = set()
        for pred in entry.contract.requires:
            placeholders.update(_PLACEHOLDER.findall(pred.key))
        for effect in entry.contract.provides:
            placeholders.update(_PLACEHOLDER.findall(effect.key))
        needed = sorted(placeholders)
    bound = [p for p in needed if p in binding]
    if not needed:
        return GROUNDING_GROUNDED if binding == {} or all(k in binding for k in needed) else GROUNDING_GROUNDED
    if len(bound) == len(needed):
        return GROUNDING_GROUNDED
    if bound:
        return GROUNDING_PARTIALLY_GROUNDED
    return GROUNDING_UNGROUNDED


def ground_behavior(entry: CatalogueEntry, parameter_binding: Mapping[str, Any]) -> BehaviorContract:
    """Ground a schema-level contract. Does not invent missing parameters."""
    known = {str(k): v for k, v in dict(parameter_binding or {}).items()}
    return apply_binding_to_contract(entry.contract, known)


class DomainBehaviorCatalogue:
    def __init__(self, entries: Optional[Sequence[CatalogueEntry]] = None) -> None:
        self._entries: Dict[str, CatalogueEntry] = {}
        for entry in entries or []:
            self.add(entry)

    def add(self, entry: CatalogueEntry) -> None:
        self._entries[entry.behavior_id] = entry

    def get_behavior(self, behavior_type_or_signature: str) -> Optional[CatalogueEntry]:
        key = str(behavior_type_or_signature)
        if key in self._entries:
            return self._entries[key]
        for entry in self._entries.values():
            if entry.signature == key:
                return entry
            if entry.contract.behavior_id == key:
                return entry
            if (entry.metadata or {}).get("predicate") == key:
                return entry
        return None

    def iter_behaviors(self) -> List[CatalogueEntry]:
        return list(self._entries.values())

    def find_producers(self, predicate: StatePredicate) -> List[ProducerCandidate]:
        out: List[ProducerCandidate] = []
        for entry in self._entries.values():
            matches: List[Dict[str, str]] = []
            for effect in entry.contract.provides:
                binding = unify_terms(effect.key, predicate.key)
                if binding is None:
                    continue
                grounded_effect = StateEffect(
                    key=apply_binding_to_text(effect.key, binding),
                    value=effect.value,
                    polarity=effect.polarity,
                    metadata=dict(effect.metadata),
                )
                if effect_satisfies_predicate(grounded_effect, predicate):
                    matches.append(binding)
            if not matches:
                continue
            unique = []
            seen = set()
            for binding in matches:
                token = tuple(sorted(binding.items()))
                if token in seen:
                    continue
                seen.add(token)
                unique.append(binding)
            status = GROUNDING_AMBIGUOUS if len(unique) > 1 else grounding_status(entry, unique[0])
            binding = unique[0] if len(unique) == 1 else {}
            unbound = [
                p
                for p in entry.parameter_schema
                if p not in binding
            ]
            if status != GROUNDING_AMBIGUOUS and not entry.parameter_schema:
                status = grounding_status(entry, binding)
            populations = [POPULATION_DOMAIN]
            out.append(
                ProducerCandidate(
                    behavior=entry.behavior_id,
                    schema_id=entry.behavior_id,
                    contract_source=entry.source,
                    in_domain_catalogue=True,
                    in_current_tree=False,
                    executed_in_trace=False,
                    parameter_grounding_status=status,
                    parameter_binding=dict(binding),
                    unbound_parameters=unbound,
                    populations=populations,
                )
            )
        return out

    def find_consumers(self, predicate: StatePredicate) -> List[str]:
        names: List[str] = []
        for entry in self._entries.values():
            for req in entry.contract.requires:
                binding = unify_terms(req.key, predicate.key)
                if binding is None:
                    continue
                grounded = StatePredicate(
                    key=apply_binding_to_text(req.key, binding),
                    value=req.value,
                    negated=req.negated,
                )
                if grounded.key == predicate.key and grounded.value == predicate.value and grounded.negated == predicate.negated:
                    names.append(entry.behavior_id)
                    break
        return names

    def to_dict(self) -> Dict[str, Any]:
        return {"entries": [e.to_dict() for e in self.iter_behaviors()]}


class DomainBehaviorCatalogueProvider(Protocol):
    def get_catalogue(self) -> Optional[DomainBehaviorCatalogue]:
        ...


class InMemoryDomainBehaviorCatalogue(DomainBehaviorCatalogue):
    """Test catalogue. Two independent domains can each construct one of these."""

    def get_catalogue(self) -> Optional[DomainBehaviorCatalogue]:
        return self


def annotate_membership(
    candidates: Sequence[ProducerCandidate],
    *,
    tree_behavior_ids: Iterable[str],
    tree_schema_ids: Iterable[str],
    executed_behavior_ids: Iterable[str],
    executed_schema_ids: Iterable[str],
) -> List[ProducerCandidate]:
    tree_ids = set(tree_behavior_ids)
    tree_schemas = set(tree_schema_ids)
    executed_ids = set(executed_behavior_ids)
    executed_schemas = set(executed_schema_ids)
    out: List[ProducerCandidate] = []
    for cand in candidates:
        updated = copy.copy(cand)
        schema = cand.schema_id or cand.behavior
        in_tree = cand.behavior in tree_ids or schema in tree_ids or schema in tree_schemas
        executed = cand.behavior in executed_ids or schema in executed_ids or schema in executed_schemas
        updated.in_current_tree = in_tree
        updated.executed_in_trace = executed
        pops = [POPULATION_DOMAIN]
        if in_tree:
            pops.append(POPULATION_TREE)
        if executed:
            pops.append(POPULATION_EXECUTED)
        updated.populations = pops
        out.append(updated)
    return out


def schema_ids_from_contracts(contracts: Sequence[BehaviorContract]) -> Set[str]:
    out: Set[str] = set()
    for contract in contracts:
        out.add(contract.behavior_id)
        meta = contract.metadata or {}
        for key in ("schema_id", "predicate"):
            value = meta.get(key)
            if value:
                out.add(str(value))
    return out
