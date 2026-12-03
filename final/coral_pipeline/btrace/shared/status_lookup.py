"""Generic tick status lookup and structural root identity.

Framework-agnostic: reads ``TickRecord.node_events`` and ``TickRecord.control_flow``.
Does not import any domain runtime.
"""

from __future__ import annotations

from typing import Dict, Optional

from btrace.shared.data_types import FailureNode, TickRecord

COMPOSITE_NODE_TYPES = frozenset({"Sequence", "Selector", "Parallel", "Decorator"})
ROOT_SOURCE_EXPLICIT = "EXPLICIT_ROOT"
ROOT_SOURCE_INFERRED = "INFERRED_ROOT"


def get_node_status(
    tick_record: TickRecord,
    node_name: str,
    *,
    node_type: Optional[str] = None,
) -> Optional[str]:
    """Return the status of ``node_name`` on one tick, or ``None`` if unseen.

    Precedence (least disruptive, production-shaped traces in mind):

    1. An explicit ``NodeEvent`` for ``node_name`` wins when present.
    2. Otherwise a ``control_flow`` entry whose ``composite_name`` matches
       (typical for Sequence/Selector/Parallel/Decorator that are not
       duplicated into ``node_events``).
    """
    for event in tick_record.node_events or []:
        if event.node_name == node_name:
            return event.status
    for entry in tick_record.control_flow or []:
        if entry.composite_name == node_name:
            return entry.final_status
    _ = node_type  # reserved for future type-gated lookup; unused by design
    return None


def structural_root_name(structure_map: Dict[str, FailureNode]) -> Optional[str]:
    """Unique structure-map node with no parent, if the tree provides one."""
    roots = [name for name, node in structure_map.items() if node.parent_name is None]
    if len(roots) == 1:
        return roots[0]
    return None
