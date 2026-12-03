from __future__ import annotations

from dataclasses import asdict
from typing import Any, Dict, List, Optional

from btrace.shared.data_types import BlackboardDelta, ControlFlowEntry, NodeEvent, TickRecord
from btrace.step1_tick_capture.structure_extractor import classify_node


class EnhancedExecutionLogger:
    """
    Single-agent behavior tree execution logger: node events, control flow, and blackboard deltas per tick.
    """

    def __init__(self, shared_blackboard: Optional[Dict[str, Any]] = None) -> None:
        self._shared_blackboard = shared_blackboard
        self._records: Dict[int, TickRecord] = {}
        self._current_tick: Optional[int] = None
        self._last_snapshot: Dict[str, Any] = {}

    def start_tick(self, tick_number: int) -> None:
        self._current_tick = tick_number
        if tick_number not in self._records:
            self._records[tick_number] = TickRecord(
                tick=tick_number,
                node_events=[],
                control_flow=[],
            )

    def visit_node(self, node: Any) -> None:
        if self._current_tick is None:
            return
        status_str = self._status_as_str(getattr(node, "status", "RUNNING"))
        if status_str == "INVALID":
            return
        record = self._records[self._current_tick]
        record.node_events.append(
            NodeEvent(
                node_name=getattr(node, "name", "unknown"),
                node_type=self.classify_node(node),
                status=status_str,
            )
        )
        if self._is_composite(node):
            record.control_flow.append(
                ControlFlowEntry(
                    composite_name=getattr(node, "name", "unknown_composite"),
                    composite_type=node.__class__.__name__,
                    children=[getattr(child, "name", "unknown_child") for child in getattr(node, "children", [])],
                    final_status=status_str,
                    failed_child=getattr(node, "failed_child_name", None),
                )
            )

    def end_tick(self) -> None:
        if self._current_tick is None:
            return
        tick = self._current_tick
        record = self._records.get(tick)
        if record is None:
            self._current_tick = None
            return

        current: Dict[str, Any] = dict(self._shared_blackboard) if self._shared_blackboard is not None else {}
        deltas = self._diff_snapshots(self._last_snapshot, current, tick)
        record.blackboard_state = dict(current)
        record.blackboard_updates = deltas
        self._last_snapshot = dict(current)
        self._current_tick = None

    def get_tick_records(self) -> List[TickRecord]:
        return [self._records[t] for t in sorted(self._records) if self._records[t].node_events]

    def classify_node(self, node: Any) -> str:
        return classify_node(node)

    @staticmethod
    def _status_as_str(status: Any) -> str:
        if hasattr(status, "name"):
            return str(status.name)
        return str(status)

    @staticmethod
    def _diff_snapshots(
        previous: Dict[str, Any],
        current: Dict[str, Any],
        tick: int,
    ) -> List[BlackboardDelta]:
        deltas: List[BlackboardDelta] = []
        for key, new_value in current.items():
            old_value = previous.get(key)
            if key not in previous or old_value != new_value:
                deltas.append(
                    BlackboardDelta(
                        tick=tick,
                        key=key,
                        old_value=old_value,
                        new_value=new_value,
                    )
                )
        return deltas

    @staticmethod
    def _is_composite(node: Any) -> bool:
        cls_name = node.__class__.__name__.lower()
        return any(token in cls_name for token in ("sequence", "selector", "parallel"))


def tick_records_to_dict(records: List[TickRecord]) -> List[Dict[str, Any]]:
    return [asdict(record) for record in records]
