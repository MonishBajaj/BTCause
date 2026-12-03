"""Framework-independent structural tree surgery for counterfactual interventions.

Operates on generic dict trees with ``name`` / ``type_name`` / ``children``.
Framework adapters supply clone + domain-specific subtree construction; this
module only relocates nodes at exact structural positions.

Does not restore reference trees or invent sibling edits.
"""
from __future__ import annotations

import copy
from typing import Any, Callable, Dict, List, Mapping, Optional, Protocol, Sequence, Tuple
import re

from btrace.shared.executable_replay import (
    INT_INSERT_BEHAVIOR,
    INT_REMOVE_NODE,
    INT_REPLACE_BEHAVIOR,
    ReplayIntervention,
)

TreeNode = Dict[str, Any]
TreePath = Tuple[int, ...]

# Path-qualified identities (display@0/1/2) must match bare skeleton names.
_PATH_IDENTITY_SUFFIX = re.compile(r"@(\d+(?:/\d+)*)$")


def _display_node_name(name: Optional[str]) -> str:
    return _PATH_IDENTITY_SUFFIX.sub("", str(name or ""))


class StructuralCounterfactualAdapter(Protocol):
    """Minimal boundary: core understands INSERT/REPLACE/REMOVE; adapters mutate clones."""

    def can_apply(self, intervention: ReplayIntervention) -> bool: ...

    def clone_and_apply(
        self, tree: Mapping[str, Any], intervention: ReplayIntervention
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]: ...


def walk(node: TreeNode, path: TreePath = ()) -> List[Tuple[TreePath, TreeNode]]:
    out: List[Tuple[TreePath, TreeNode]] = [(path, node)]
    for index, child in enumerate(node.get("children") or []):
        if isinstance(child, Mapping):
            out.extend(walk(dict(child), path + (index,)))
    return out


def get_at(root: TreeNode, path: TreePath) -> TreeNode:
    node = root
    for index in path:
        node = (node.get("children") or [])[index]
    return node


def parent_of(root: TreeNode, path: TreePath) -> Optional[TreeNode]:
    if not path:
        return None
    return get_at(root, path[:-1])


def find_exact_name(root: TreeNode, name: str) -> List[Tuple[TreePath, TreeNode]]:
    target = _display_node_name(name)
    return [
        (p, n)
        for p, n in walk(root)
        if _display_node_name(n.get("name", "")) == target
    ]


def _signature_body(name: Optional[str]) -> Optional[str]:
    text = str(name or "")
    if "(" not in text:
        return None
    body = text.split(":", 1)[-1].strip()
    return body if "(" in body else None


def resolve_behavior_unit_path(
    root: TreeNode,
    subject: str,
    *,
    parent_hint: Optional[str] = None,
    child_index_hint: Optional[int] = None,
) -> Tuple[Optional[TreePath], str]:
    """Locate the structural unit occupied by behavior A.

    Prefers exact name matches. When multiple exist, uses parent/child hints.
    Climbs to the outermost same-signature selector/sequence wrapper so REPLACE
    swaps the behavior package, not only the action leaf.
    """
    exact = find_exact_name(root, subject)
    if not exact and parent_hint is not None and child_index_hint is not None:
        # Hint-only path: locate parent then child index.
        parents = find_exact_name(root, parent_hint)
        if len(parents) == 1:
            ppath, parent = parents[0]
            kids = parent.get("children") or []
            if 0 <= int(child_index_hint) < len(kids):
                return ppath + (int(child_index_hint),), "hint_parent_child_index"
        return None, "ambiguous_or_missing_parent_hint"

    if not exact:
        return None, "target_not_found"
    if len(exact) > 1:
        if parent_hint is not None and child_index_hint is not None:
            filtered = []
            for path, node in exact:
                parent = parent_of(root, path)
                if parent is None:
                    continue
                if _display_node_name(parent.get("name", "")) != _display_node_name(
                    parent_hint
                ):
                    continue
                if path and path[-1] == int(child_index_hint):
                    filtered.append((path, node))
            if len(filtered) == 1:
                exact = filtered
            else:
                return None, "ambiguous_target_multiple_exact_names"
        else:
            return None, "ambiguous_target_multiple_exact_names"

    path, _node = exact[0]
    sig = _signature_body(subject)
    best = path
    while True:
        parent = parent_of(root, best)
        if parent is None:
            break
        pname = str(parent.get("name", ""))
        ptype = str(parent.get("type_name", "")).lower()
        if ptype in {"selector", "sequence"} and sig and sig in pname:
            best = best[:-1]
            continue
        break
    return best, "exact_name_behavior_unit"


