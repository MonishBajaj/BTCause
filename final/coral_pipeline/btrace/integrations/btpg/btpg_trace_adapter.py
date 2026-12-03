"""
BTPG symbolic execute_bt() → BTrace TickRecord stream (Phase 3 instrumentation).

Uses optional hooks on ``BTPlannerInterface.execute_bt``; does not change planner
semantics. ``structure_map`` is built from the BTML-loaded py_trees root via
``build_structure_map`` (leaf Action/Condition entries; see BTrace docs/tests for
optional composite keys if you need full sequence-injection parity).

Phase 3.5: optional ``structure_map`` / alias map for :func:`canonical_node_name`
alignment and soft validation (see ``btrace.integrations.symbol_table``).

Phase 3.6: ``blackboard_reads``, ``BlackboardDelta.writer_node``, and
``blackboard_state["__decision_signature__"]`` when ``control_flow`` is empty
(for :func:`btrace.step1_tick_capture.structure_extractor.build_provenance_edges`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from btrace.integrations.symbol_table import (
    build_structure_map_aliases,
    canonical_node_name,
    is_synthetic_planner_node_name,
    raw_planner_node_label,
    validate_tick_records_against_structure_map,
)
from btrace.shared.data_types import (
    BlackboardDelta,
    BlackboardReadRef,
    FailureNode,
    NodeEvent,
    TickRecord,
)
from btrace.step1_tick_capture.structure_extractor import build_structure_map


def _val_to_btrace_status(val: object) -> Optional[str]:
    if val is None:
        return None
    s = str(val).upper() if not hasattr(val, "name") else str(val.name).upper()
    if s == "INVALID":
        return None
    if s in ("SUCCESS", "FAILURE", "RUNNING"):
        return s
    return None


def _is_planning_action(obj: object) -> bool:
    return (
        hasattr(obj, "name")
        and hasattr(obj, "pre")
        and hasattr(obj, "add")
        and hasattr(obj, "del_set")
        and not isinstance(obj, (frozenset, set))
    )


def _btrace_node_type(obj: object) -> str:
    if isinstance(obj, (frozenset, set)):
        return "Condition"
    if _is_planning_action(obj):
        return "Action"
    return "Condition"


def _state_to_blackboard(state: frozenset) -> Dict[str, Any]:
    return {str(p): True for p in state}


def _predicate_diff(
    tick: int,
    before: frozenset,
    after: frozenset,
    writer_node: Optional[str] = None,
) -> List[BlackboardDelta]:
    b, a = set(before), set(after)
    out: List[BlackboardDelta] = []
    for k in sorted(a - b):
        out.append(
            BlackboardDelta(
                tick=tick,
                key=str(k),
                old_value=None,
                new_value=True,
                writer_node=writer_node,
            )
        )
    for k in sorted(b - a):
        out.append(
            BlackboardDelta(
                tick=tick,
                key=str(k),
                old_value=True,
                new_value=None,
                writer_node=writer_node,
            )
        )
    return out


@dataclass
class _TransitionLog:
    after_tick_index: int
    obj_repr: str
    added: Tuple[str, ...]
    removed: Tuple[str, ...]


@dataclass
class BTPGSymbolicTickAdapter:
    """
    Collects ``TickRecord`` rows from ``execute_bt`` hook callbacks.

    ``on_after_cost_tick``: one BTrace tick per planner ``cost_tick``.
    ``on_after_state_transition``: diagnostic only (optional); does not append
    extra ``TickRecord`` rows (state deltas appear on the next tick via
    ``blackboard_updates``).

    Call :meth:`configure_structure_map` **before** ``execute_bt`` when BTML is
    available so ``NodeEvent.node_name`` matches ``structure_map`` keys.
    """

    tick_records: List[TickRecord] = field(default_factory=list)
    transitions: List[_TransitionLog] = field(default_factory=list)
    _prev_state: Optional[frozenset] = field(default=None, repr=False)
    _structure_map: Optional[Dict[str, FailureNode]] = field(default=None, repr=False)
    _alias_map: Optional[Dict[str, str]] = field(default=None, repr=False)
    _warned_unmatched: set[str] = field(default_factory=set, repr=False)
    # Writer for state deltas caused by the last state_transition (Phase 3.6).
    _last_delta_writer: Optional[str] = field(default=None, repr=False)

    def reset(self) -> None:
        self.tick_records.clear()
        self.transitions.clear()
        self._prev_state = None
        self._warned_unmatched.clear()
        self._last_delta_writer = None

    def configure_structure_map(self, structure_map: Dict[str, FailureNode]) -> None:
        """Build alias table for :func:`canonical_node_name`; call before symbolic run."""
        self._structure_map = dict(structure_map)
        self._alias_map = build_structure_map_aliases(structure_map)

    def print_structure_alignment_report(self) -> None:
        """Soft validation: coverage of node names vs ``structure_map`` (prints only)."""
        if not self.tick_records:
            print("[BTPGSymbolicTickAdapter] alignment: no tick records")
            return
        if not self._structure_map:
            print("[BTPGSymbolicTickAdapter] alignment: no structure_map configured")
            return
        validate_tick_records_against_structure_map(
            self.tick_records, self._structure_map, print_report=True
        )

    def on_after_cost_tick(
        self,
        *,
        tick_index: int,
        val: object,
        obj: object,
        state: frozenset,
    ) -> None:
        status = _val_to_btrace_status(val)
        if status is None:
            return
        raw = raw_planner_node_label(obj)
        name, matched = canonical_node_name(obj, self._alias_map)
        if self._alias_map is not None and not matched and raw not in self._warned_unmatched:
            if not is_synthetic_planner_node_name(raw):
                print(
                    f"[BTPGSymbolicTickAdapter] name alignment: tick={tick_index} "
                    f"raw={raw!r} → canonical={name!r} (not in structure_map keys)"
                )
            self._warned_unmatched.add(raw)

        ntype = _btrace_node_type(obj)
        bb = _state_to_blackboard(state)
        # Phase 3.6: approximate decision signature when no py_trees control_flow.
        bb_sig: Dict[str, Any] = {
            **bb,
            "__decision_signature__": (name, status),
        }
        updates: List[BlackboardDelta] = []
        if self._prev_state is not None:
            updates = _predicate_diff(
                tick_index,
                self._prev_state,
                state,
                writer_node=self._last_delta_writer,
            )

        reads: List[BlackboardReadRef] = []
        seen: set[tuple[str, str]] = set()
        if _is_planning_action(obj):
            for p in getattr(obj, "pre", set()) or set():
                t = (name, str(p))
                if t not in seen:
                    seen.add(t)
                    reads.append(BlackboardReadRef(node_name=name, key=str(p)))
        elif isinstance(obj, (frozenset, set)):
            for lit in obj:
                t = (name, str(lit))
                if t not in seen:
                    seen.add(t)
                    reads.append(BlackboardReadRef(node_name=name, key=str(lit)))
        if self._structure_map is not None and name in self._structure_map:
            for rk in self._structure_map[name].blackboard_reads:
                sk = str(rk)
                if sk in bb_sig and sk != "__decision_signature__":
                    t = (name, sk)
                    if t not in seen:
                        seen.add(t)
                        reads.append(BlackboardReadRef(node_name=name, key=sk))

        self.tick_records.append(
            TickRecord(
                tick=tick_index,
                node_events=[NodeEvent(node_name=name, node_type=ntype, status=status)],
                control_flow=[],
                blackboard_state=bb_sig,
                blackboard_updates=updates,
                blackboard_reads=reads,
            )
        )
        self._prev_state = state

    def on_after_state_transition(
        self,
        *,
        after_tick_index: int,
        obj: object,
        state_before: frozenset,
        state_after: frozenset,
    ) -> None:
        b, a = set(state_before), set(state_after)
        label, _ = canonical_node_name(obj, self._alias_map)
        self._last_delta_writer = label
        self.transitions.append(
            _TransitionLog(
                after_tick_index=after_tick_index,
                obj_repr=label,
                added=tuple(sorted(str(x) for x in (a - b))),
                removed=tuple(sorted(str(x) for x in (b - a))),
            )
        )

    def on_abort_failure(self, *, transition_index: int, obj: object) -> None:
        """Inject a synthetic FAILURE tick when execute_bt aborts via abort_failure.

        Called by the ``on_abort_failure`` hook in ``execute_bt`` immediately before
        the loop breaks.  Gives btrace a FAILURE event it can reason about causally,
        without disclosing *why* the action failed (no fault-config data passed here).
        """
        name, _ = canonical_node_name(obj, self._alias_map)
        ntype = _btrace_node_type(obj)
        abort_tick_idx = transition_index + 1
        bb = _state_to_blackboard(self._prev_state) if self._prev_state else {}
        self.tick_records.append(
            TickRecord(
                tick=abort_tick_idx,
                node_events=[NodeEvent(node_name=name, node_type=ntype, status="FAILURE")],
                control_flow=[],
                blackboard_state={**bb, "__decision_signature__": (name, "FAILURE")},
                blackboard_updates=[],
                blackboard_reads=[],
            )
        )

    def print_debug_summary(self, sample_ticks: int = 1) -> None:
        n = len(self.tick_records)
        print(f"[BTPGSymbolicTickAdapter] ticks={n} transitions={len(self.transitions)}")
        if n == 0:
            return
        for i in range(min(sample_ticks, n)):
            rec = self.tick_records[i]
            print(f"  sample TickRecord tick={rec.tick} events={rec.node_events}")
            print(
                f"    blackboard_reads={len(rec.blackboard_reads)} "
                f"blackboard_updates={len(rec.blackboard_updates)}"
            )
        if self.transitions:
            t0 = self.transitions[0]
            print(
                f"  sample transition after_tick={t0.after_tick_index} "
                f"obj={t0.obj_repr!r} +{len(t0.added)} -{len(t0.removed)}"
            )
        self.print_structure_alignment_report()


def structure_map_from_btml(btml_path: str, behavior_lib: Any) -> Dict[str, FailureNode]:
    """
    Build BTrace ``structure_map`` from a BTML file + RobotHow behavior library.

    Requires ``btpg`` on ``PYTHONPATH``. Uses ``build_structure_map`` (leaf
    Action/Condition nodes only).
    """
    from btpg.behavior_tree.behavior_trees import BehaviorTree

    bt = BehaviorTree(btml_path, behavior_lib)
    return build_structure_map(bt.root)
