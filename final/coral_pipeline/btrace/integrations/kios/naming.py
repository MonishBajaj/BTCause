"""
Canonical KIOS node names for BTrace ``structure_map`` alignment.

KIOS wraps every py_trees node name with ``kios_utils.pybt_test.fix_node_name``,
which quotes the name and inserts a newline after the colon so graphviz can render
it (``action: pick_up(a, b)`` becomes ``'"action:\\n pick_up(a, b)"'``).  BTrace
matches ``NodeEvent.node_name`` against ``structure_map`` keys by exact string, so
both sides must agree on one spelling: the skeleton spelling.

Nodes that share a display name across branches (e.g. three
``precondition: hold(left_hand, peggripper)`` leaves) are disambiguated with a
path suffix ``@0/1/2`` (child-index path from the root).  The suffix is part of
the structure_map / tick identity but is stripped before KIOS name parsing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

KIOS_NODE_TYPES = (
    "selector",
    "sequence",
    "parallel",
    "target",
    "precondition",
    "condition",
    "action",
)

_TYPE_PATTERN = re.compile("|".join(KIOS_NODE_TYPES))
_NAME_PATTERN = re.compile(r"(\w+):\s*(\w+)\((.*?)\)")
# Path identity: display@0/1/2 (child indices from root).
_IDENTITY_SEP = "@"
_PATH_SUFFIX_PATTERN = re.compile(r"@(\d+(?:/\d+)*)$")

_COMPOSITE_TYPES = frozenset({"selector", "sequence", "parallel"})
_CONDITION_TYPES = frozenset({"target", "precondition", "condition"})

_BTRACE_TYPE_BY_KIOS_TYPE = {
    "selector": "Selector",
    "sequence": "Sequence",
    "parallel": "Parallel",
    "target": "Condition",
    "precondition": "Condition",
    "condition": "Condition",
    "action": "Action",
}


@dataclass(frozen=True)
class ParsedKiosName:
    """``action: pick_up(left_hand, clampgripper, gear1)`` decomposed."""

    node_type: str
    predicate: str
    params: List[str]

    @property
    def signature(self) -> str:
        """Blackboard key form, e.g. ``hold(left_hand, clampgripper)``."""
        return f"{self.predicate}({', '.join(self.params)})"


def canonical_kios_name(raw: str) -> str:
    """Undo ``fix_node_name`` so tree names match skeleton JSON names.

    Preserves a trailing ``@path`` identity suffix when present.
    """
    name = str(raw).strip()
    if len(name) >= 2 and name.startswith('"') and name.endswith('"'):
        name = name[1:-1]
    name = name.replace("\n", "")
    return re.sub(r"\s+", " ", name).strip()


def split_node_identity(raw: str) -> Tuple[str, Optional[str]]:
    """Split ``display@0/1/2`` → ``(display, "0/1/2")``; bare names → ``(name, None)``."""
    name = canonical_kios_name(raw)
    match = _PATH_SUFFIX_PATTERN.search(name)
    if not match:
        return name, None
    path = match.group(1)
    display = name[: match.start()].rstrip()
    return display, path


def display_kios_name(raw: str) -> str:
    """Skeleton / py_trees display name without path identity suffix."""
    display, _path = split_node_identity(raw)
    return display


def make_node_identity(display: str, path: str) -> str:
    """Build a unique structure_map / tick identity from display name + path."""
    base = canonical_kios_name(display)
    # Avoid double-suffix if callers already passed an identity.
    base = display_kios_name(base)
    return f"{base}{_IDENTITY_SEP}{path}"


def child_path(parent_path: Optional[str], child_index: int) -> str:
    """Extend a root-relative child-index path."""
    if parent_path is None or parent_path == "":
        return str(int(child_index))
    return f"{parent_path}/{int(child_index)}"


def parse_kios_node_type(name: str) -> Optional[str]:
    match = _TYPE_PATTERN.search(display_kios_name(name))
    return match.group(0) if match else None


def parse_kios_name(name: str) -> Optional[ParsedKiosName]:
    """Parse a leaf node name; returns ``None`` for composites or free-form names."""
    match = _NAME_PATTERN.match(display_kios_name(name))
    if not match:
        return None
    raw_params = match.group(3)
    params = [p.strip() for p in raw_params.split(",") if p.strip()] if raw_params else []
    return ParsedKiosName(node_type=match.group(1), predicate=match.group(2), params=params)


def is_composite_type(node_type: Optional[str]) -> bool:
    return node_type in _COMPOSITE_TYPES


def is_leaf_type(node_type: Optional[str]) -> bool:
    return node_type == "action" or node_type in _CONDITION_TYPES


def btrace_node_type(node_type: Optional[str]) -> str:
    """Map a KIOS node type onto the BTrace ``NodeEvent.node_type`` vocabulary."""
    return _BTRACE_TYPE_BY_KIOS_TYPE.get(node_type or "", "Condition")
