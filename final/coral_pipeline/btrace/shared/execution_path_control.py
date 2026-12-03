"""Execution-path control and reachability enrichment (V2 Phase 3).

Reuses existing BTRACE evidence only — no second BT interpreter.

Existing capabilities leveraged:
- ``structural_constraint.node_reached_execution`` / ``node_failed`` — execution participation
- ``status_lookup.get_node_status`` — per-tick node status
- ``FailureNode`` (``structure_map``) — parent, child_index, parent_type, siblings
- ``TickRecord.control_flow`` / ``ControlFlowEntry`` — observed composite outcomes
- ``TickRecord.node_events`` — which children executed at each tick
- Direct tick ordering from execution maps — temporal precedence (not ``behavior_ordering``)
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from btrace.shared.data_types import ControlFlowEntry, FailureNode, TickRecord
from btrace.shared.status_lookup import get_node_status
from btrace.shared.structural_constraint import node_reached_execution

PROVENANCE_TICK_RECORD = "tick_record"
PROVENANCE_CONTROL_FLOW = "control_flow_entry"
PROVENANCE_STRUCTURE_MAP = "structure_map"
PROVENANCE_EXECUTION_MAP = "execution_map"

PARTICIPATION_EXECUTED = "EXECUTED"
PARTICIPATION_NOT_EXECUTED = "NOT_EXECUTED"
PARTICIPATION_UNKNOWN = "EXECUTION_UNKNOWN"

REACHABILITY_REACHABLE = "REACHABLE_ON_OBSERVED_PATH"
REACHABILITY_BLOCKED = "BLOCKED_ON_OBSERVED_PATH"
REACHABILITY_UNKNOWN = "REACHABILITY_UNKNOWN"

PRECEDENCE_PRODUCER_FIRST = "PRODUCER_BEFORE_CONSUMER"
PRECEDENCE_CONSUMER_FIRST = "CONSUMER_BEFORE_PRODUCER"
PRECEDENCE_UNKNOWN = "UNKNOWN"

_SEQUENCE_TYPES = frozenset({"Sequence", "sequence"})
_SELECTOR_TYPES = frozenset({"Selector", "selector"})


def _children_of(
    structure_map: Mapping[str, FailureNode], parent_name: str
) -> List[FailureNode]:
    kids = [n for n in structure_map.values() if n.parent_name == parent_name]
    kids.sort(key=lambda n: (n.child_index if n.child_index is not None else 0, n.node_name))
    return kids


def _branch_under_composite(
    structure_map: Mapping[str, FailureNode],
    behavior_id: str,
    composite_name: str,
) -> Optional[Tuple[int, str]]:
    cur: Optional[str] = behavior_id
    seen: Set[str] = set()
    while cur and cur not in seen:
        seen.add(cur)
        node = structure_map.get(cur)
        if node is None:
            return None
        if node.parent_name == composite_name:
            return (int(node.child_index or 0), cur)
        cur = node.parent_name
    return None


def _branch_index_for(
    structure_map: Mapping[str, FailureNode],
    composite_name: str,
    node_name: str,
) -> Optional[int]:
    branch = _branch_under_composite(structure_map, node_name, composite_name)
    return branch[0] if branch else None


def _participation_state(
    behavior_id: str,
    *,
    tick_records: Sequence[TickRecord],
    exec_map: Mapping[str, Sequence[Tuple[int, str]]],
    structure_map: Mapping[str, FailureNode],
) -> Tuple[str, Dict[str, Any]]:
    if node_reached_execution(tick_records, behavior_id):
        events = list(exec_map.get(behavior_id) or [])
        tick = events[0][0] if events else None
        status = events[-1][1] if events else None
        return PARTICIPATION_EXECUTED, {
            "execution_tick": tick,
            "last_status": status,
            "provenance": {"source": PROVENANCE_TICK_RECORD, "behavior_id": behavior_id},
        }
    if behavior_id in structure_map or behavior_id in exec_map:
        return PARTICIPATION_NOT_EXECUTED, {
            "provenance": {"source": PROVENANCE_TICK_RECORD, "behavior_id": behavior_id},
        }
    return PARTICIPATION_UNKNOWN, {
        "provenance": {"source": PROVENANCE_TICK_RECORD, "note": "no_execution_evidence"},
    }


def _control_flow_at_tick(
    tick_records: Sequence[TickRecord], tick: int
) -> List[ControlFlowEntry]:
    for rec in tick_records:
        if int(rec.tick) == int(tick):
            return list(rec.control_flow or [])
    return []


def _ticks_to_scan(
    tick_records: Sequence[TickRecord], reference_tick: Optional[int]
) -> List[int]:
    ticks = sorted({int(rec.tick) for rec in tick_records})
    if reference_tick is not None and int(reference_tick) not in ticks:
        ticks.append(int(reference_tick))
        ticks.sort()
    elif reference_tick is not None:
        ref = int(reference_tick)
        ticks = [ref] + [t for t in ticks if t != ref]
    return ticks


def _child_status_at_tick(
    tick_records: Sequence[TickRecord], tick: int, child_name: str
) -> Optional[str]:
    for rec in tick_records:
        if int(rec.tick) != int(tick):
            continue
        status = get_node_status(rec, child_name)
        if status is not None:
            return status
    return None


def _sequence_blocking_evidence(
    behavior_id: str,
    *,
    structure_map: Mapping[str, FailureNode],
    tick_records: Sequence[TickRecord],
    reference_tick: Optional[int],
) -> Optional[Dict[str, Any]]:
    node = structure_map.get(behavior_id)
    if node is None or not node.parent_name:
        return None
    parent_name = node.parent_name
    parent = structure_map.get(parent_name)
    parent_type = str(node.parent_type or (parent.node_type if parent else "") or "")
    if parent_type not in _SEQUENCE_TYPES:
        return None
    composite_name = parent_name
    target_idx = _branch_index_for(structure_map, composite_name, behavior_id)
    if target_idx is None:
        return None

    for tick in _ticks_to_scan(tick_records, reference_tick):
        for entry in _control_flow_at_tick(tick_records, int(tick)):
            if entry.composite_name != composite_name:
                continue
            if str(entry.composite_type or "") not in _SEQUENCE_TYPES:
                continue
            failed_child = entry.failed_child
            if not failed_child:
                continue
            failed_idx = _branch_index_for(structure_map, composite_name, failed_child)
            if failed_idx is None:
                continue
            if target_idx <= failed_idx:
                continue
            failed_status = _child_status_at_tick(tick_records, int(tick), failed_child)
            if failed_status != "FAILURE":
                continue
            return {
                "controlling_node": composite_name,
                "controlling_type": "Sequence",
                "blocking_child": failed_child,
                "blocking_child_index": failed_idx,
                "target_child_index": target_idx,
                "evidence_tick": int(tick),
                "provenance": {
                    "source": PROVENANCE_CONTROL_FLOW,
                    "composite_name": composite_name,
                    "tick": int(tick),
                    "failed_child": failed_child,
                },
            }
    return None


def _selector_blocking_evidence(
    behavior_id: str,
    *,
    structure_map: Mapping[str, FailureNode],
    tick_records: Sequence[TickRecord],
    reference_tick: Optional[int],
) -> Optional[Dict[str, Any]]:
    node = structure_map.get(behavior_id)
    if node is None or not node.parent_name:
        return None
    parent_name = node.parent_name
    parent = structure_map.get(parent_name)
    parent_type = str(node.parent_type or (parent.node_type if parent else "") or "")
    if parent_type not in _SELECTOR_TYPES:
        return None
    composite_name = parent_name
    target_idx = _branch_index_for(structure_map, composite_name, behavior_id)
    if target_idx is None:
        return None

    for tick in _ticks_to_scan(tick_records, reference_tick):
        for entry in _control_flow_at_tick(tick_records, int(tick)):
            if entry.composite_name != composite_name:
                continue
            if str(entry.composite_type or "") not in _SELECTOR_TYPES:
                continue
            if entry.final_status != "SUCCESS":
                continue
            satisfying_child: Optional[str] = None
            satisfying_idx: Optional[int] = None
            for child_name in entry.children or []:
                status = _child_status_at_tick(tick_records, int(tick), child_name)
                if status == "SUCCESS":
                    idx = _branch_index_for(structure_map, composite_name, child_name)
                    if idx is None and child_name in structure_map:
                        idx = int(structure_map[child_name].child_index or 0)
                    if idx is not None and (satisfying_idx is None or idx < satisfying_idx):
                        satisfying_idx = idx
                        satisfying_child = child_name
            if satisfying_child is None or satisfying_idx is None:
                continue
            if target_idx <= satisfying_idx:
                continue
            if node_reached_execution(tick_records, behavior_id):
                continue
            return {
                "controlling_node": composite_name,
                "controlling_type": "Selector",
                "blocking_child": satisfying_child,
                "blocking_child_index": satisfying_idx,
                "target_child_index": target_idx,
                "evidence_tick": int(tick),
                "provenance": {
                    "source": PROVENANCE_CONTROL_FLOW,
                    "composite_name": composite_name,
                    "tick": int(tick),
                    "satisfying_child": satisfying_child,
                },
            }
    return None


def _reachability_state(
    behavior_id: str,
    participation: str,
    *,
    structure_map: Mapping[str, FailureNode],
    tick_records: Sequence[TickRecord],
    reference_tick: Optional[int],
) -> Tuple[str, Dict[str, Any]]:
    if participation == PARTICIPATION_EXECUTED:
        return REACHABILITY_REACHABLE, {
            "provenance": {"source": PROVENANCE_TICK_RECORD, "reason": "behavior_executed"},
        }
    if participation != PARTICIPATION_NOT_EXECUTED:
        return REACHABILITY_UNKNOWN, {
            "provenance": {"source": PROVENANCE_TICK_RECORD, "reason": "execution_unknown"},
        }

    seq = _sequence_blocking_evidence(
        behavior_id,
        structure_map=structure_map,
        tick_records=tick_records,
        reference_tick=reference_tick,
    )
    if seq is not None:
        return REACHABILITY_BLOCKED, seq

    sel = _selector_blocking_evidence(
        behavior_id,
        structure_map=structure_map,
        tick_records=tick_records,
        reference_tick=reference_tick,
    )
    if sel is not None:
        return REACHABILITY_BLOCKED, sel

    return REACHABILITY_UNKNOWN, {
        "provenance": {
            "source": PROVENANCE_STRUCTURE_MAP,
            "reason": "not_executed_without_control_flow_evidence",
        },
    }


def _first_exec_tick(exec_map: Mapping[str, Sequence[Tuple[int, str]]], behavior_id: str) -> Optional[int]:
    events = list(exec_map.get(behavior_id) or [])
    if not events:
        return None
    return int(events[0][0])


def _temporal_precedence(
    producer_id: Optional[str],
    consumer_id: Optional[str],
    *,
    exec_map: Mapping[str, Sequence[Tuple[int, str]]],
) -> Dict[str, Any]:
    if not producer_id or not consumer_id:
        return {
            "observed_precedence": PRECEDENCE_UNKNOWN,
            "provenance": {"source": PROVENANCE_EXECUTION_MAP, "reason": "missing_behavior"},
        }
    pt = _first_exec_tick(exec_map, producer_id)
    ct = _first_exec_tick(exec_map, consumer_id)
    if pt is None or ct is None:
        return {
            "producer_tick": pt,
            "consumer_tick": ct,
            "observed_precedence": PRECEDENCE_UNKNOWN,
            "provenance": {"source": PROVENANCE_EXECUTION_MAP},
        }
    if pt < ct:
        prec = PRECEDENCE_PRODUCER_FIRST
    elif ct < pt:
        prec = PRECEDENCE_CONSUMER_FIRST
    else:
        prec = PRECEDENCE_UNKNOWN
    return {
        "producer_tick": pt,
        "consumer_tick": ct,
        "observed_precedence": prec,
        "provenance": {"source": PROVENANCE_EXECUTION_MAP},
    }


def enrich_step_control_context(
    step: Any,
    *,
    tick_records: Sequence[TickRecord],
    structure_map: Mapping[str, FailureNode],
    exec_map: Mapping[str, Sequence[Tuple[int, str]]],
    reference_tick: Optional[int],
    paired_producer_id: Optional[str] = None,
    paired_consumer_id: Optional[str] = None,
) -> None:
    """Mutate ``step`` with observational participation/reachability fields."""
    behavior_id = step.behavior_id
    if not behavior_id or step.step_kind not in {"CONSUMER", "PRODUCER"}:
        return

    participation, part_ctx = _participation_state(
        behavior_id,
        tick_records=tick_records,
        exec_map=exec_map,
        structure_map=structure_map,
    )
    reachability, reach_ctx = _reachability_state(
        behavior_id,
        participation,
        structure_map=structure_map,
        tick_records=tick_records,
        reference_tick=reference_tick or step.tick,
    )

    node = structure_map.get(behavior_id)
    control_context: Dict[str, Any] = dict(reach_ctx)
    if node is not None:
        control_context.setdefault(
            "structure",
            {
                "parent_name": node.parent_name,
                "parent_type": node.parent_type,
                "child_index": node.child_index,
                "provenance": {"source": PROVENANCE_STRUCTURE_MAP, "node_name": behavior_id},
            },
        )

    step.participation = participation
    step.reachability = reachability
    step.control_context = control_context
    step.execution = {**dict(step.execution or {}), **part_ctx}

    if step.step_kind == "PRODUCER" and paired_consumer_id:
        step.temporal_context = _temporal_precedence(
            behavior_id,
            paired_consumer_id,
            exec_map=exec_map,
        )
    elif step.step_kind == "CONSUMER" and paired_producer_id:
        step.temporal_context = _temporal_precedence(
            paired_producer_id,
            behavior_id,
            exec_map=exec_map,
        )
    else:
        step.temporal_context = {}


def enrich_paths_with_control_context(
    paths: Sequence[Any],
    *,
    tick_records: Sequence[TickRecord],
    structure_map: Mapping[str, FailureNode],
    exec_map: Mapping[str, Sequence[Tuple[int, str]]],
    failure_tick: Optional[int],
) -> int:
    """Enrich behavior steps on existing dependency paths. Returns enriched step count."""
    enriched = 0
    for path in paths:
        current_consumer: Optional[str] = None
        current_producer: Optional[str] = None
        for step in path.steps:
            if step.step_kind == "CONSUMER":
                current_consumer = step.behavior_id
                current_producer = None
            elif step.step_kind == "PRODUCER":
                current_producer = step.behavior_id
            if step.step_kind in {"CONSUMER", "PRODUCER"} and step.behavior_id:
                enrich_step_control_context(
                    step,
                    tick_records=tick_records,
                    structure_map=structure_map,
                    exec_map=exec_map,
                    reference_tick=failure_tick or step.tick,
                    paired_producer_id=current_producer,
                    paired_consumer_id=current_consumer,
                )
                enriched += 1
    return enriched
