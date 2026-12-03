"""
MIOS-free symbolic execution of a KIOS behavior-tree skeleton, traced for BTrace.

KIOS's own ``BehaviorTreeStewardship.sk_sim_run`` first instantiates real
``ActionNode`` objects, which build MIOS robot commands from a MongoDB-backed
scene.  For explanation experiments we only need the symbolic semantics, so this
module builds the same tree out of KIOS's own classes but instantiates
``ActionNodeSim`` directly: real ``ConditionNode`` checks against the real
``WorldInterface``, real grounded effects, no robot backend.  This mirrors the
BTPG symbolic VirtualHome path, which also runs without Unity.

Faults are configuration for the *run*; they are never passed to BTrace.  Callers
stamp fault ground truth into artifact metadata after the pipeline finishes, the
same rule the BTPG fault suite follows.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional

from btrace.integrations.kios.naming import canonical_kios_name, parse_kios_name
from btrace.integrations.kios.structure_map import structure_map_from_kios_tree
from btrace.integrations.kios.tick_adapter import KiosTickAdapter, status_name
from btrace.integrations.kios.world_blackboard import remove_predicate_from_world
from btrace.shared.data_types import FailureNode, TickRecord

_TIMEOUT_SUMMARY = (
    "Behavior tree tick returns timeout! The reason could be: an action node is being "
    "ticked repeatedly while the condition for the next step can not be satisfied; two "
    "actions are in one sequence and the tree got stuck here. the tree is not well-structured."
)
_FAILURE_SUMMARY = (
    "Behavior tree tick returns failure. The reason could be: A condition failed and an "
    "action to satisfy it is not present; An action node failed and no alternative is "
    "available; the node is against the definition in domain knowledge; The tree is not "
    "well-structured."
)


@dataclass
class BlockActionFault:
    """Force a named action to report FAILURE (BTPG ``block_action`` analogue)."""

    action: str

    def matches(self, node_name: str) -> bool:
        parsed = parse_kios_name(node_name)
        target = self.action.strip()
        if parsed is None:
            return canonical_kios_name(node_name) == target
        return target in (parsed.signature, parsed.predicate, canonical_kios_name(node_name))


# Benchmark-evaluation fidelity modes for one-shot RemovePredicateFault.
# Default remains LEGACY so historical evaluation commands stay reproducible.
# CORRECTED is opt-in via run_kios_skeleton / evaluation scripts only.
# Production BTRACE causal inference does not branch on this flag.
PREDICATE_REMOVAL_FIDELITY_LEGACY = "legacy"
PREDICATE_REMOVAL_FIDELITY_CORRECTED = "corrected"
DEFAULT_PREDICATE_REMOVAL_FIDELITY = PREDICATE_REMOVAL_FIDELITY_LEGACY


@dataclass
class RemovePredicateFault:
    """Delete an established world fact after a given tick (``remove_predicate``)."""

    key: str
    at_tick: int


def apply_remove_predicate_fault(
    world: Any,
    key: str,
    *,
    fidelity: str = DEFAULT_PREDICATE_REMOVAL_FIDELITY,
) -> None:
    """Apply a one-shot predicate removal under the requested fidelity mode.

    LEGACY (historical / default):
        clear_world() then read → operates on an empty world → total wipe.

    CORRECTED (faithful single-predicate removal):
        read → remove only ``key`` → clear → load modified world.
        Unrelated predicates are preserved (same pattern as PersistentRemovalFault).
    """
    mode = str(fidelity or DEFAULT_PREDICATE_REMOVAL_FIDELITY).strip().lower()
    if mode == PREDICATE_REMOVAL_FIDELITY_CORRECTED:
        state = world.get_world_to_json()
        modified = remove_predicate_from_world(state, key)
        world.clear_world()
        world.load_world_from_json(modified)
        return
    # LEGACY_ORIGINAL — preserve historical wipe semantics for Track A.
    world.clear_world()
    world.load_world_from_json(
        remove_predicate_from_world(world.get_world_to_json(), key)
    )


@dataclass
class EnsureStateBeforeBehaviorHook:
    """One-shot world mutation immediately before a named behavior's ``update``.

    Anchored by exact consumer node name — not a raw tick index.
    """

    consumer_name: str
    state_key: str
    state_value: Any = True
    applied: bool = False
    applied_on_node: Optional[str] = None


@dataclass
class PersistentRemovalFault:
    """Delete a world fact after every tick (survives into later repair attempts)."""

    key: str


@dataclass
class NullEffectFault:
    """Build the matching action with empty effects (silent no-op, stays RUNNING)."""

    action: str

    def matches(self, node_name: str) -> bool:
        return BlockActionFault(self.action).matches(node_name)


@dataclass
class KiosSymbolicRunResult:
    """KIOS ``TreeResult`` fields plus the BTrace inputs captured during the run."""

    result: str
    summary: str
    final_node: Optional[Dict[str, Any]]
    world_state: Dict[str, Any]
    tick_records: List[TickRecord] = field(default_factory=list)
    structure_map: Dict[str, FailureNode] = field(default_factory=dict)
    tick_count: int = 0
    fault_applied: bool = False

    def to_tree_result_json(self) -> Dict[str, Any]:
        """Same four fields KIOS's ``TreeResult.to_json`` produces."""
        return {
            "result": self.result,
            "summary": self.summary,
            "final_node": self.final_node,
            "world_state": self.world_state,
        }


