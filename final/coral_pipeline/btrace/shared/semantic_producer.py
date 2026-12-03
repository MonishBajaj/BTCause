"""Qualify domain/tree producer candidates. Evidence only; never an actual cause."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from btrace.shared.domain_catalogue import (
    CatalogueEntry,
    GROUNDING_AMBIGUOUS,
    GROUNDING_PARTIALLY_GROUNDED,
    GROUNDING_UNGROUNDED,
    apply_binding_to_text,
    ground_behavior,
    grounding_status,
    parse_term,
    placeholder_name,
    unify_terms,
)
from btrace.shared.semantic_index import effect_satisfies_predicate, predicate_holds
from btrace.shared.semantic_ontology import SemanticOntologyProvider
from btrace.shared.semantic_types import (
    ROLE_INCOMPATIBLE,
    ROLE_UNKNOWN,
    ROLE_VALID,
    TYPE_INCOMPATIBLE,
    TYPE_UNKNOWN,
    TYPE_VALID,
    BehaviorParameter,
    compatible_roles,
)
from btrace.shared.state_model import StateEffect, StatePredicate

ACTUAL_CAUSE_UNTESTED = "UNTESTED"

PREDICATE_MATCH = "MATCH"
PREDICATE_POLARITY_MISMATCH = "POLARITY_MISMATCH"
PREDICATE_IDENTITY_MISMATCH = "IDENTITY_MISMATCH"

GROUNDING_FULLY_GROUNDED = "FULLY_GROUNDED"

QUALIFIED = "QUALIFIED"
QUALIFIED_WITH_UNKNOWN_TYPES = "QUALIFIED_WITH_UNKNOWN_TYPES"
PARTIAL_GROUNDING = "PARTIAL_GROUNDING"
REQUIRES_ADDITIONAL_STATE = "REQUIRES_ADDITIONAL_STATE"
AMBIGUOUS = "AMBIGUOUS"
REJECTED_TYPE = "REJECTED_TYPE"
REJECTED_ROLE = "REJECTED_ROLE"
REJECTED_PREDICATE = "REJECTED_PREDICATE"

FEASIBLE_IMMEDIATELY = "IMMEDIATELY_FEASIBLE"
FEASIBLE_REQUIRES_STATE = "REQUIRES_ADDITIONAL_STATE"
FEASIBLE_INFEASIBLE = "INFEASIBLE_KNOWN_CONSTRAINT"
FEASIBLE_UNKNOWN = "UNKNOWN_FEASIBILITY"

HARD_REJECT = frozenset({REJECTED_TYPE, REJECTED_ROLE, REJECTED_PREDICATE})

ObserveFn = Callable[[str], Tuple[bool, Any]]


def _parameters(entry: CatalogueEntry) -> List[BehaviorParameter]:
    if entry.parameters:
        return list(entry.parameters)
    return [BehaviorParameter(name=n) for n in entry.parameter_schema]


def _param_map(entry: CatalogueEntry) -> Dict[str, BehaviorParameter]:
    return {p.name: p for p in _parameters(entry)}


def _argument_roles_from_key(key: str) -> List[Optional[str]]:
    _fun, args = parse_term(key)
    out: List[Optional[str]] = []
    for arg in args:
        name = placeholder_name(arg)
        out.append(name)
    return out


def _effect_argument_roles(effect: StateEffect) -> List[Optional[str]]:
    meta = effect.metadata or {}
    declared = meta.get("argument_roles")
    if declared:
        return [None if r is None else str(r) for r in declared]
    return _argument_roles_from_key(effect.key)


def _required_argument_roles(
    pred: StatePredicate,
    ontology: Optional[SemanticOntologyProvider],
) -> Optional[List[Optional[str]]]:
    meta = pred.metadata or {}
    if meta.get("argument_roles"):
        return [None if r is None else str(r) for r in meta["argument_roles"]]
    fun, _args = parse_term(pred.key)
    if ontology is None:
        return None
    roles = ontology.predicate_argument_roles(fun)
    return None if roles is None else list(roles)


def _required_argument_types(
    pred: StatePredicate,
    ontology: Optional[SemanticOntologyProvider],
) -> Optional[List[Optional[str]]]:
    meta = pred.metadata or {}
    if meta.get("argument_types"):
        return list(meta["argument_types"])
    fun, _args = parse_term(pred.key)
    if ontology is None:
        return None
    types = ontology.predicate_argument_types(fun)
    return None if types is None else list(types)


def _map_grounding(status: str) -> str:
    if status == "GROUNDED":
        return GROUNDING_FULLY_GROUNDED
    return status


def _combine_status(current: str, incoming: str, valid: str, unknown: str, bad: str) -> str:
    order = {valid: 0, unknown: 1, bad: 2}
    return current if order[current] >= order[incoming] else incoming


@dataclass
class SemanticProducerCandidate:
    behavior_schema: str
    required_predicate: StatePredicate
    binding: Dict[str, str] = field(default_factory=dict)
    unbound_parameters: List[str] = field(default_factory=list)
    predicate_match: str = PREDICATE_IDENTITY_MISMATCH
    type_status: str = TYPE_UNKNOWN
    role_status: str = ROLE_UNKNOWN
    grounding_status: str = GROUNDING_UNGROUNDED
    feasibility_status: str = FEASIBLE_UNKNOWN
    qualification: str = REJECTED_PREDICATE
    in_domain_catalogue: bool = True
    in_current_tree: bool = False
    executed_in_trace: bool = False
    evidence: Dict[str, Any] = field(default_factory=dict)
    actual_cause: str = ACTUAL_CAUSE_UNTESTED
    is_actual_cause: bool = False

    def __post_init__(self) -> None:
        self.actual_cause = ACTUAL_CAUSE_UNTESTED
        self.is_actual_cause = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "behavior_schema": self.behavior_schema,
            "required_predicate": self.required_predicate.to_dict(),
            "binding": dict(self.binding),
            "unbound_parameters": list(self.unbound_parameters),
            "predicate_match": self.predicate_match,
            "type_status": self.type_status,
            "role_status": self.role_status,
            "grounding_status": self.grounding_status,
            "feasibility_status": self.feasibility_status,
            "qualification": self.qualification,
            "in_domain_catalogue": self.in_domain_catalogue,
            "in_current_tree": self.in_current_tree,
            "executed_in_trace": self.executed_in_trace,
            "evidence": dict(self.evidence),
            "actual_cause": ACTUAL_CAUSE_UNTESTED,
            "is_actual_cause": False,
        }


class SemanticProducerQualifier:
    """Qualify catalogue/tree producers of a required predicate.

    Does not search producers of additional preconditions. Does not rank.
    """

    def __init__(self, ontology: Optional[SemanticOntologyProvider] = None) -> None:
        self.ontology = ontology

    def qualify_entry(
        self,
        entry: CatalogueEntry,
        required: StatePredicate,
        *,
        observe: Optional[ObserveFn] = None,
        in_current_tree: bool = False,
        executed_in_trace: bool = False,
        in_domain_catalogue: bool = True,
    ) -> SemanticProducerCandidate:
        matches: List[Tuple[StateEffect, Dict[str, str]]] = []
        polarity_hits = 0
        identity_hits = 0
        for effect in entry.contract.provides:
            identity_hits += 1
            binding = unify_terms(effect.key, required.key)
            if binding is None:
                continue
            grounded = StateEffect(
                key=apply_binding_to_text(effect.key, binding),
                value=effect.value,
                polarity=effect.polarity,
                metadata=dict(effect.metadata),
            )
            if effect_satisfies_predicate(grounded, required):
                matches.append((effect, binding))
            else:
                polarity_hits += 1
        if not matches:
            match_kind = (
                PREDICATE_POLARITY_MISMATCH if polarity_hits else PREDICATE_IDENTITY_MISMATCH
            )
            return SemanticProducerCandidate(
                behavior_schema=entry.behavior_id,
                required_predicate=required,
                predicate_match=match_kind,
                qualification=REJECTED_PREDICATE,
                grounding_status=GROUNDING_UNGROUNDED,
                in_domain_catalogue=in_domain_catalogue,
                in_current_tree=in_current_tree,
                executed_in_trace=executed_in_trace,
                evidence={"reason": match_kind, "note": "hard_reject_predicate"},
            )
        unique: List[Tuple[StateEffect, Dict[str, str]]] = []
        seen = set()
        for effect, binding in matches:
            token = tuple(sorted(binding.items()))
            if token in seen:
                continue
            seen.add(token)
            unique.append((effect, binding))
        if len(unique) > 1:
            return SemanticProducerCandidate(
                behavior_schema=entry.behavior_id,
                required_predicate=required,
                predicate_match=PREDICATE_MATCH,
                grounding_status=GROUNDING_AMBIGUOUS,
                qualification=AMBIGUOUS,
                in_domain_catalogue=in_domain_catalogue,
                in_current_tree=in_current_tree,
                executed_in_trace=executed_in_trace,
                evidence={
                    "bindings": [dict(b) for _e, b in unique],
                    "note": "multiple_unifications",
                },
            )
        effect, binding = unique[0]
        params = _param_map(entry)
        type_status, role_status, type_evidence, role_evidence = self._type_role(
            entry, effect, required, binding, params
        )
        raw_ground = grounding_status(entry, binding)
        ground = _map_grounding(raw_ground)
        names = [p.name for p in _parameters(entry)] or list(entry.parameter_schema)
        unbound = [n for n in names if n not in binding]
        feas, feas_evidence = self._feasibility(entry, binding, observe)
        qualification = self._qualification(type_status, role_status, ground, feas)
        return SemanticProducerCandidate(
            behavior_schema=entry.behavior_id,
            required_predicate=required,
            binding=dict(binding),
            unbound_parameters=list(unbound),
            predicate_match=PREDICATE_MATCH,
            type_status=type_status,
            role_status=role_status,
            grounding_status=ground,
            feasibility_status=feas,
            qualification=qualification,
            in_domain_catalogue=in_domain_catalogue,
            in_current_tree=in_current_tree,
            executed_in_trace=executed_in_trace,
            evidence={
                "type_checks": type_evidence,
                "role_checks": role_evidence,
                "feasibility": feas_evidence,
                "effect_key": effect.key,
                "bindings_from": ["required_predicate", "effect_unification", "schema_constants"],
            },
        )

    def qualify_catalogue(
        self,
        catalogue_entries: Sequence[CatalogueEntry],
        required: StatePredicate,
        *,
        observe: Optional[ObserveFn] = None,
        tree_schema_ids: Optional[Sequence[str]] = None,
        executed_schema_ids: Optional[Sequence[str]] = None,
    ) -> List[SemanticProducerCandidate]:
        tree = set(tree_schema_ids or [])
        executed = set(executed_schema_ids or [])
        out: List[SemanticProducerCandidate] = []
        for entry in catalogue_entries:
            out.append(
                self.qualify_entry(
                    entry,
                    required,
                    observe=observe,
                    in_current_tree=entry.behavior_id in tree,
                    executed_in_trace=entry.behavior_id in executed,
                    in_domain_catalogue=True,
                )
            )
        return out

    def _type_role(
        self,
        entry: CatalogueEntry,
        effect: StateEffect,
        required: StatePredicate,
        binding: Mapping[str, str],
        params: Mapping[str, BehaviorParameter],
    ) -> Tuple[str, str, List[Dict[str, Any]], List[Dict[str, Any]]]:
        type_status = TYPE_VALID
        role_status = ROLE_VALID
        type_rows: List[Dict[str, Any]] = []
        role_rows: List[Dict[str, Any]] = []
        _fun, required_args = parse_term(required.key)
        effect_roles = _effect_argument_roles(effect)
        req_roles = _required_argument_roles(required, self.ontology)
        req_types = _required_argument_types(required, self.ontology)

        for name, value in binding.items():
            param = params.get(name) or BehaviorParameter(name=name)
            symbol_type = None if self.ontology is None else self.ontology.type_of(value)
            observed_type = None if symbol_type is None else symbol_type.name
            declared_type = param.type
            if declared_type is None and req_types:
                # fall through; argument-position types checked below
                pass
            cmp = TYPE_UNKNOWN
            if self.ontology is not None:
                cmp = self.ontology.compatible_types(declared_type, observed_type)
            elif declared_type and observed_type:
                from btrace.shared.semantic_types import compatible_types as _ct

                cmp = _ct(declared_type, observed_type)
            elif declared_type or observed_type:
                cmp = TYPE_UNKNOWN
            else:
                cmp = TYPE_UNKNOWN
            type_status = _combine_status(type_status, cmp, TYPE_VALID, TYPE_UNKNOWN, TYPE_INCOMPATIBLE)
            type_rows.append(
                {
                    "parameter": name,
                    "symbol": value,
                    "declared_type": declared_type,
                    "observed_type": observed_type,
                    "status": cmp,
                }
            )
            if param.role:
                role_rows.append(
                    {
                        "parameter": name,
                        "parameter_role": param.role,
                        "status": ROLE_VALID,
                    }
                )

        if req_roles is not None:
            for index, req_role in enumerate(req_roles):
                effect_role = effect_roles[index] if index < len(effect_roles) else None
                cmp = compatible_roles(req_role, effect_role)
                role_status = _combine_status(
                    role_status, cmp, ROLE_VALID, ROLE_UNKNOWN, ROLE_INCOMPATIBLE
                )
                role_rows.append(
                    {
                        "argument_index": index,
                        "required_role": req_role,
                        "effect_role": effect_role,
                        "status": cmp,
                    }
                )
        else:
            # Predicate argument roles were not supplied: uncertainty, not validity.
            role_status = ROLE_UNKNOWN

        if req_types is not None:
            for index, req_type in enumerate(req_types):
                if index >= len(required_args):
                    break
                symbol = required_args[index]
                observed = None
                if self.ontology is not None:
                    spec = self.ontology.type_of(symbol)
                    observed = None if spec is None else spec.name
                cmp = TYPE_UNKNOWN
                if self.ontology is not None:
                    cmp = self.ontology.compatible_types(req_type, observed)
                type_status = _combine_status(
                    type_status, cmp, TYPE_VALID, TYPE_UNKNOWN, TYPE_INCOMPATIBLE
                )
                type_rows.append(
                    {
                        "argument_index": index,
                        "declared_type": req_type,
                        "observed_type": observed,
                        "status": cmp,
                    }
                )

        if not type_rows:
            type_status = TYPE_UNKNOWN
        if not role_rows:
            role_status = ROLE_UNKNOWN
        return type_status, role_status, type_rows, role_rows

    def _feasibility(
        self,
        entry: CatalogueEntry,
        binding: Mapping[str, str],
        observe: Optional[ObserveFn],
    ) -> Tuple[str, Dict[str, Any]]:
        grounded = ground_behavior(entry, binding)
        if observe is None:
            if any("?" in pred.key for pred in entry.contract.requires):
                return FEASIBLE_UNKNOWN, {"reason": "no_observed_state_ungrounded_requires"}
            if not entry.contract.requires:
                return FEASIBLE_IMMEDIATELY, {"reason": "no_requires"}
            return FEASIBLE_UNKNOWN, {"reason": "no_observed_state"}
        checked = 0
        unsatisfied: List[str] = []
        unknown: List[str] = []
        still_open: List[str] = []
        for pred in grounded.requires:
            if "?" in pred.key:
                still_open.append(pred.key)
                continue
            checked += 1
            available, value = observe(pred.key)
            holds = predicate_holds(pred, available, value)
            if holds is True:
                continue
            if holds is None:
                unknown.append(pred.key)
            else:
                unsatisfied.append(pred.key)
        evidence = {
            "requirements_checked": checked,
            "unsatisfied": unsatisfied,
            "unknown_observations": unknown,
            "ungrounded_requirements": still_open,
        }
        if still_open and not unsatisfied and not unknown and checked == 0:
            return FEASIBLE_UNKNOWN, evidence
        if unknown and not unsatisfied:
            return FEASIBLE_UNKNOWN, evidence
        if unsatisfied:
            return FEASIBLE_REQUIRES_STATE, evidence
        if still_open:
            return FEASIBLE_UNKNOWN, evidence
        if checked == 0 and not grounded.requires:
            return FEASIBLE_IMMEDIATELY, evidence
        if checked == 0:
            return FEASIBLE_UNKNOWN, evidence
        return FEASIBLE_IMMEDIATELY, evidence

    def _qualification(
        self,
        type_status: str,
        role_status: str,
        grounding: str,
        feasibility: str,
    ) -> str:
        if type_status == TYPE_INCOMPATIBLE:
            return REJECTED_TYPE
        if role_status == ROLE_INCOMPATIBLE:
            return REJECTED_ROLE
        if grounding == GROUNDING_AMBIGUOUS:
            return AMBIGUOUS
        if grounding in {GROUNDING_PARTIALLY_GROUNDED, GROUNDING_UNGROUNDED}:
            return PARTIAL_GROUNDING
        if feasibility == FEASIBLE_REQUIRES_STATE:
            return REQUIRES_ADDITIONAL_STATE
        if feasibility == FEASIBLE_INFEASIBLE:
            return REQUIRES_ADDITIONAL_STATE
        if type_status == TYPE_UNKNOWN:
            return QUALIFIED_WITH_UNKNOWN_TYPES
        return QUALIFIED


def qualification_metrics(candidates: Sequence[SemanticProducerCandidate]) -> Dict[str, Any]:
    raw = len(candidates)
    retained = [c for c in candidates if c.qualification not in HARD_REJECT]
    rejected = [c for c in candidates if c.qualification in HARD_REJECT]
    def count(attr: str, value: str) -> int:
        return sum(1 for c in candidates if getattr(c, attr) == value)

    qualified_n = len(retained)
    reduction = None if raw == 0 else 1.0 - (qualified_n / raw)
    return {
        "raw_domain_producer_count": raw,
        "qualified_producer_count": qualified_n,
        "hard_rejected_count": len(rejected),
        "fully_grounded_count": count("grounding_status", GROUNDING_FULLY_GROUNDED),
        "partial_grounded_count": count("grounding_status", GROUNDING_PARTIALLY_GROUNDED),
        "ambiguous_count": count("grounding_status", GROUNDING_AMBIGUOUS),
        "type_valid": count("type_status", TYPE_VALID),
        "type_unknown": count("type_status", TYPE_UNKNOWN),
        "type_rejected": count("type_status", TYPE_INCOMPATIBLE),
        "role_valid": count("role_status", ROLE_VALID),
        "role_unknown": count("role_status", ROLE_UNKNOWN),
        "role_rejected": count("role_status", ROLE_INCOMPATIBLE),
        "immediately_feasible": count("feasibility_status", FEASIBLE_IMMEDIATELY),
        "requires_additional_state": count("feasibility_status", FEASIBLE_REQUIRES_STATE),
        "unknown_feasibility": count("feasibility_status", FEASIBLE_UNKNOWN),
        "reduction": reduction,
        "qualification_counts": {
            c.qualification: sum(1 for x in candidates if x.qualification == c.qualification)
            for c in candidates
        },
    }


def executed_grounding_mismatch(
    *,
    schema_id: str,
    required: StatePredicate,
    executed_parameters: Mapping[str, Any],
    qualified_binding: Mapping[str, str],
) -> Optional[Dict[str, Any]]:
    """Descriptive mismatch: executed instance grounding vs required-effect binding."""
    conflicts = {}
    for name, needed in qualified_binding.items():
        have = executed_parameters.get(name)
        if have is None:
            continue
        if str(have) != str(needed):
            conflicts[name] = {"executed": have, "required_unification": needed}
    if not conflicts:
        return None
    return {
        "behavior_schema": schema_id,
        "required_predicate": required.to_dict(),
        "conflicts": conflicts,
        "note": "not_WRONG_PARAMETER_actual_cause",
        "actual_cause": ACTUAL_CAUSE_UNTESTED,
    }
