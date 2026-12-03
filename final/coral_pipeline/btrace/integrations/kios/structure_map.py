"""
BTrace ``structure_map`` builders for KIOS behavior trees.

Two entry points, both producing ``Dict[str, FailureNode]`` keyed by a **unique
path identity** (``display_name@0/1/2`` — child-index path from the root):

* :func:`structure_map_from_kios_skeleton` — pure JSON, no KIOS import required.
* :func:`structure_map_from_kios_tree` — walks a live py_trees root built by KIOS.

Keying by path prevents duplicate display names (e.g. three identical
``precondition: hold(...)`` leaves under different color branches) from
collapsing into a single map entry.

Declared ``blackboard_reads`` / ``blackboard_writes`` drive Step 3 key-overlap edges
and Step 1 provenance, so actions are grounded through KIOS's own ``ground_action``
when it is importable.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Tuple

from btrace.integrations.kios.naming import (
    btrace_node_type,
    canonical_kios_name,
    child_path,
    display_kios_name,
    is_composite_type,
    make_node_identity,
    parse_kios_name,
    parse_kios_node_type,
)
from btrace.integrations.kios.world_blackboard import object_property_key
from btrace.shared.data_types import FailureNode

GroundActionFn = Callable[[str, List[str]], Tuple[List[Any], List[Any]]]


def default_ground_action() -> Optional[GroundActionFn]:
    """KIOS's ``ground_action`` when the package is importable, else ``None``."""
    try:
        from kios_utils.skeleton_parser import ground_action
    except Exception:
        return None
    return ground_action


def _grounded_keys(
    predicate: str,
    params: List[str],
    ground_action: Optional[GroundActionFn],
) -> Tuple[List[str], List[str]]:
    if ground_action is None:
        return [], []
    try:
        preconditions, effects = ground_action(predicate, params)
    except Exception:
        return [], []
    reads = [object_property_key(p) for p in preconditions or []]
    writes = [object_property_key(e) for e in effects or []]
    return reads, writes


def _leaf_access_keys(
    node_type: str,
    name: str,
    ground_action: Optional[GroundActionFn],
) -> Tuple[List[str], List[str]]:
    parsed = parse_kios_name(name)
    if parsed is None:
        return [], []
    if node_type != "action":
        return [parsed.signature], []
    return _grounded_keys(parsed.predicate, parsed.params, ground_action)


def structure_map_from_kios_skeleton(
    skeleton: Mapping[str, Any],
    *,
    ground_action: Optional[GroundActionFn] = None,
    include_composites: bool = True,
    exclude_node_types: Optional[Iterable[str]] = None,
) -> Dict[str, FailureNode]:
    """Build a structure map straight from a KIOS behavior-tree skeleton JSON.

    Default includes composites (Sequence/Selector/Parallel) so causality sees
    the same structural nodes as generic tests. Pass ``include_composites=False``
    for the legacy leaves-only map.

    Map keys are unique path identities (``display@child/index/path``).
    """
    if ground_action is None:
        ground_action = default_ground_action()
    excluded = set(exclude_node_types or ())

    out: Dict[str, FailureNode] = {}

    def walk(
        node: Mapping[str, Any],
        parent_identity: Optional[str],
        path: str,
        depth: int,
        child_index: int,
        sibling_count: int,
    ) -> None:
        display = canonical_kios_name(str(node.get("name", "")))
        identity = make_node_identity(display, path)
        node_type = parse_kios_node_type(display)
        children = node.get("children") or []
        parent_type = (
            btrace_node_type(parse_kios_node_type(display_kios_name(parent_identity)))
            if parent_identity
            else None
        )

        is_composite = is_composite_type(node_type)
        if node_type in excluded:
            pass
        elif (not is_composite) or include_composites:
            reads, writes = ([], [])
            if not is_composite:
                reads, writes = _leaf_access_keys(node_type or "", display, ground_action)
            out[identity] = FailureNode(
                node_name=identity,
                tick=-1,
                node_type=btrace_node_type(node_type),
                depth=depth,
                child_index=child_index,
                sibling_count=sibling_count,
                parent_name=parent_identity,
                parent_type=parent_type,
                blackboard_reads=reads,
                blackboard_writes=writes,
            )

        for index, child in enumerate(children):
            walk(
                child,
                identity,
                child_path(path, index),
                depth + 1,
                index,
                len(children),
            )

    walk(skeleton, None, "0", 0, 0, 1)
    return out


