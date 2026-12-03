"""KIOS world-definition action schemas as a generic DomainBehaviorCatalogue.

BTRACE core never opens world_definition.json. This adapter does.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Union

from btrace.integrations.kios.contracts import load_world_definition
from btrace.integrations.kios.world_blackboard import object_property_key, object_property_status
from btrace.shared.behavior_contract import SOURCE_DECLARED_DOMAIN_MODEL, BehaviorContract
from btrace.shared.domain_catalogue import CatalogueEntry, DomainBehaviorCatalogue, parse_term, placeholder_name
from btrace.shared.semantic_types import BehaviorParameter
from btrace.shared.effect_commit import COMMIT_DURING_EXECUTION
from btrace.shared.state_model import EFFECT_ADD, EFFECT_DELETE, StateEffect, StatePredicate

_PLACEHOLDER = re.compile(r"\?\w+")
_SCHEMA_LITERAL = re.compile(r"\(?(not )?\(?(\w+) (\??\w+)? ?(\??\w+)?\)?\)?")


def _parse_schema_literal(item: str) -> Optional[Dict[str, Any]]:
    match = _SCHEMA_LITERAL.match(str(item).strip())
    if not match:
        return None
    status, property_name, object_name, property_value = match.groups()
    return {
        "property_name": property_name,
        "object_name": object_name,
        "property_value": property_value if property_value else None,
        "status": False if status else True,
    }


def schema_ground(
    action_name: str,
    params: Sequence[str],
    world_definition: Mapping[str, Any],
) -> tuple:
    actions = (world_definition or {}).get("actions") or {}
    action_data = actions.get(action_name)
    if not action_data:
        raise KeyError(action_name)
    template = str(action_data.get("template") or "")
    preconditions = list(action_data.get("precondition") or [])
    effects = list(action_data.get("effect") or [])
    placeholders = _PLACEHOLDER.findall(template)
    grounded_pre = list(preconditions)
    grounded_eff = list(effects)
    for index, placeholder in enumerate(placeholders):
        if index >= len(params):
            break
        token = re.escape(placeholder)
        replacement = params[index]
        grounded_pre = [re.sub(token, replacement, item) for item in grounded_pre]
        grounded_eff = [re.sub(token, replacement, item) for item in grounded_eff]
    return (
        [_parse_schema_literal(item) for item in grounded_pre if _parse_schema_literal(item)],
        [_parse_schema_literal(item) for item in grounded_eff if _parse_schema_literal(item)],
    )


def _props_to_predicates(props: Sequence[Any]) -> List[StatePredicate]:
    out: List[StatePredicate] = []
    for prop in props:
        if prop is None:
            continue
        key = object_property_key(prop)
        status = object_property_status(prop)
        out.append(StatePredicate(key=key, value=bool(status), negated=False))
    return out


def _props_to_effects(props: Sequence[Any]) -> List[StateEffect]:
    out: List[StateEffect] = []
    for prop in props:
        if prop is None:
            continue
        key = object_property_key(prop)
        status = object_property_status(prop)
        out.append(
            StateEffect(
                key=key,
                value=True,
                polarity=EFFECT_ADD if status else EFFECT_DELETE,
            )
        )
    return out


def schema_placeholders(template: str) -> List[str]:
    return [token[1:] for token in _PLACEHOLDER.findall(template or "")]


class KiosDomainBehaviorCatalogue(DomainBehaviorCatalogue):
    """Every action schema in the KIOS world definition, independent of the BT."""

    def __init__(self, entries: Optional[Sequence[CatalogueEntry]] = None) -> None:
        super().__init__(entries)

    @classmethod
    def from_world_definition(
        cls,
        world_definition: Optional[Mapping[str, Any]] = None,
        *,
        world_definition_path: Optional[Union[str, Path]] = None,
        exclude_schemas: Optional[Sequence[str]] = None,
    ) -> "KiosDomainBehaviorCatalogue":
        """Build catalogue from world definition.

        ``exclude_schemas`` / env ``BTRACE_EVAL_CATALOGUE_EXCLUDE`` (comma-separated)
        are **evaluation-only** knowledge ablations (R7). When unset, behavior is
        identical to pre-R7. Does not change causal algorithms.
        """
        import os

        world = (
            dict(world_definition)
            if world_definition is not None
            else load_world_definition(world_definition_path)
        )
        catalogue = cls()
        if not world:
            return catalogue
        excluded = {str(s).strip() for s in (exclude_schemas or []) if str(s).strip()}
        env_ex = (os.environ.get("BTRACE_EVAL_CATALOGUE_EXCLUDE") or "").strip()
        if env_ex:
            excluded |= {p.strip() for p in env_ex.split(",") if p.strip()}
        actions = world.get("actions") or {}
        for action_name, action_data in actions.items():
            if str(action_name) in excluded:
                continue
            template = str((action_data or {}).get("template") or "")
            params = [f"?{name}" for name in schema_placeholders(template)]
            try:
                pre, effects = schema_ground(action_name, params, world)
            except Exception:
                continue
            requires = _props_to_predicates(pre)
            provides = _props_to_effects(effects)
            for effect in provides:
                _fun, args = parse_term(effect.key)
                effect.metadata["argument_roles"] = [placeholder_name(a) for a in args]
                effect.metadata["argument_role_source"] = "world_definition_placeholders"
            names = schema_placeholders(template)
            param_specs = [
                BehaviorParameter(
                    name=name,
                    type=None,
                    role=name,
                    metadata={"source": "world_definition.template", "type_source": "UNKNOWN"},
                )
                for name in names
            ]
            parameters = {name: f"?{name}" for name in schema_placeholders(template)}
            contract = BehaviorContract(
                behavior_id=str(action_name),
                requires=requires,
                provides=provides,
                reads=[p.key for p in requires],
                writes=[e.key for e in provides],
                parameters=parameters,
                source=SOURCE_DECLARED_DOMAIN_MODEL,
                effect_commit_policy=COMMIT_DURING_EXECUTION,
                metadata={
                    "adapter": "kios",
                    "schema_id": action_name,
                    "predicate": action_name,
                    "signature": template,
                    "kios_sim_commit_attribute": "hasTakenEffect",
                    "kios_sim_status_at_commit": "RUNNING",
                    "parameterized": True,
                },
            )
            catalogue.add(
                CatalogueEntry(
                    behavior_id=str(action_name),
                    contract=contract,
                    parameter_schema=names,
                    parameters=param_specs,
                    signature=template or action_name,
                    metadata=dict(contract.metadata),
                    source=SOURCE_DECLARED_DOMAIN_MODEL,
                )
            )
        return catalogue

    def get_catalogue(self) -> Optional[DomainBehaviorCatalogue]:
        return self
