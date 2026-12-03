from __future__ import annotations

from typing import Dict, List

from btrace.shared.data_types import FailureNode, TickRecord

ANONYMOUS_NODE_SENTINEL_DEPTH = 999


def _is_sequence_parent_type(parent_type: str | None) -> bool:
    if not parent_type:
        return False
    return parent_type.lower().startswith("sequence")


def collect_failure_events(
    tick_records: List[TickRecord],
    structure_map: Dict[str, FailureNode],
) -> Dict[str, int]:
    """Collect first FAILURE tick for Action/Condition nodes in the structure map."""
    failure_ticks: Dict[str, int] = {}
    for rec in tick_records:
        for ev in rec.node_events:
            if ev.status != "FAILURE":
                continue
            if ev.node_type not in ("Action", "Condition"):
                continue
            if ev.node_name not in structure_map:
                continue
            if ev.node_name not in failure_ticks or rec.tick < failure_ticks[ev.node_name]:
                failure_ticks[ev.node_name] = rec.tick
    return failure_ticks


def collect_anonymous_failure_events(
    tick_records: List[TickRecord],
    structure_map: Dict[str, FailureNode],
) -> Dict[str, int]:
    """Collect first FAILURE tick for Action/Condition nodes NOT in structure_map.

    These are runtime-generated anonymous nodes (e.g. '?fails') emitted by the
    planner when a precondition fails. They are invisible to collect_failure_events
    but must still be captured as HP candidates.
    """
    failure_ticks: Dict[str, int] = {}
    for rec in tick_records:
        for ev in rec.node_events:
            if ev.status != "FAILURE":
                continue
            if ev.node_type not in ("Action", "Condition"):
                continue
            if ev.node_name in structure_map:
                continue  # known node — handled by collect_failure_events
            if ev.node_name not in failure_ticks or rec.tick < failure_ticks[ev.node_name]:
                failure_ticks[ev.node_name] = rec.tick
    return failure_ticks


def inject_blocked_siblings(
    failure_ticks: Dict[str, int],
    structure_map: Dict[str, FailureNode],
    max_tick: int,
) -> Dict[str, int]:
    """
    Iteratively add blocked siblings and inferred failed composite sequence nodes.
    """
    out = dict(failure_ticks)

    while True:
        changed = False

        # 1) Inject blocked siblings for every known failed node.
        for node_name, _ in list(out.items()):
            fn = structure_map.get(node_name)
            if fn is None or not _is_sequence_parent_type(fn.parent_type) or fn.parent_name is None:
                continue
            for sib_name, sib_fn in structure_map.items():
                if sib_fn.parent_name != fn.parent_name:
                    continue
                if sib_fn.child_index <= fn.child_index:
                    continue
                if sib_name not in out:
                    out[sib_name] = max_tick + 1
                    changed = True

        # 2) Infer composite sequence parent failure when any child has failed/blocked.
        sequence_parents = {
            fn.parent_name
            for fn in structure_map.values()
            if _is_sequence_parent_type(fn.parent_type) and fn.parent_name is not None
        }
        for parent_name in sequence_parents:
            children = [
                n for n, fn in structure_map.items() if fn.parent_name == parent_name
            ]
            if not children:
                continue
            failed_children = [child for child in children if child in out]
            if not failed_children:
                continue
            if parent_name not in structure_map:
                continue
            if parent_name not in out:
                # Sequence semantics: fail on first failed child.
                out[parent_name] = min(out[child] for child in failed_children)
                changed = True

        if not changed:
            break

    return out


def build_failure_nodes(
    failure_ticks: Dict[str, int],
    structure_map: Dict[str, FailureNode],
    anonymous_failures: Dict[str, int] | None = None,
) -> List[FailureNode]:
    """Build enriched FailureNode list from failure ticks and structural templates."""
    nodes: List[FailureNode] = []
    for node_name, tick in failure_ticks.items():
        template = structure_map.get(node_name)
        if template is None:
            continue
        nodes.append(
            FailureNode(
                node_name=node_name,
                tick=tick,
                node_type=template.node_type,
                depth=template.depth,
                child_index=template.child_index,
                sibling_count=template.sibling_count,
                parent_name=template.parent_name,
                parent_type=template.parent_type,
                blackboard_reads=list(template.blackboard_reads),
                blackboard_writes=list(template.blackboard_writes),
            )
        )

    # Append synthetic FailureNodes for anonymous runtime failures
    if anonymous_failures:
        for node_name, tick in anonymous_failures.items():
            nodes.append(
                FailureNode(
                    node_name=node_name,
                    tick=tick,
                    node_type="Condition",
                    depth=ANONYMOUS_NODE_SENTINEL_DEPTH,
                    child_index=0,
                    sibling_count=1,
                    parent_name=None,
                    parent_type=None,
                    blackboard_reads=[],
                    blackboard_writes=[],
                )
            )

    return sorted(nodes, key=lambda n: (n.tick, n.node_name))