def _require_kios():
    try:
        import py_trees
        from kios_bt.behavior_nodes import ActionNodeSim, ConditionNode
        from kios_bt.data_types import Action, Condition, ObjectProperty
        from kios_utils.pybt_test import fix_node_name
        from kios_utils.skeleton_parser import ground_action, parse_node_name, parse_node_type
        from kios_world.world_interface import WorldInterface
    except Exception as exc:  # pragma: no cover - depends on local KIOS install
        raise RuntimeError(
            "kios_bt_planning is not importable. Add kios-main/kios_bt_planning to "
            "sys.path and set KIOS_DATA_DIR to the KIOS data directory."
        ) from exc
    return {
        "py_trees": py_trees,
        "ActionNodeSim": ActionNodeSim,
        "ConditionNode": ConditionNode,
        "Action": Action,
        "Condition": Condition,
        "ObjectProperty": ObjectProperty,
        "fix_node_name": fix_node_name,
        "ground_action": ground_action,
        "parse_node_name": parse_node_name,
        "parse_node_type": parse_node_type,
        "WorldInterface": WorldInterface,
    }


def build_symbolic_tree(
    skeleton: Mapping[str, Any],
    world_interface: Any,
    *,
    block_actions: Optional[List[BlockActionFault]] = None,
    null_effect_actions: Optional[List[NullEffectFault]] = None,
) -> Any:
    """Build a KIOS tree whose actions are ``ActionNodeSim`` (no robot backend).

    Mirrors ``BehaviorTreeFactory.from_skeleton_to_tree_root``; the only difference
    is the action node class, which is what removes the MIOS/MongoDB dependency.
    """
    kios = _require_kios()
    py_trees = kios["py_trees"]
    identifiers = itertools.count()
    blocks = list(block_actions or [])
    nulls = list(null_effect_actions or [])

    def build(node: Mapping[str, Any]) -> Any:
        name = str(node.get("name", ""))
        node_type = kios["parse_node_type"](name)
        summary = node.get("summary", "")

        if node_type in ("selector", "sequence", "parallel"):
            if node_type == "selector":
                composite = py_trees.composites.Selector(
                    name=kios["fix_node_name"](name), memory=False
                )
            elif node_type == "sequence":
                composite = py_trees.composites.Sequence(
                    name=kios["fix_node_name"](name), memory=False
                )
            else:
                composite = py_trees.composites.Parallel(
                    name=kios["fix_node_name"](name),
                    policy=py_trees.common.ParallelPolicy.SuccessOnAll(),
                )
            for child in node.get("children") or []:
                composite.add_child(build(child))
            return composite

        parsed = kios["parse_node_name"](name)
        identifier = node.get("identifier", next(identifiers))

        if node_type in ("condition", "precondition", "target"):
            prop = kios["ObjectProperty"](
                object_name=parsed.params[0],
                property_name=parsed.itemname,
                property_value=parsed.params[1] if len(parsed.params) == 2 else None,
                status=True,
            )
            return kios["ConditionNode"](
                kios["Condition"](
                    summary=summary,
                    identifier=identifier,
                    name=name,
                    conditions=[prop],
                ),
                world_interface,
                None,
            )

        if node_type == "action":
            _, effects = kios["ground_action"](parsed.itemname, parsed.params)
            if any(fault.matches(name) for fault in nulls):
                effects = []
            will_fail = any(fault.matches(name) for fault in blocks)
            return kios["ActionNodeSim"](
                kios["Action"](
                    summary=summary,
                    identifier=identifier,
                    name=name,
                    effects=effects,
                ),
                world_interface,
                willFail=will_fail,
            )

        raise ValueError(f"unknown KIOS node type in name {name!r}")

    return build(skeleton)


