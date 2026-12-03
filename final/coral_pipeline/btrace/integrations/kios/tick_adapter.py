"""
KIOS py_trees execution → BTrace ``TickRecord`` stream.

This is the KIOS counterpart of ``BTPGSymbolicTickAdapter``.  It is duck-typed on
the tree (``.name``, ``.children``, ``.status``) so it works for any KIOS tree:
the real ``BehaviorTreeStewardship`` tree, the MIOS-free symbolic tree, or a test
double.  Unlike the BTPG symbolic path it can also populate ``control_flow``,
because a py_trees tree exposes composites and their children.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence

from btrace.integrations.kios.naming import (
    btrace_node_type,
    canonical_kios_name,
    child_path,
    display_kios_name,
    make_node_identity,
    parse_kios_node_type,
)
from btrace.integrations.kios.structure_map import (
    find_structure_map_entries_by_display,
    writer_lookup_from_structure_map,
)
from btrace.integrations.kios.world_blackboard import blackboard_deltas, world_to_blackboard
from btrace.integrations.symbol_table import (
    build_structure_map_aliases,
    validate_tick_records_against_structure_map,
)
from btrace.shared.data_types import (
    BlackboardReadRef,
    ControlFlowEntry,
    FailureNode,
    NodeEvent,
    TickRecord,
)
from btrace.shared.effect_commit import COMMIT_DURING_EXECUTION, BehaviorEffectCommit

_TERMINAL_STATUSES = ("SUCCESS", "FAILURE", "RUNNING")


def status_name(status: Any) -> Optional[str]:
    """Normalize a py_trees ``Status`` (or string) to BTrace status text."""
    if status is None:
        return None
    text = str(getattr(status, "name", status)).upper()
    if text.startswith("STATUS."):
        text = text.split(".", 1)[1]
    return text if text in _TERMINAL_STATUSES else None


def _children(node: Any) -> List[Any]:
    return list(getattr(node, "children", None) or [])


def _composite_type(name: str, node: Any) -> str:
    kios_type = parse_kios_node_type(name)
    if kios_type in ("selector", "sequence", "parallel"):
        return btrace_node_type(kios_type)
    class_name = type(node).__name__.lower()
    for candidate in ("selector", "sequence", "parallel"):
        if candidate in class_name:
            return candidate.capitalize()
    return "Sequence"


@dataclass
class KiosTickAdapter:
    """Collects ``TickRecord`` rows from KIOS py_trees ticks.

    Call :meth:`configure_structure_map` before the run so ``NodeEvent.node_name``
    and ``structure_map`` keys agree, then call :meth:`record_tick` after every
    ``behaviour_tree.tick()``.
    """

    include_composite_events: bool = False
    exclude_node_types: frozenset = frozenset()
    tick_records: List[TickRecord] = field(default_factory=list)
    _structure_map: Optional[Dict[str, FailureNode]] = field(default=None, repr=False)
    _alias_map: Optional[Dict[str, str]] = field(default=None, repr=False)
    _writer_lookup: Dict[str, str] = field(default_factory=dict, repr=False)
    _prev_blackboard: Optional[Dict[str, Any]] = field(default=None, repr=False)
    _next_tick: int = field(default=0, repr=False)
    _prev_taken_effect: Dict[str, bool] = field(default_factory=dict, repr=False)

    def reset(self) -> None:
        self.tick_records.clear()
        self._prev_blackboard = None
        self._next_tick = 0
        self._prev_taken_effect.clear()

    def configure_structure_map(self, structure_map: Mapping[str, FailureNode]) -> None:
        self._structure_map = dict(structure_map)
        self._alias_map = build_structure_map_aliases(self._structure_map)
        self._writer_lookup = writer_lookup_from_structure_map(self._structure_map)

    @property
    def structure_map(self) -> Dict[str, FailureNode]:
        return dict(self._structure_map or {})

    def _leaf_node_type(self, name: str) -> str:
        known = (self._structure_map or {}).get(name)
        if known is not None:
            return known.node_type
        return btrace_node_type(parse_kios_node_type(name))

    def _resolve_identity(self, display: str, path: str) -> str:
        """Prefer the structure_map key for this path; fall back to minted identity."""
        identity = make_node_identity(display, path)
        if self._structure_map and identity in self._structure_map:
            return identity
        if self._alias_map and identity in self._alias_map:
            return self._alias_map[identity]
        return identity

    def _reads_for(self, node_names: Sequence[str]) -> List[BlackboardReadRef]:
        reads: List[BlackboardReadRef] = []
        seen = set()
        for node_name in node_names:
            known = (self._structure_map or {}).get(node_name)
            if known is None:
                continue
            for key in known.blackboard_reads or []:
                pair = (node_name, key)
                if pair in seen:
                    continue
                seen.add(pair)
                reads.append(BlackboardReadRef(node_name=node_name, key=key))
        return reads

    def record_tick(
        self,
        root: Any,
        world_state: Mapping[str, Any],
        *,
        tick: Optional[int] = None,
    ) -> TickRecord:
        """Append one ``TickRecord`` for the state of ``root`` after a tick."""
        tick_index = self._next_tick if tick is None else tick
        self._next_tick = tick_index + 1

        node_events: List[NodeEvent] = []
        control_flow: List[ControlFlowEntry] = []
        event_names: List[str] = []
        effect_commits: List[BehaviorEffectCommit] = []

        def walk(node: Any, path: str) -> None:
            display = canonical_kios_name(getattr(node, "name", "unknown"))
            name = self._resolve_identity(display, path)
            status = status_name(getattr(node, "status", None))
            children = _children(node)
            if children:
                if status is not None:
                    child_names = [
                        self._resolve_identity(
                            canonical_kios_name(getattr(c, "name", "unknown")),
                            child_path(path, index),
                        )
                        for index, c in enumerate(children)
                    ]
                    failed_child = next(
                        (
                            self._resolve_identity(
                                canonical_kios_name(getattr(c, "name", "unknown")),
                                child_path(path, index),
                            )
                            for index, c in enumerate(children)
                            if status_name(getattr(c, "status", None)) == "FAILURE"
                        ),
                        None,
                    )
                    control_flow.append(
                        ControlFlowEntry(
                            composite_name=name,
                            composite_type=_composite_type(display, node),
                            children=child_names,
                            final_status=status,
                            failed_child=failed_child,
                        )
                    )
                    if self.include_composite_events:
                        node_events.append(
                            NodeEvent(
                                node_name=name,
                                node_type=_composite_type(display, node),
                                status=status,
                            )
                        )
                for index, child in enumerate(children):
                    walk(child, child_path(path, index))
                return
            if status is None:
                return
            # Excluded types are dropped here as well as from the structure map;
            # otherwise they would reappear downstream as anonymous failures.
            if parse_kios_node_type(display) in self.exclude_node_types:
                return
            node_events.append(
                NodeEvent(
                    node_name=name,
                    node_type=self._leaf_node_type(name),
                    status=status,
                )
            )
            event_names.append(name)
            taken = bool(getattr(node, "hasTakenEffect", False))
            prev = self._prev_taken_effect.get(name, False)
            if taken and not prev:
                effect_commits.append(
                    BehaviorEffectCommit(
                        behavior_id=name,
                        tick=tick_index,
                        policy=COMMIT_DURING_EXECUTION,
                        source="observed_runtime_commit_flag",
                        commit_observed=True,
                        metadata={"one_shot": True},
                    )
                )
            self._prev_taken_effect[name] = taken

        walk(root, "0")

        blackboard = world_to_blackboard(world_state)
        updates = blackboard_deltas(
            tick_index,
            self._prev_blackboard,
            blackboard,
            writer_lookup=self._writer_lookup,
        )
        self._prev_blackboard = blackboard

        record = TickRecord(
            tick=tick_index,
            node_events=node_events,
            control_flow=control_flow,
            blackboard_state=dict(blackboard),
            blackboard_updates=updates,
            blackboard_reads=self._reads_for(event_names),
            effect_commits=effect_commits,
        )
        self.tick_records.append(record)
        return record

    def record_terminal_failure(
        self,
        node_name: str,
        *,
        world_state: Optional[Mapping[str, Any]] = None,
        node_type: Optional[str] = None,
        tick: Optional[int] = None,
    ) -> TickRecord:
        """Append a synthetic FAILURE tick for a timeout / aborted run.

        KIOS reports ``timeout`` when a tree keeps ticking without reaching its
        target.  Without this the trace would end on RUNNING and BTrace would have
        no failure event to reason about, so the run would look successful.
        ``exclude_node_types`` is deliberately not applied here: a correct mission
        outcome matters more than keeping the candidate set tidy.
        """
        tick_index = self._next_tick if tick is None else tick
        self._next_tick = tick_index + 1
        raw = canonical_kios_name(node_name)
        # Tip metadata is display-only; bind to a structure_map identity when possible.
        if self._structure_map and raw not in self._structure_map:
            matches = find_structure_map_entries_by_display(self._structure_map, raw)
            name = matches[0] if matches else raw
        else:
            name = raw
        blackboard = (
            world_to_blackboard(world_state)
            if world_state is not None
            else dict(self._prev_blackboard or {})
        )
        record = TickRecord(
            tick=tick_index,
            node_events=[
                NodeEvent(
                    node_name=name,
                    node_type=node_type or self._leaf_node_type(name),
                    status="FAILURE",
                )
            ],
            control_flow=[],
            blackboard_state={**blackboard, "__decision_signature__": (name, "FAILURE")},
            blackboard_updates=[],
            blackboard_reads=self._reads_for([name]),
        )
        self.tick_records.append(record)
        return record

    def alignment_report(self, *, print_report: bool = True):
        if self._structure_map is None:
            return 0, 0, []
        return validate_tick_records_against_structure_map(
            self.tick_records, self._structure_map, print_report=print_report
        )

    def print_debug_summary(self, sample_ticks: int = 1) -> None:
        count = len(self.tick_records)
        print(f"[KiosTickAdapter] ticks={count}")
        for record in self.tick_records[: max(0, sample_ticks)]:
            print(f"  tick={record.tick} events={len(record.node_events)} ", end="")
            print(
                f"control_flow={len(record.control_flow)} "
                f"updates={len(record.blackboard_updates)} "
                f"reads={len(record.blackboard_reads)}"
            )
        self.alignment_report(print_report=True)