def replace_at_path(
    root: TreeNode,
    path: TreePath,
    replacement: TreeNode,
) -> Dict[str, Any]:
    """Replace the node at ``path`` in-place; return structural provenance."""
    if not path:
        raise ValueError("cannot_replace_root")
    parent = parent_of(root, path)
    if parent is None:
        raise ValueError("missing_parent")
    index = path[-1]
    children = parent.setdefault("children", [])
    if index < 0 or index >= len(children):
        raise ValueError("child_index_out_of_range")
    old = children[index]
    children[index] = replacement
    return {
        "parent_name": parent.get("name"),
        "child_index": index,
        "old_name": None if not isinstance(old, Mapping) else old.get("name"),
        "new_name": replacement.get("name"),
        "siblings_before": [
            None if not isinstance(c, Mapping) else c.get("name") for c in children
        ],
        "operation": "REPLACE",
    }


def remove_at_path(
    root: TreeNode,
    path: TreePath,
) -> Dict[str, Any]:
    """Delete the exact child at ``path``; preserve parent and sibling order.

    Does not collapse a single-child parent to the child. Rejects root removal
    and removals that would leave the parent with zero children.
    """
    if not path:
        raise ValueError("cannot_remove_root")
    parent = parent_of(root, path)
    if parent is None:
        raise ValueError("missing_parent")
    index = path[-1]
    children = parent.setdefault("children", [])
    if index < 0 or index >= len(children):
        raise ValueError("child_index_out_of_range")
    if len(children) <= 1:
        raise ValueError("empty_parent_after_removal")
    siblings_before = [
        None if not isinstance(c, Mapping) else c.get("name") for c in children
    ]
    removed = children.pop(index)
    siblings_after = [
        None if not isinstance(c, Mapping) else c.get("name") for c in children
    ]
    return {
        "parent_name": parent.get("name"),
        "parent_type": parent.get("type_name"),
        "child_index": index,
        "removed_node": None if not isinstance(removed, Mapping) else removed.get("name"),
        "removed_node_type": None
        if not isinstance(removed, Mapping)
        else removed.get("type_name"),
        "siblings_before": siblings_before,
        "siblings_after": siblings_after,
        "structural_path": list(path),
        "operation": "REMOVE",
        "parent_collapsed": False,
        "empty_parent": False,
    }


def ensure_sequence_child_before(
    root: TreeNode,
    parent_name: str,
    child_name: str,
    before_name: str,
) -> Optional[Dict[str, Any]]:
    """Move ``child_name`` to immediately before ``before_name`` under a Sequence parent."""
    if str(child_name) == str(before_name):
        return None
    parents = find_exact_name(root, str(parent_name))
    if len(parents) != 1:
        return None
    ppath, _snapshot = parents[0]
    parent = get_at(root, ppath)
    if str(parent.get("type_name", "")).lower() != "sequence":
        return None
    children = list(parent.get("children") or [])
    child_idx = None
    before_idx = None
    for idx, child in enumerate(children):
        if not isinstance(child, Mapping):
            continue
        name = str(child.get("name", ""))
        if name == str(child_name):
            child_idx = idx
        if name == str(before_name):
            before_idx = idx
    if child_idx is None or before_idx is None:
        return None
    if child_idx < before_idx:
        return {
            "parent_name": parent_name,
            "parent_type": "Sequence",
            "move_behavior": child_name,
            "before_behavior": before_name,
            "child_index_before": child_idx,
            "child_index_after": child_idx,
            "siblings_before": [c.get("name") if isinstance(c, Mapping) else None for c in children],
            "siblings_after": [c.get("name") if isinstance(c, Mapping) else None for c in children],
            "operation": "SEQUENCE_REORDER",
            "already_before": True,
        }
    node = children.pop(child_idx)
    if child_idx < before_idx:
        before_idx -= 1
    children.insert(before_idx, node)
    parent["children"] = children
    return {
        "parent_name": parent_name,
        "parent_type": "Sequence",
        "move_behavior": child_name,
        "before_behavior": before_name,
        "child_index_before": child_idx,
        "child_index_after": before_idx,
        "siblings_before": None,
        "siblings_after": [c.get("name") if isinstance(c, Mapping) else None for c in children],
        "operation": "SEQUENCE_REORDER",
        "already_before": False,
    }


def insert_before_name(
    root: TreeNode,
    insertion_before: str,
    subtree: TreeNode,
) -> Optional[Dict[str, Any]]:
    """Insert ``subtree`` immediately before the first exact/substring match."""
    hits = find_exact_name(root, insertion_before)
    if not hits:
        # substring fallback (INSERT legacy)
        hits = [
            (p, n)
            for p, n in walk(root)
            if insertion_before in str(n.get("name", ""))
        ]
    if not hits:
        return None
    path, _node = hits[0]
    parent = parent_of(root, path)
    if parent is None:
        return None
    children = parent.setdefault("children", [])
    children.insert(path[-1], subtree)
    return {
        "parent_name": parent.get("name"),
        "index": path[-1],
        "insertion_before": insertion_before,
        "inserted_name": subtree.get("name"),
        "operation": "INSERT",
    }