def _node_metadata(node: Any) -> Optional[Dict[str, Any]]:
    """``TreeResult.final_node``-shaped dict for a tip node."""
    if node is None:
        return None
    meta = getattr(node, "action", None) or getattr(node, "condition", None)
    if meta is None:
        return {"name": canonical_kios_name(getattr(node, "name", "unknown"))}
    to_json = getattr(meta, "to_json", None)
    if callable(to_json):
        payload = to_json()
        payload["name"] = canonical_kios_name(str(payload.get("name", "")))
        return payload
    return {"name": canonical_kios_name(getattr(meta, "name", ""))}


def _iter_tree_nodes(root: Any) -> List[Any]:
    out: List[Any] = []
    stack = [root]
    while stack:
        node = stack.pop()
        out.append(node)
        children = getattr(node, "children", None) or []
        stack.extend(list(children))
    return out


def _exact_name_matches(root: Any, name: str) -> List[Any]:
    target = str(name)
    return [
        n
        for n in _iter_tree_nodes(root)
        if canonical_kios_name(getattr(n, "name", "")) == canonical_kios_name(target)
        or str(getattr(n, "name", "")) == target
    ]


def install_ensure_state_before_behavior(
    root: Any,
    world: Any,
    hook: EnsureStateBeforeBehaviorHook,
    *,
    apply_state_fn: Any,
) -> Dict[str, Any]:
    """Wrap the unique consumer node's update to mutate world once before it runs."""
    matches = _exact_name_matches(root, hook.consumer_name)
    if len(matches) == 0:
        return {"ok": False, "reason": "consumer_not_found", "matches": 0}
    if len(matches) > 1:
        return {"ok": False, "reason": "AMBIGUOUS_CONSUMER", "matches": len(matches)}
    node = matches[0]
    original_update = node.update

    def update_with_ensure(*args: Any, **kwargs: Any) -> Any:
        if not hook.applied:
            state = world.get_world_to_json()
            new_state = apply_state_fn(state, hook.state_key, hook.state_value)
            world.clear_world()
            world.load_world_from_json(new_state)
            hook.applied = True
            hook.applied_on_node = str(getattr(node, "name", hook.consumer_name))
        return original_update(*args, **kwargs)

    node.update = update_with_ensure  # type: ignore[method-assign]
    return {
        "ok": True,
        "consumer": hook.consumer_name,
        "node_name": str(getattr(node, "name", "")),
        "matches": 1,
    }


