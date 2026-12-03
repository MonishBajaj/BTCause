"""Immutable execution-state view over observed tick blackboard snapshots."""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Mapping, Optional, Sequence

from btrace.shared.data_types import TickRecord
from btrace.shared.state_model import StateVariable, VARIABLE_UNKNOWN


class ExecutionStateView:
    """Query ``value`` / ``exists`` / ``changed`` without mutating the trace."""

    def __init__(self, snapshots: Mapping[int, Mapping[str, Any]]) -> None:
        self._snapshots: Dict[int, Dict[str, Any]] = {
            int(tick): copy.deepcopy(dict(state)) for tick, state in snapshots.items()
        }

    @classmethod
    def from_tick_records(cls, tick_records: Sequence[TickRecord]) -> "ExecutionStateView":
        snaps: Dict[int, Dict[str, Any]] = {}
        for rec in tick_records:
            snaps[int(rec.tick)] = copy.deepcopy(dict(rec.blackboard_state or {}))
        return cls(snaps)

    def ticks(self) -> List[int]:
        return sorted(self._snapshots)

    def snapshot(self, tick: int) -> Dict[str, Any]:
        return copy.deepcopy(self._snapshots.get(int(tick), {}))

    def value(self, key: str, tick: int) -> Any:
        return self._snapshots.get(int(tick), {}).get(key)

    def exists(self, key: str, tick: int) -> bool:
        return key in self._snapshots.get(int(tick), {})

    def changed(self, key: str, tick1: int, tick2: int) -> bool:
        a = self._snapshots.get(int(tick1), {})
        b = self._snapshots.get(int(tick2), {})
        in_a = key in a
        in_b = key in b
        if in_a != in_b:
            return True
        if not in_a:
            return False
        return a[key] != b[key]

    def variable(self, key: str, tick: int) -> Optional[StateVariable]:
        if not self.exists(key, tick):
            return None
        return StateVariable(
            key=key,
            value=self.value(key, tick),
            variable_type=VARIABLE_UNKNOWN,
        )

    def writers_at(self, tick_records: Sequence[TickRecord], key: str, tick: int) -> List[str]:
        """Provenance already on the trace: delta ``writer_node`` for ``key`` at ``tick``."""
        names: List[str] = []
        for rec in tick_records:
            if int(rec.tick) != int(tick):
                continue
            for delta in rec.blackboard_updates or []:
                if delta.key == key and delta.writer_node:
                    names.append(delta.writer_node)
        return names

    def readers_at(self, tick_records: Sequence[TickRecord], key: str, tick: int) -> List[str]:
        names: List[str] = []
        for rec in tick_records:
            if int(rec.tick) != int(tick):
                continue
            for ref in rec.blackboard_reads or []:
                if ref.key == key:
                    names.append(ref.node_name)
        return names
