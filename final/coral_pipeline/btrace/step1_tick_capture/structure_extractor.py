from __future__ import annotations

import bisect
from typing import Any, Dict, List, Optional, Tuple

from btrace.shared.data_types import FailureNode, ProvenanceEdge, TickRecord


def classify_node(node: Any) -> str:
    """Classify a behavior node; must stay in sync with `EnhancedExecutionLogger.classify_node`."""
    cls_name = node.__class__.__name__.lower()
    if "sequence" in cls_name:
        return "Sequence"
    if "selector" in cls_name:
        return "Selector"
    if "parallel" in cls_name:
        return "Parallel"
    if "inverter" in cls_name:
        return "Decorator"
    if "repeater" in cls_name:
        return "Decorator"
    if "decorator" in cls_name:
        return "Decorator"
    if "condition" in cls_name:
        return "Condition"
    return "Action"


def build_structure_map(
    root_node: Any,
    *,
    include_composites: bool = True,
) -> Dict[str, FailureNode]:
    """
    Recursively walk the behavior tree from ``root_node`` and build a map of
    structural nodes to ``FailureNode`` metadata.

    Default includes Action, Condition, Sequence, Selector, Parallel, and
    Decorator. Pass ``include_composites=False`` for the legacy leaves-only map.
    """
    out: Dict[str, FailureNode] = {}
    structural_types = ("Action", "Condition", "Sequence", "Selector", "Parallel", "Decorator")

    def _reads_writes(n: Any) -> tuple[List[str], List[str]]:
        reads = getattr(n, "blackboard_keys_read", None)
        if reads is None:
            reads = getattr(n, "blackboard_reads", None)
        if reads is None:
            reads = []
        writes = getattr(n, "blackboard_keys_write", None)
        if writes is None:
            writes = getattr(n, "blackboard_writes", None)
        if writes is None:
            writes = []
        return list(reads), list(writes)

    def _walk(
        node: Any,
        parent: Optional[Any],
        depth: int,
        child_index: int,
        sibling_count: int,
    ) -> None:
        children = getattr(node, "children", None) or []
        nt = classify_node(node)
        is_leaf = len(children) == 0 and nt in ("Action", "Condition")
        is_structural = nt in structural_types
        if is_leaf or (include_composites and is_structural):
            name = getattr(node, "name", "unknown")
            br, bw = _reads_writes(node)
            pn = getattr(parent, "name", None) if parent is not None else None
            pt = parent.__class__.__name__ if parent is not None else None
            out[name] = FailureNode(
                node_name=name,
                tick=-1,
                node_type=nt,
                depth=depth,
                child_index=child_index,
                sibling_count=sibling_count,
                parent_name=pn,
                parent_type=pt,
                blackboard_reads=br,
                blackboard_writes=bw,
            )
        for i, child in enumerate(children):
            _walk(child, node, depth + 1, i, len(children))

    _walk(root_node, None, 0, 0, 1)
    return out


def enrich_structure_map_from_runtime(
    structure_map: Dict[str, FailureNode],
    tick_records: List[TickRecord],
) -> Dict[str, FailureNode]:
    """
    Merge blackboard read/write keys observed at runtime into ``structure_map``.

    Ensures key-overlap analysis works when the BT does not declare access statically.
    """
    for rec in tick_records:

        def _first_action_name() -> Optional[str]:
            for ev in rec.node_events:
                if ev.node_type == "Action":
                    return ev.node_name
            return None

        for delta in rec.blackboard_updates:
            writer = delta.writer_node
            if not writer:
                writer = _first_action_name()
            if writer and writer in structure_map:
                fn = structure_map[writer]
                if delta.key not in fn.blackboard_writes:
                    fn.blackboard_writes.append(delta.key)

        for ref in rec.blackboard_reads:
            if ref.node_name in structure_map:
                fn = structure_map[ref.node_name]
                if ref.key not in fn.blackboard_reads:
                    fn.blackboard_reads.append(ref.key)

    return structure_map


def build_provenance_edges(tick_records: List[TickRecord]) -> List[ProvenanceEdge]:
    """Build tick-precise write→read provenance edges using last-write-wins.

    For each blackboard read of key K at tick T by node B, emits a
    ``ProvenanceEdge`` whose writer is the node that most recently wrote K
    strictly before tick T.  Uses ``bisect`` for O(log n) write lookup per
    read event.

    The existing aggregated key lists on ``FailureNode`` are left untouched;
    this output is additive and intended for use by ``CausalGraphBuilder``
    when a more precise edge criterion is desired.

    Algorithm
    ---------
    a. Build ``write_history``: key → list of ``(tick, node_name, value)``
       sorted ascending by tick.  When ``BlackboardDelta.writer_node`` is
       absent, falls back to the first Action node seen in that tick's events.
    b. Build read events implicitly while iterating over tick records.
    c. For each read ``(read_tick, reader_node)`` of key K, binary-search
       ``write_history[K]`` for the rightmost entry with ``write_tick <
       read_tick``; if found, emit a ``ProvenanceEdge``.
    """
    # Step a: write_history[key] = sorted (tick, node_name, value) tuples.
    write_history: Dict[str, List[Tuple[int, str, Any]]] = {}

    for rec in sorted(tick_records, key=lambda r: r.tick):
        # Resolve missing writer_node: use first Action seen in this tick.
        first_action: Optional[str] = None
        for ev in rec.node_events:
            if ev.node_type == "Action":
                first_action = ev.node_name
                break

        for delta in rec.blackboard_updates:
            writer = delta.writer_node or first_action
            if not writer:
                continue
            write_history.setdefault(delta.key, []).append(
                (rec.tick, writer, delta.new_value)
            )

    # Steps b+c: for each read event, find the causal writer.
    edges: List[ProvenanceEdge] = []

    for rec in tick_records:
        for ref in rec.blackboard_reads:
            history = write_history.get(ref.key)
            if not history:
                continue

            # Binary search: find the rightmost write with write_tick < read_tick.
            # bisect_left(ticks, read_tick) gives the first position where an
            # entry >= read_tick would be inserted; everything to its left is
            # strictly less than read_tick.
            ticks = [w[0] for w in history]
            idx = bisect.bisect_left(ticks, rec.tick) - 1
            if idx < 0:
                continue  # no write preceded this read

            write_tick, writer_node, _ = history[idx]
            edges.append(
                ProvenanceEdge(
                    writer_node=writer_node,
                    reader_node=ref.node_name,
                    key=ref.key,
                    write_tick=write_tick,
                    read_tick=rec.tick,
                )
            )

    return edges