def run_kios_skeleton(
    skeleton: Mapping[str, Any],
    world_state: Mapping[str, Any],
    *,
    loop_max: int = 100,
    block_actions: Optional[List[BlockActionFault]] = None,
    remove_predicates: Optional[List[RemovePredicateFault]] = None,
    persistent_removals: Optional[List[PersistentRemovalFault]] = None,
    null_effect_actions: Optional[List[NullEffectFault]] = None,
    ensure_before_behaviors: Optional[List[EnsureStateBeforeBehaviorHook]] = None,
    adapter: Optional[KiosTickAdapter] = None,
    include_composites_in_structure_map: bool = True,
    exclude_node_types: Optional[List[str]] = None,
    predicate_removal_fidelity: str = DEFAULT_PREDICATE_REMOVAL_FIDELITY,
) -> KiosSymbolicRunResult:
    """Tick a KIOS skeleton symbolically and capture a BTrace-ready trace.

    ``exclude_node_types`` drops KIOS node types (typically ``target``) from both
    the structure map and the event stream.  A ``target:`` node restates the mission
    goal, so leaving it in makes it the highest-responsibility failing node and it
    tends to win root-cause selection over the step that actually broke.

    New optional fault forms (defaults keep existing callers unchanged):
    ``persistent_removals`` and ``null_effect_actions``.

    ``predicate_removal_fidelity`` is evaluation infrastructure only:
    ``legacy`` (default) preserves historical RemovePredicateFault wipe semantics;
    ``corrected`` performs faithful single-predicate removal. Causal diagnosis code
    does not interpret this flag.
    """
    kios = _require_kios()
    py_trees = kios["py_trees"]

    world = kios["WorldInterface"]()
    world.load_world_from_json(dict(world_state))

    root = build_symbolic_tree(
        skeleton,
        world,
        block_actions=block_actions,
        null_effect_actions=null_effect_actions,
    )
    ensure_hooks = list(ensure_before_behaviors or [])
    if ensure_hooks:
        # Local import avoids circular dependency at module load.
        from btrace.integrations.kios.counterfactual_executor import apply_state_key

        for hook in ensure_hooks:
            install_ensure_state_before_behavior(
                root, world, hook, apply_state_fn=apply_state_key
            )
    tree = py_trees.trees.BehaviourTree(root)
    tree.setup()

    excluded = frozenset(exclude_node_types or ())
    structure_map = structure_map_from_kios_tree(
        root,
        include_composites=include_composites_in_structure_map,
        exclude_node_types=excluded,
    )
    tracer = adapter or KiosTickAdapter(exclude_node_types=excluded)
    tracer.configure_structure_map(structure_map)

    removals = sorted(remove_predicates or [], key=lambda f: f.at_tick)
    persistent = list(persistent_removals or [])
    fault_applied = bool(block_actions or null_effect_actions or persistent)
    removal_fidelity = str(
        predicate_removal_fidelity or DEFAULT_PREDICATE_REMOVAL_FIDELITY
    ).strip().lower()

    result = "timeout"
    summary = _TIMEOUT_SUMMARY

    for tick_index in range(loop_max):
        tree.tick()

        for fault in removals:
            if fault.at_tick == tick_index:
                apply_remove_predicate_fault(
                    world, fault.key, fidelity=removal_fidelity
                )
                fault_applied = True

        if persistent:
            # Already faithful (read → modify → clear → load). Do not alter for symmetry.
            state = world.get_world_to_json()
            for fault in persistent:
                state = remove_predicate_from_world(state, fault.key)
            world.clear_world()
            world.load_world_from_json(state)
            fault_applied = True

        tracer.record_tick(root, world.get_world_to_json(), tick=tick_index)

        status = status_name(root.status)
        if status == "SUCCESS":
            result, summary = "success", "Behavior tree tick returns success"
            break
        if status == "FAILURE":
            result, summary = "failure", _FAILURE_SUMMARY
            break

    final_world = world.get_world_to_json()
    tip = root.tip() if result != "success" else None
    final_node = _node_metadata(tip)

    if result != "success":
        # Without a FAILURE event the trace would end on RUNNING and BTrace would
        # score the mission as successful; KIOS reports these runs as failures.
        last_status = status_name(root.status)
        if last_status != "FAILURE" and final_node is not None:
            tracer.record_terminal_failure(
                str(final_node.get("name", "unknown")),
                world_state=final_world,
            )

    return KiosSymbolicRunResult(
        result=result,
        summary=summary,
        final_node=final_node,
        world_state=final_world,
        tick_records=list(tracer.tick_records),
        structure_map=structure_map,
        tick_count=len(tracer.tick_records),
        fault_applied=fault_applied or bool(block_actions),
    )
