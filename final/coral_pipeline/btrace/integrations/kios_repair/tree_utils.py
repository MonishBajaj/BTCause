"""Evaluation-only tree fingerprint / structural diff. Not causal inference."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List, Optional, Set, Tuple


def _canonicalize(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _canonicalize(value[k]) for k in sorted(value)}
    if isinstance(value, list):
        return [_canonicalize(v) for v in value]
    return value


def fingerprint_tree(tree: Optional[Dict[str, Any]]) -> str:
    blob = json.dumps(_canonicalize(tree or {}), sort_keys=True, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def fingerprint_world(world: Optional[Dict[str, Any]]) -> str:
    return fingerprint_tree(world)  # same canonical JSON hash


def _walk_actions(node: Any, out: List[str]) -> None:
    if not isinstance(node, dict):
        return
    name = node.get("name")
    if isinstance(name, str) and name.startswith("action:"):
        out.append(name)
    for child in node.get("children") or []:
        _walk_actions(child, out)


def _walk_names(node: Any, out: Set[str]) -> None:
    if not isinstance(node, dict):
        return
    name = node.get("name")
    if isinstance(name, str):
        out.add(name)
    for child in node.get("children") or []:
        _walk_names(child, out)


def structural_diff(
    original: Dict[str, Any], repaired: Dict[str, Any]
) -> Dict[str, Any]:
    """Coarse structural edit metrics for evaluation only."""
    orig_names: Set[str] = set()
    new_names: Set[str] = set()
    _walk_names(original, orig_names)
    _walk_names(repaired, new_names)
    orig_actions: List[str] = []
    new_actions: List[str] = []
    _walk_actions(original, orig_actions)
    _walk_actions(repaired, new_actions)

    added = sorted(new_names - orig_names)
    removed = sorted(orig_names - new_names)
    return {
        "nodes_added": added,
        "nodes_removed": removed,
        "n_added": len(added),
        "n_removed": len(removed),
        "actions_original": orig_actions,
        "actions_repaired": new_actions,
        "actions_changed": orig_actions != new_actions,
        "total_structural_edit_count": len(added) + len(removed),
        "original_fingerprint": fingerprint_tree(original),
        "repaired_fingerprint": fingerprint_tree(repaired),
    }