def clone_tree(tree: Mapping[str, Any]) -> TreeNode:
    return copy.deepcopy(dict(tree))


def resolve_remove_target_path(
    root: TreeNode,
    subject: str,
    *,
    parent_hint: Optional[str] = None,
    child_index_hint: Optional[int] = None,
) -> Tuple[Optional[TreePath], str]:
    """Resolve exact REMOVE target by parent + child_index + name (no search)."""
    if parent_hint is None or child_index_hint is None:
        # Fall back to unique exact name only when unambiguous.
        exact = find_exact_name(root, subject)
        if len(exact) == 1:
            path, _node = exact[0]
            if not path:
                return None, "target_is_root"
            return path, "exact_unique_name"
        if not exact:
            return None, "target_not_found"
        return None, "ambiguous_target_multiple_exact_names"

    parents = find_exact_name(root, str(parent_hint))
    if not parents:
        return None, "parent_not_found"
    if len(parents) > 1:
        return None, "ambiguous_parent"
    ppath, parent = parents[0]
    kids = parent.get("children") or []
    idx = int(child_index_hint)
    if idx < 0 or idx >= len(kids):
        return None, "child_index_out_of_range"
    child = kids[idx]
    if not isinstance(child, Mapping):
        return None, "child_not_mapping"
    if _display_node_name(child.get("name", "")) != _display_node_name(subject):
        return None, "child_name_mismatch"
    return ppath + (idx,), "parent_child_index_exact_name"


class DictStructuralAdapter:
    """Generic adapter for abstract dict BTs (unit tests / external frameworks)."""

    def __init__(
        self,
        *,
        build_replacement: Optional[Callable[[ReplayIntervention], Optional[TreeNode]]] = None,
    ) -> None:
        self.build_replacement = build_replacement

    def can_apply(self, intervention: ReplayIntervention) -> bool:
        if intervention.kind == INT_REPLACE_BEHAVIOR:
            return bool(intervention.subject and intervention.replacement_behavior)
        if intervention.kind == INT_INSERT_BEHAVIOR:
            return bool(intervention.subject and intervention.insertion_before)
        if intervention.kind == INT_REMOVE_NODE:
            return bool(intervention.subject)
        return False

    def clone_and_apply(
        self, tree: Mapping[str, Any], intervention: ReplayIntervention
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        cloned = clone_tree(tree)
        if intervention.kind == INT_REPLACE_BEHAVIOR:
            if self.build_replacement is None:
                raise ValueError("build_replacement_required")
            replacement = self.build_replacement(intervention)
            if replacement is None:
                raise ValueError("could_not_build_replacement")
            meta = intervention.metadata or {}
            path, reason = resolve_behavior_unit_path(
                cloned,
                str(intervention.subject),
                parent_hint=meta.get("parent_name") or meta.get("target_parent"),
                child_index_hint=meta.get("child_index")
                if meta.get("child_index") is not None
                else meta.get("existing_child_index"),
            )
            if path is None:
                raise ValueError(reason)
            applied = replace_at_path(cloned, path, replacement)
            applied["resolve_reason"] = reason
            applied["constructed_from"] = "INFERRED_HYPOTHESIS"
            applied["not_planted_reference_restore"] = True
            return cloned, applied
        if intervention.kind == INT_INSERT_BEHAVIOR:
            if self.build_replacement is None:
                raise ValueError("build_replacement_required")
            subtree = self.build_replacement(intervention)
            if subtree is None:
                raise ValueError("could_not_build_insertion")
            applied = insert_before_name(
                cloned, str(intervention.insertion_before), subtree
            )
            if applied is None:
                raise ValueError("ambiguous_insertion_location")
            applied["constructed_from"] = "INFERRED_HYPOTHESIS"
            applied["not_planted_reference_restore"] = True
            return cloned, applied
        if intervention.kind == INT_REMOVE_NODE:
            meta = intervention.metadata or {}
            path, reason = resolve_remove_target_path(
                cloned,
                str(intervention.subject),
                parent_hint=meta.get("parent_name") or meta.get("target_parent"),
                child_index_hint=meta.get("child_index")
                if meta.get("child_index") is not None
                else meta.get("existing_child_index"),
            )
            if path is None:
                raise ValueError(reason)
            applied = remove_at_path(cloned, path)
            applied["resolve_reason"] = reason
            applied["constructed_from"] = "INFERRED_HYPOTHESIS"
            applied["not_planted_reference_restore"] = True
            applied["inferred_not_planted_restore"] = True
            applied["node_absent"] = True
            applied["not_force_success"] = True
            return cloned, applied
        raise ValueError(f"unsupported_kind:{intervention.kind}")