def _node_access_keys(node: Any) -> Tuple[List[str], List[str]]:
    """Reads/writes declared by a live KIOS ``ConditionNode`` / ``ActionNode``."""
    reads: List[str] = []
    writes: List[str] = []
    condition = getattr(node, "condition", None)
    if condition is not None:
        for item in getattr(condition, "conditions", None) or []:
            reads.append(object_property_key(item))
    action = getattr(node, "action", None)
    if action is not None:
        for item in getattr(action, "effects", None) or []:
            writes.append(object_property_key(item))
    return reads, writes


def structure_map_from_kios_tree(
    root: Any,
    *,
    include_composites: bool = True,
    exclude_node_types: Optional[Iterable[str]] = None,
) -> Dict[str, FailureNode]:
    """Walk a live KIOS py_trees root (duck-typed: ``.name`` and ``.children``)."""
    out: Dict[str, FailureNode] = {}
    excluded = set(exclude_node_types or ())

    def walk(
        node: Any,
        parent_identity: Optional[str],
        path: str,
        depth: int,
        child_index: int,
        sibling_count: int,
    ) -> None:
        display = canonical_kios_name(getattr(node, "name", "unknown"))
        identity = make_node_identity(display, path)
        node_type = parse_kios_node_type(display)
        children = list(getattr(node, "children", None) or [])
        is_composite = bool(children) or is_composite_type(node_type)

        if node_type in excluded:
            pass
        elif (not is_composite) or include_composites:
            reads, writes = _node_access_keys(node)
            if not reads and not writes:
                reads, writes = _leaf_access_keys(
                    node_type or "", display, default_ground_action()
                )
            parent_type = (
                btrace_node_type(parse_kios_node_type(display_kios_name(parent_identity)))
                if parent_identity
                else None
            )
            out[identity] = FailureNode(
                node_name=identity,
                tick=-1,
                node_type=btrace_node_type(node_type),
                depth=depth,
                child_index=child_index,
                sibling_count=sibling_count,
                parent_name=parent_identity,
                parent_type=parent_type,
                blackboard_reads=reads,
                blackboard_writes=writes,
            )

        for index, child in enumerate(children):
            walk(
                child,
                identity,
                child_path(path, index),
                depth + 1,
                index,
                len(children),
            )

    walk(root, None, "0", 0, 0, 1)
    return out


def writer_lookup_from_structure_map(
    structure_map: Mapping[str, FailureNode],
) -> Dict[str, str]:
    """Map ``blackboard key -> writing action`` for provenance attribution."""
    out: Dict[str, str] = {}
    for node_name, node in structure_map.items():
        if node.node_type != "Action":
            continue
        for key in node.blackboard_writes or []:
            out.setdefault(key, node_name)
    return out


def goal_predicates_from_skeleton(skeleton: Mapping[str, Any]) -> List[str]:
    """``target:`` predicates in the tree, used as mission goal keys in metadata."""
    goals: List[str] = []

    def walk(node: Mapping[str, Any]) -> None:
        name = canonical_kios_name(str(node.get("name", "")))
        parsed = parse_kios_name(name)
        if parsed is not None and parsed.node_type == "target":
            if parsed.signature not in goals:
                goals.append(parsed.signature)
        for child in node.get("children") or []:
            walk(child)

    walk(skeleton)
    return goals


def find_structure_map_entries_by_display(
    structure_map: Mapping[str, FailureNode],
    display: str,
) -> List[str]:
    """Return all path-qualified keys whose display name equals ``display``."""
    want = display_kios_name(display)
    return [
        key
        for key in structure_map
        if display_kios_name(key) == want
    ]
