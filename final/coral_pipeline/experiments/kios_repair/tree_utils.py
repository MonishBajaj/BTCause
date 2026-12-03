"""Tree walk / rebuild helpers for KIOS skeleton JSON (deep-copy only)."""

from __future__ import annotations

import copy
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

from btrace.integrations.kios.naming import parse_kios_name, parse_kios_node_type


Node = Dict[str, Any]
Path = Tuple[int, ...]  # child indices from the root


def deep_copy_tree(skeleton: Node) -> Node:
    return copy.deepcopy(skeleton)


def deep_copy_world(world: Dict[str, Any]) -> Dict[str, Any]:
    return copy.deepcopy(world)


def walk(node: Node, path: Path = ()) -> Iterator[Tuple[Path, Node]]:
    yield path, node
    for index, child in enumerate(node.get("children") or []):
        yield from walk(child, path + (index,))


def get_at(root: Node, path: Path) -> Node:
    node = root
    for index in path:
        children = node.get("children") or []
        node = children[index]
    return node


def parent_of(root: Node, path: Path) -> Optional[Node]:
    if not path:
        return None
    return get_at(root, path[:-1])


def find_first(
    root: Node,
    predicate: Callable[[Node], bool],
) -> Optional[Tuple[Path, Node]]:
    for path, node in walk(root):
        if predicate(node):
            return path, node
    return None


def find_all(
    root: Node,
    predicate: Callable[[Node], bool],
) -> List[Tuple[Path, Node]]:
    return [(path, node) for path, node in walk(root) if predicate(node)]


def is_action_named(node: Node, predicate: str) -> bool:
    parsed = parse_kios_name(str(node.get("name", "")))
    return parsed is not None and parsed.node_type == "action" and parsed.predicate == predicate


def is_node_type(node: Node, node_type: str) -> bool:
    return parse_kios_node_type(str(node.get("name", ""))) == node_type


def rebuild_leaf_name(node_type: str, predicate: str, params: List[str]) -> str:
    return f"{node_type}: {predicate}({', '.join(params)})"


def set_leaf_name(node: Node, node_type: str, predicate: str, params: List[str]) -> None:
    node["name"] = rebuild_leaf_name(node_type, predicate, params)
    if "type_name" in node:
        node["type_name"] = node_type


def list_action_predicates(root: Node) -> List[str]:
    out: List[str] = []
    for _, node in walk(root):
        parsed = parse_kios_name(str(node.get("name", "")))
        if parsed is not None and parsed.node_type == "action":
            out.append(parsed.predicate)
    return out
