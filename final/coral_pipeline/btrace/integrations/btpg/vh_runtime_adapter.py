"""
VirtualHome Unity ``env.step()`` → BTrace ``TickRecord`` stream (Phase 5 runtime).

One BTRACE runtime tick per ``env.step()`` boundary.
Phase 5C: trace cleaning — active-node capture, condition_set refresh, action completion.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from btrace.integrations.symbol_table import (
    build_structure_map_aliases,
    validate_tick_records_against_structure_map,
)
from btrace.shared.data_types import (
    BlackboardDelta,
    BlackboardReadRef,
    FailureNode,
    NodeEvent,
    TickRecord,
)

_ALLOWED_STATUS = frozenset({"SUCCESS", "FAILURE", "RUNNING"})
_STATUS_PRIORITY = {"SUCCESS": 3, "FAILURE": 2, "RUNNING": 1}
_VH_GOAL_MARKER = "__VirtualHomeGoalSatisfied__"
_VISITOR_LINE_RE = re.compile(
    r"^(?:Action|Condition)?\s*(.+?):\s*(\w+)\s*$", re.IGNORECASE
)
_SCRIPT_ACTION_RE = re.compile(r"\[([^\]]+)\]", re.IGNORECASE)


def _status_to_btrace(status: Any) -> Optional[str]:
    if status is None:
        return None
    if hasattr(status, "name"):
        s = str(status.name).upper()
    else:
        s = str(status).upper()
    if s == "INVALID":
        return None
    if s in _ALLOWED_STATUS:
        return s
    return None


def classify_vh_runtime_node_type(node: Any) -> str:
    """``Is*`` predicate leaves are Conditions, not Actions."""
    cls_name = node.__class__.__name__
    if cls_name.startswith("Is"):
        return "Condition"
    module = getattr(node.__class__, "__module__", "") or ""
    if "virtualhome" in module and "condition" in module.lower():
        return "Condition"
    if "virtualhome" in module and "action" in module.lower():
        return "Action"
    name = getattr(node, "name", "") or ""
    if name.startswith("Is") and "(" in name:
        return "Condition"
    return "Action"


def is_vh_condition_name(node_name: str) -> bool:
    return node_name.startswith("Is") and "(" in node_name


def _condition_set_to_blackboard(condition_set: Set[str]) -> Dict[str, Any]:
    return {str(p): True for p in sorted(condition_set)}


def _predicate_diff(
    tick: int,
    before: Set[str],
    after: Set[str],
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


def _resolve_runtime_node_name(raw_name: str, alias_map: Optional[Dict[str, str]]) -> str:
    if alias_map is None:
        return raw_name
    return alias_map.get(raw_name, raw_name)


def _iter_py_trees_nodes(root: Any) -> List[Any]:
    if root is None:
        return []
    out: List[Any] = []
    stack = [root]
    while stack:
        node = stack.pop()
        out.append(node)
        children = list(getattr(node, "children", None) or [])
        stack.extend(reversed(children))
    return out


def _normalize_visitor_label(label: str) -> str:
    s = label.strip()
    for prefix in ("Action ", "Condition "):
        if s.startswith(prefix):
            return s[len(prefix) :].strip()
    return s


def _parse_visitor_output(output_str: str) -> Dict[str, str]:
    active: Dict[str, str] = {}
    if not output_str:
        return active
    for line in output_str.strip().splitlines():
        m = _VISITOR_LINE_RE.match(line.strip())
        if not m:
            continue
        raw_name = _normalize_visitor_label(m.group(1))
        status_raw = m.group(2).upper()
        if status_raw == "INVALID":
            continue
        if status_raw in _ALLOWED_STATUS:
            active[raw_name] = status_raw
    return active


def _match_visitor_name_to_node(
    visitor_name: str, node: Any, alias_map: Optional[Dict[str, str]]
) -> bool:
    raw = getattr(node, "name", None) or ""
    resolved = _resolve_runtime_node_name(str(raw), alias_map)
    if visitor_name == resolved or visitor_name == raw:
        return True
    print_name = getattr(node, "print_name", None)
    return bool(print_name and visitor_name == print_name)


def _dedupe_node_events_prefer_better(events: List[NodeEvent]) -> List[NodeEvent]:
    """One event per node_name; prefer SUCCESS > FAILURE > RUNNING."""
    order: List[str] = []
    by_name: Dict[str, NodeEvent] = {}
    for ev in events:
        if ev.node_name not in by_name:
            order.append(ev.node_name)
            by_name[ev.node_name] = ev
            continue
        old = by_name[ev.node_name]
        if _STATUS_PRIORITY.get(ev.status, 0) >= _STATUS_PRIORITY.get(old.status, 0):
            by_name[ev.node_name] = ev
    return [by_name[n] for n in order]


def _structure_action_names(structure_map: Optional[Dict[str, FailureNode]]) -> Set[str]:
    if not structure_map:
        return set()
    return {
        k
        for k, fn in structure_map.items()
        if getattr(fn, "node_type", None) == "Action"
    }


def _structure_condition_names(structure_map: Optional[Dict[str, FailureNode]]) -> Set[str]:
    if not structure_map:
        return set()
    return {
        k
        for k, fn in structure_map.items()
        if getattr(fn, "node_type", None) == "Condition" or is_vh_condition_name(k)
    }


def _match_action_from_script(
    script: Optional[str], action_names: Set[str]
) -> Optional[str]:
    if not script or not action_names:
        return None
    sl = script.lower()
    verb_m = _SCRIPT_ACTION_RE.search(script)
    if not verb_m:
        return None
    verb = verb_m.group(1).lower().replace(" ", "")
    script_args = [a.strip().lower() for a in re.findall(r"<([^>]+)>", script)]

    for name in action_names:
        if "(" not in name:
            continue
        cls = name.split("(", 1)[0].lower()
        inner = name[name.find("(") + 1 : name.rfind(")")]
        args = [a.strip().lower() for a in inner.split(",") if a.strip()]
        cls_compact = cls.replace("_", "")
        verb_compact = verb.replace("_", "")
        if cls_compact != verb_compact and cls != verb:
            continue
        if script_args and args:
            if not all(a in script_args or a in sl for a in args):
                continue
        elif args and not all(a in sl for a in args):
            continue
        return name
    return None


def _running_leaf_names(root: Any, alias_map: Optional[Dict[str, str]]) -> Set[str]:
    names: Set[str] = set()
    for node in _iter_py_trees_nodes(root):
        if getattr(node, "children", None):
            continue
        if _status_to_btrace(getattr(node, "status", None)) == "RUNNING":
            raw = getattr(node, "name", None) or "unknown"
            names.add(_resolve_runtime_node_name(str(raw), alias_map))
    return names


def _leaf_events_from_tree(
    root: Any,
    alias_map: Optional[Dict[str, str]],
    *,
    active_names: Optional[Set[str]] = None,
) -> List[NodeEvent]:
    events: List[NodeEvent] = []
    for node in _iter_py_trees_nodes(root):
        if getattr(node, "children", None):
            continue
        ntype = classify_vh_runtime_node_type(node)
        if ntype not in ("Action", "Condition"):
            continue
        raw = getattr(node, "name", None) or "unknown"
        name = _resolve_runtime_node_name(str(raw), alias_map)
        if active_names is not None:
            if not any(
                _match_visitor_name_to_node(an, node, alias_map) for an in active_names
            ) and name not in active_names:
                continue
        status = _status_to_btrace(getattr(node, "status", None))
        if status is None:
            continue
        events.append(NodeEvent(node_name=name, node_type=ntype, status=status))
    return events


def _leaf_events_from_visitor(
    visitor_statuses: Dict[str, str],
    root: Any,
    alias_map: Optional[Dict[str, str]],
) -> List[NodeEvent]:
    name_to_node: Dict[str, Any] = {}
    for node in _iter_py_trees_nodes(root):
        if getattr(node, "children", None):
            continue
        raw = getattr(node, "name", None) or "unknown"
        resolved = _resolve_runtime_node_name(str(raw), alias_map)
        name_to_node[resolved] = node
        pn = getattr(node, "print_name", None)
        if pn:
            name_to_node[str(pn)] = node

    events: List[NodeEvent] = []
    for vname, status in visitor_statuses.items():
        if status not in _ALLOWED_STATUS:
            continue
        node = name_to_node.get(vname)
        ntype = (
            classify_vh_runtime_node_type(node)
            if node is not None
            else ("Condition" if is_vh_condition_name(vname) else "Action")
        )
        resolved = (
            _resolve_runtime_node_name(getattr(node, "name", vname), alias_map)
            if node is not None
            else vname
        )
        events.append(NodeEvent(node_name=resolved, node_type=ntype, status=status))
    return events


@dataclass
class _TickCleaningStats:
    stale_failure_corrected: int = 0
    stale_running_replaced: int = 0
    refreshed_condition_count: int = 0
    action_completion_applied: int = 0
    action_failure_marked: int = 0
    active_nodes_count: int = 0


def _refresh_condition_events(
    events: List[NodeEvent],
    condition_set: Set[str],
    stats: _TickCleaningStats,
) -> List[NodeEvent]:
    out: List[NodeEvent] = []
    for ev in events:
        if ev.node_type != "Condition" and not is_vh_condition_name(ev.node_name):
            out.append(ev)
            continue
        new_status = "SUCCESS" if ev.node_name in condition_set else "FAILURE"
        if ev.status == "FAILURE" and new_status == "SUCCESS":
            stats.stale_failure_corrected += 1
        if ev.status == "RUNNING" and new_status in ("SUCCESS", "FAILURE"):
            stats.stale_running_replaced += 1
        if ev.status != new_status:
            stats.refreshed_condition_count += 1
        out.append(
            NodeEvent(
                node_name=ev.node_name,
                node_type="Condition",
                status=new_status,
            )
        )
    return out


def _enrich_action_completion(
    events: List[NodeEvent],
    *,
    script_action: Optional[str],
    script_ok: Optional[bool],
    structure_map: Optional[Dict[str, FailureNode]],
    stats: _TickCleaningStats,
) -> List[NodeEvent]:
    if script_ok is None or not script_action:
        return events
    action_names = _structure_action_names(structure_map)
    matched = _match_action_from_script(script_action, action_names)
    if not matched:
        return events

    new_status: Optional[str]
    if script_ok is True:
        new_status = "SUCCESS"
    elif script_ok is False:
        new_status = "FAILURE"
    else:
        return events

    out: List[NodeEvent] = []
    replaced = False
    for ev in events:
        if ev.node_name == matched and ev.node_type == "Action":
            if ev.status == "FAILURE" and new_status == "SUCCESS":
                stats.stale_failure_corrected += 1
            if ev.status == "RUNNING" and new_status == "SUCCESS":
                stats.stale_running_replaced += 1
            if new_status == "SUCCESS":
                stats.action_completion_applied += 1
            else:
                stats.action_failure_marked += 1
            out.append(
                NodeEvent(node_name=matched, node_type="Action", status=new_status)
            )
            replaced = True
        else:
            out.append(ev)
    if not replaced and new_status:
        if new_status == "SUCCESS":
            stats.action_completion_applied += 1
        else:
            stats.action_failure_marked += 1
        out.append(NodeEvent(node_name=matched, node_type="Action", status=new_status))
    return out


def _capture_raw_events(
    root: Any,
    alias_map: Optional[Dict[str, str]],
    structure_map: Optional[Dict[str, FailureNode]],
    visitor_active: Dict[str, str],
    visitor_changed: bool,
    agent_step_result: Optional[bool],
) -> Tuple[List[NodeEvent], str, bool, bool]:
    """
    Returns (events, capture_mode, active_node_capture_success, stale_status_risk).
    """
    if visitor_active and visitor_changed:
        return (
            _leaf_events_from_visitor(visitor_active, root, alias_map),
            "visitor_active_subset",
            True,
            False,
        )

    if visitor_changed or agent_step_result:
        running = _running_leaf_names(root, alias_map)
        if running:
            return (
                _leaf_events_from_tree(root, alias_map, active_names=running),
                "py_trees_running_subset",
                True,
                False,
            )
        if visitor_active:
            return (
                _leaf_events_from_visitor(visitor_active, root, alias_map),
                "visitor_active_subset",
                True,
                False,
            )

    return (
        _leaf_events_from_tree(root, alias_map),
        "full_tree_snapshot",
        False,
        True,
    )


@dataclass
class VirtualHomeRuntimeBTraceAdapter:
    """Collect runtime ``TickRecord`` rows with Phase 5C trace cleaning."""

    tick_records: List[TickRecord] = field(default_factory=list)
    step_metadata: List[Dict[str, Any]] = field(default_factory=list)
    runtime_capture_mode: str = "full_tree_snapshot"
    stale_status_risk: bool = True
    runtime_trace_cleaning_applied: bool = True
    _structure_map: Optional[Dict[str, FailureNode]] = field(default=None, repr=False)
    _alias_map: Optional[Dict[str, str]] = field(default=None, repr=False)
    _pending_before: Optional[Set[str]] = field(default=None, repr=False)
    _runtime_failures: int = field(default=0, repr=False)
    _visitor_output_at_step_start: str = field(default="", repr=False)

    def reset(self) -> None:
        self.tick_records.clear()
        self.step_metadata.clear()
        self._pending_before = None
        self._runtime_failures = 0
        self._visitor_output_at_step_start = ""
        self.runtime_capture_mode = "full_tree_snapshot"
        self.stale_status_risk = True

    def configure_structure_map(self, structure_map: Dict[str, FailureNode]) -> None:
        self._structure_map = dict(structure_map)
        self._alias_map = build_structure_map_aliases(structure_map)

    def start_runtime_run(self) -> None:
        self.reset()

    def before_env_step(
        self,
        step_index: int,
        env: Any,
        agent: Any,
        bt: Any,
    ) -> None:
        del step_index
        cs = getattr(agent, "condition_set", None) or set()
        self._pending_before = set(str(x) for x in cs)
        visitor = getattr(bt, "visitor", None)
        self._visitor_output_at_step_start = (
            getattr(visitor, "output_str", "") if visitor is not None else ""
        )
        for attr in (
            "last_runtime_script_success",
            "last_runtime_script_message",
            "last_runtime_script_action",
        ):
            if hasattr(env, attr):
                setattr(env, attr, None)

    def after_env_step(
        self,
        step_index: int,
        env: Any,
        agent: Any,
        bt: Any,
        step_result: Optional[bool] = None,
        agent_step_result: Optional[bool] = None,
    ) -> None:
        after_cs = getattr(agent, "condition_set", None) or set()
        after_set = set(str(x) for x in after_cs)
        before_set = self._pending_before if self._pending_before is not None else set()

        root = getattr(bt, "root", None)
        visitor = getattr(bt, "visitor", None)
        visitor_out = getattr(visitor, "output_str", "") if visitor is not None else ""
        visitor_active = _parse_visitor_output(visitor_out)
        visitor_changed = visitor_out != self._visitor_output_at_step_start

        raw_events, capture_mode, active_ok, stale_risk = _capture_raw_events(
            root,
            self._alias_map,
            self._structure_map,
            visitor_active,
            visitor_changed,
            agent_step_result,
        )

        stats = _TickCleaningStats(active_nodes_count=len(raw_events))
        events = _refresh_condition_events(raw_events, after_set, stats)
        script_ok = getattr(env, "last_runtime_script_success", None)
        script_msg = getattr(env, "last_runtime_script_message", None)
        script_action = getattr(env, "last_runtime_script_action", None)
        if script_ok is False:
            self._runtime_failures += 1
        events = _enrich_action_completion(
            events,
            script_action=script_action,
            script_ok=script_ok,
            structure_map=self._structure_map,
            stats=stats,
        )
        events = _dedupe_node_events_prefer_better(events)

        bb = _condition_set_to_blackboard(after_set)
        bb["__decision_signature__"] = (
            events[0].node_name if events else "__idle__",
            events[0].status if events else "RUNNING",
        )

        meta: Dict[str, Any] = {
            "step_index": step_index,
            "agent_step_result": agent_step_result,
            "env_step_result": step_result,
            "runtime_script_success": script_ok,
            "runtime_script_message": script_msg,
            "runtime_last_action": script_action,
            "runtime_last_action_success": script_ok,
            "runtime_last_action_message": script_msg,
            "node_events_count": len(events),
            "raw_node_events_count": len(raw_events),
            "runtime_capture_mode": capture_mode,
            "active_node_capture_success": active_ok,
            "stale_status_risk": stale_risk,
            "stale_failure_corrected": stats.stale_failure_corrected,
            "stale_running_replaced": stats.stale_running_replaced,
            "refreshed_condition_count": stats.refreshed_condition_count,
            "action_completion_applied": stats.action_completion_applied,
            "action_failure_marked": stats.action_failure_marked,
            "active_nodes_per_tick": stats.active_nodes_count,
            "visitor_active_nodes": sorted(visitor_active.keys()),
        }
        self.step_metadata.append(meta)
        self.runtime_capture_mode = capture_mode
        self.stale_status_risk = stale_risk

        updates = _predicate_diff(step_index, before_set, after_set)
        reads: List[BlackboardReadRef] = []
        if self._structure_map:
            for ev in events:
                if ev.node_name in self._structure_map:
                    for rk in self._structure_map[ev.node_name].blackboard_reads:
                        sk = str(rk)
                        if sk in bb and sk != "__decision_signature__":
                            reads.append(
                                BlackboardReadRef(node_name=ev.node_name, key=sk)
                            )

        self.tick_records.append(
            TickRecord(
                tick=step_index,
                node_events=events,
                control_flow=[],
                blackboard_state=bb,
                blackboard_updates=updates,
                blackboard_reads=reads,
            )
        )
        self._pending_before = after_set

    def aggregate_trace_cleaning_metrics(self) -> Dict[str, Any]:
        """Run-level Phase 5C metrics for matrix / reports."""
        if not self.step_metadata:
            return {
                "runtime_trace_cleaning_applied": True,
                "stale_failure_count": 0,
                "stale_running_count": 0,
                "refreshed_condition_count": 0,
                "active_nodes_per_tick_avg": 0.0,
                "fallback_snapshot_ticks": 0,
                "active_node_capture_success": False,
                "action_completion_ticks": 0,
            }
        n = len(self.step_metadata)
        stale_fail = sum(int(m.get("stale_failure_corrected") or 0) for m in self.step_metadata)
        stale_run = sum(int(m.get("stale_running_replaced") or 0) for m in self.step_metadata)
        refreshed = sum(int(m.get("refreshed_condition_count") or 0) for m in self.step_metadata)
        active_sum = sum(int(m.get("active_nodes_per_tick") or 0) for m in self.step_metadata)
        fallback = sum(
            1
            for m in self.step_metadata
            if str(m.get("runtime_capture_mode", "")).startswith("full_tree")
        )
        action_ticks = sum(
            1 for m in self.step_metadata if int(m.get("action_completion_applied") or 0) > 0
        )
        return {
            "runtime_trace_cleaning_applied": True,
            "stale_failure_count": stale_fail,
            "stale_running_count": stale_run,
            "refreshed_condition_count": refreshed,
            "active_nodes_per_tick_avg": round(active_sum / n, 2) if n else 0.0,
            "fallback_snapshot_ticks": fallback,
            "active_node_capture_success": any(
                m.get("active_node_capture_success") for m in self.step_metadata
            ),
            "action_completion_ticks": action_ticks,
        }

    def maybe_append_success_marker(self, *, goal_met: bool) -> None:
        if not goal_met:
            return
        if os.environ.get("BTPG_BTRACE_RUNTIME_SUCCESS_MARKER", "0") != "1":
            return
        if not self.tick_records:
            return
        last = self.tick_records[-1]
        marker = NodeEvent(
            node_name=_VH_GOAL_MARKER,
            node_type="Condition",
            status="SUCCESS",
        )
        if not any(ev.node_name == _VH_GOAL_MARKER for ev in last.node_events):
            last.node_events.append(marker)

    def build_tick_records(self) -> List[TickRecord]:
        return list(self.tick_records)

    def print_debug_summary(self, sample_ticks: int = 2) -> None:
        agg = self.aggregate_trace_cleaning_metrics()
        n = len(self.tick_records)
        print(f"[VirtualHomeRuntimeBTraceAdapter] runtime ticks={n}")
        print(f"  capture_mode (last step): {self.runtime_capture_mode}")
        print(f"  stale_status_risk (last step): {self.stale_status_risk}")
        print(f"  trace_cleaning: stale_failures_corrected={agg['stale_failure_count']}")
        print(f"  trace_cleaning: conditions_refreshed={agg['refreshed_condition_count']}")
        print(f"  trace_cleaning: fallback_ticks={agg['fallback_snapshot_ticks']}")
        if n == 0:
            return
        for i in range(min(sample_ticks, n)):
            rec = self.tick_records[i]
            meta = self.step_metadata[i] if i < len(self.step_metadata) else {}
            print(
                f"  sample tick={rec.tick} events={len(rec.node_events)} "
                f"raw={meta.get('raw_node_events_count')} "
                f"mode={meta.get('runtime_capture_mode')} "
                f"unity_ok={meta.get('runtime_script_success')}"
            )
        if self._structure_map:
            validate_tick_records_against_structure_map(
                self.tick_records, self._structure_map, print_report=True
            )
        print(f"  runtime Unity script failures observed: {self._runtime_failures}")
