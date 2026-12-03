"""KIOS domain model → generic BTRACE :class:`BehaviorContract`.

Lives only in the KIOS integration. Core never imports this module, nor
``ground_action`` / ``world_definition.json``.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple, Union

from btrace.integrations.kios.naming import parse_kios_name, parse_kios_node_type
from btrace.integrations.kios.world_blackboard import object_property_key, object_property_status
from btrace.shared.behavior_contract import (
    SOURCE_DECLARED_DOMAIN_MODEL,
    BehaviorContract,
    NodeRef,
)
from btrace.shared.effect_commit import COMMIT_DURING_EXECUTION
from btrace.shared.data_types import FailureNode
from btrace.shared.state_model import (
    ROLE_MECHANISM,
    ROLE_OUTCOME,
    ROLE_STATE_REQUIREMENT,
    EFFECT_ADD,
    EFFECT_DELETE,
    StateEffect,
    StatePredicate,
)

GroundActionFn = Callable[[str, List[str]], Tuple[List[Any], List[Any]]]

_PLACEHOLDER = re.compile(r"\?\w+")
_LITERAL = re.compile(r"\(?(not )?\(?(\w+) (\w+)? ?(\w+)?\)?\)?")


def default_world_definition_path() -> Optional[Path]:
    env = os.environ.get("KIOS_DATA_DIR")
    if env:
        try:
            root = Path(env.format(username=os.getlogin()))
        except Exception:
            root = Path(env)
        candidate = root / "world_definition.json"
        if candidate.is_file():
            return candidate
    return None


def load_world_definition(path: Optional[Union[str, Path]] = None) -> Optional[Dict[str, Any]]:
    file_path = Path(path) if path else default_world_definition_path()
    if file_path is None or not file_path.is_file():
        return None
    return json.loads(file_path.read_text(encoding="utf-8"))


def default_ground_action() -> Optional[GroundActionFn]:
    try:
        from kios_utils.skeleton_parser import ground_action
    except Exception:
        return None
    return ground_action


def ground_from_world_definition(
    action_name: str,
    params: Sequence[str],
    world_definition: Mapping[str, Any],
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Ground preconditions/effects from JSON. Adapter-local; not used by core."""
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
        [_parse_literal(item) for item in grounded_pre if _parse_literal(item)],
        [_parse_literal(item) for item in grounded_eff if _parse_literal(item)],
    )


def parameter_map(action_name: str, params: Sequence[str], world_definition: Mapping[str, Any]) -> Dict[str, str]:
    actions = (world_definition or {}).get("actions") or {}
    template = str((actions.get(action_name) or {}).get("template") or "")
    placeholders = [p[1:] for p in _PLACEHOLDER.findall(template)]
    out: Dict[str, str] = {}
    for index, name in enumerate(placeholders):
        if index < len(params):
            out[name] = params[index]
    if not out:
        for index, value in enumerate(params):
            out[f"arg{index}"] = value
    return out


def _parse_literal(item: str) -> Optional[Dict[str, Any]]:
    match = _LITERAL.match(str(item).strip())
    if not match:
        return None
    status, property_name, object_name, property_value = match.groups()
    return {
        "property_name": property_name,
        "object_name": object_name,
        "property_value": property_value if property_value else None,
        "status": False if status else True,
    }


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


class KiosBehaviorContractProvider:
    """Translate KIOS action/condition semantics into generic contracts."""

    def __init__(
        self,
        *,
        world_definition: Optional[Mapping[str, Any]] = None,
        world_definition_path: Optional[Union[str, Path]] = None,
        ground_action: Optional[GroundActionFn] = None,
        use_kios_runtime_grounder: bool = True,
        structure_map: Optional[Mapping[str, FailureNode]] = None,
    ) -> None:
        self._world = (
            dict(world_definition)
            if world_definition is not None
            else load_world_definition(world_definition_path)
        )
        if ground_action is not None:
            self._ground_action = ground_action
        elif use_kios_runtime_grounder:
            self._ground_action = default_ground_action()
        else:
            self._ground_action = None
        self._structure_map = dict(structure_map or {})
        self._cache: Dict[str, Optional[BehaviorContract]] = {}

    def get_contract(self, node: NodeRef) -> Optional[BehaviorContract]:
        if isinstance(node, FailureNode):
            behavior_id = node.node_name
            node_type = node.node_type
        else:
            behavior_id = str(node)
            mapped = self._structure_map.get(behavior_id)
            node_type = mapped.node_type if mapped is not None else None
        if behavior_id in self._cache:
            return self._cache[behavior_id]
        contract = self._build(behavior_id, node_type)
        self._cache[behavior_id] = contract
        return contract

    def _build(self, behavior_id: str, node_type: Optional[str]) -> Optional[BehaviorContract]:
        kios_type = parse_kios_node_type(behavior_id)
        parsed = parse_kios_name(behavior_id)
        if kios_type in {"sequence", "selector", "parallel"}:
            return None
        if parsed is None:
            return None
        if kios_type == "action" or node_type == "Action":
            return self._action_contract(behavior_id, parsed)
        if kios_type in {"precondition", "condition", "target"} or node_type == "Condition":
            return self._condition_contract(behavior_id, parsed, kios_type or "condition")
        return None

    def _action_contract(self, behavior_id: str, parsed) -> Optional[BehaviorContract]:
        try:
            preconditions, effects = self._ground(parsed.predicate, parsed.params)
        except Exception:
            return None
        requires = _props_to_predicates(preconditions)
        provides = _props_to_effects(effects)
        parameters = (
            parameter_map(parsed.predicate, parsed.params, self._world)
            if self._world
            else {f"arg{i}": p for i, p in enumerate(parsed.params)}
        )
        return BehaviorContract(
            behavior_id=behavior_id,
            requires=requires,
            provides=provides,
            reads=[p.key for p in requires],
            writes=[e.key for e in provides],
            parameters=parameters,
            source=SOURCE_DECLARED_DOMAIN_MODEL,
            effect_commit_policy=COMMIT_DURING_EXECUTION,
            metadata={
                "adapter": "kios",
                "kios_node_type": "action",
                "predicate": parsed.predicate,
                "schema_id": parsed.predicate,
                "semantic_role": ROLE_MECHANISM,
                "grounding": "ground_action" if self._ground_action is not None else "world_definition",
                "kios_sim_commit_attribute": "hasTakenEffect",
            },
        )

    def _condition_contract(self, behavior_id: str, parsed, kios_type: str) -> BehaviorContract:
        key = parsed.signature
        role = "goal" if kios_type == "target" else "observation"
        if kios_type == "target":
            semantic_role = ROLE_OUTCOME
        else:
            semantic_role = ROLE_STATE_REQUIREMENT
        pred = StatePredicate(
            key=key,
            value=True,
            negated=False,
            metadata={"semantic_role": semantic_role},
        )
        return BehaviorContract(
            behavior_id=behavior_id,
            requires=[pred],
            provides=[],
            reads=[key],
            writes=[],
            parameters={f"arg{i}": p for i, p in enumerate(parsed.params)},
            source=SOURCE_DECLARED_DOMAIN_MODEL,
            metadata={
                "adapter": "kios",
                "kios_node_type": kios_type,
                "predicate": parsed.predicate,
                "role": role,
                "semantic_role": semantic_role,
                "provides_state": False,
            },
        )

    def _ground(self, predicate: str, params: List[str]) -> Tuple[List[Any], List[Any]]:
        if self._ground_action is not None:
            return self._ground_action(predicate, list(params))
        if self._world is None:
            raise RuntimeError("no KIOS domain model available")
        return ground_from_world_definition(predicate, params, self._world)
