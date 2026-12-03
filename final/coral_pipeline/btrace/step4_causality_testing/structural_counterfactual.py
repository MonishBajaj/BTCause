"""Generic structural counterfactual engine for Behavior Trees.

Recomputes composite control-flow from BT semantics after interventions on
existing represented nodes. Does not apply action effects, world dynamics,
or fabricate success of unexecuted later siblings.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Optional, Sequence, Set, Tuple

from btrace.shared.counterfactual_state import (
    FAILURE,
    METHOD_STRUCTURAL,
    NOT_EXECUTED,
    PARALLEL_ALL_SUCCESS,
    PARALLEL_FAILURE_THRESHOLD,
    PARALLEL_ONE_SUCCESS,
    PARALLEL_SUCCESS_THRESHOLD,
    RUNNING,
    SUCCESS,
    UNKNOWN,
    CounterfactualNodeState,
    FreezeNode,
    ParallelPolicy,
    SetNodeOutcome,
)
from btrace.shared.data_types import FailureNode, TickRecord
from btrace.shared.mission_outcome import last_tick as _last_tick
from btrace.shared.status_lookup import COMPOSITE_NODE_TYPES, get_node_status, structural_root_name


def _is_composite_type(node_type: Optional[str]) -> bool:
    if not node_type:
        return False
    return node_type in COMPOSITE_NODE_TYPES or node_type.lower() in {
        "sequence",
        "selector",
        "fallback",
        "parallel",
        "decorator",
    }


def _normalize_composite_type(node_type: Optional[str]) -> str:
    if not node_type:
        return "Unknown"
    lower = node_type.lower()
    if lower.startswith("sequence"):
        return "Sequence"
    if lower.startswith("selector") or lower.startswith("fallback"):
        return "Selector"
    if lower.startswith("parallel"):
        return "Parallel"
    if lower.startswith("decorator"):
        return "Decorator"
    return node_type


@dataclass
class StructuralCounterfactualResult:
    root_name: Optional[str]
    root_status: str
    method: str = METHOD_STRUCTURAL
    states: Dict[str, CounterfactualNodeState] = field(default_factory=dict)
    unknown_node_count: int = 0
    newly_reachable_count: int = 0
    affected_nodes: List[str] = field(default_factory=list)


class StructuralCounterfactualEngine:
    """Framework-independent BT control-state recomputation."""

    def evaluate(
        self,
        tick_records: Sequence[TickRecord],
        structure_map: Mapping[str, FailureNode],
        interventions: Sequence[SetNodeOutcome],
        root_node_name: Optional[str] = None,
        *,
        freezes: Sequence[FreezeNode] = (),
        parallel_policies: Optional[Mapping[str, ParallelPolicy]] = None,
        absent_nodes: Sequence[str] = (),
    ) -> StructuralCounterfactualResult:
        last = _last_tick(list(tick_records))
        children, parent, types = self._build_tree(tick_records, structure_map)
        absent = {str(n) for n in absent_nodes if n}
        if absent:
            for name, kids in list(children.items()):
                children[name] = [k for k in kids if k not in absent]
            for name in list(parent.keys()):
                if name in absent:
                    parent.pop(name, None)
        root = root_node_name or structural_root_name(dict(structure_map))
        states = self._observe(last, structure_map, children, parent, types)
        # Absent nodes are structurally removed — drop observed failure status.
        for name in absent:
            states.pop(name, None)
        newly_reachable = 0

        for freeze in freezes:
            st = states.setdefault(
                freeze.node_name,
                CounterfactualNodeState(
                    node_name=freeze.node_name,
                    status=freeze.status,
                    node_type=types.get(freeze.node_name),
                ),
            )
            st.status = freeze.status
            st.frozen = True
            st.intervened = True
            if freeze.status not in (NOT_EXECUTED, UNKNOWN):
                st.executed = True
                st.reachable = True

        for intervention in interventions:
            st = states.setdefault(
                intervention.node_name,
                CounterfactualNodeState(
                    node_name=intervention.node_name,
                    status=intervention.status,
                    node_type=types.get(intervention.node_name),
                ),
            )
            if st.frozen:
                continue
            st.status = intervention.status
            st.intervened = True
            st.reachable = True
            if intervention.status != NOT_EXECUTED:
                st.executed = True

        affected = self._affected_nodes(interventions, freezes, parent, children, states)
        # Structural absence: seed parent chain and mark later siblings reachable.
        for name in absent:
            cur: Optional[str] = parent.get(name)
            # parent map may still hold pre-removal parent via structure_map
            if cur is None and name in structure_map:
                cur = structure_map[name].parent_name
            seen: Set[str] = set()
            while cur and cur not in seen:
                seen.add(cur)
                affected.add(cur)
                cur = parent.get(cur)
        newly_reachable += self._mark_reachable_unknowns(affected, children, types, states)
        newly_reachable += self._mark_reachable_after_absence(
            absent, children, types, states, affected, structure_map, parent
        )

        composites = []
        for name in affected:
            ntype = types.get(name)
            if ntype is None and name in states:
                ntype = states[name].node_type
            if _is_composite_type(ntype):
                composites.append(name)
        composites.sort(key=lambda n: self._depth(n, parent), reverse=True)
        for name in composites:
            st = states.get(name)
            if st is None or st.frozen:
                continue
            st.status = self._recompute_composite(
                name,
                children.get(name, []),
                types.get(name) or st.node_type,
                states,
                parallel_policies or {},
            )
            st.reachable = True

        root_status = UNKNOWN
        if root and root in states:
            root_status = states[root].status
        elif root:
            root_status = UNKNOWN

        unknown_count = sum(1 for s in states.values() if s.status == UNKNOWN)
        return StructuralCounterfactualResult(
            root_name=root,
            root_status=root_status,
            method=METHOD_STRUCTURAL,
            states=states,
            unknown_node_count=unknown_count,
            newly_reachable_count=newly_reachable,
            affected_nodes=sorted(affected),
        )

    def _build_tree(
        self,
        tick_records: Sequence[TickRecord],
        structure_map: Mapping[str, FailureNode],
    ) -> Tuple[Dict[str, List[str]], Dict[str, Optional[str]], Dict[str, str]]:
        children: Dict[str, List[str]] = {}
        parent: Dict[str, Optional[str]] = {}
        types: Dict[str, str] = {}

        for name, node in structure_map.items():
            types[name] = node.node_type
            parent.setdefault(name, node.parent_name)
            if node.parent_name:
                children.setdefault(node.parent_name, [])
                if name not in children[node.parent_name]:
                    children[node.parent_name].append(name)

        for rec in tick_records:
            for entry in rec.control_flow or []:
                types.setdefault(entry.composite_name, entry.composite_type)
                ordered = list(entry.children or [])
                if ordered:
                    children[entry.composite_name] = ordered
                for child in ordered:
                    parent.setdefault(child, entry.composite_name)

        for name, kids in list(children.items()):
            if name in structure_map:
                kids_sorted = sorted(
                    [k for k in kids if k in structure_map],
                    key=lambda n: structure_map[n].child_index,
                )
                extras = [k for k in kids if k not in structure_map]
                # Prefer control-flow order when it contains every listed child.
                cf_order = kids
                if set(kids_sorted + extras) == set(cf_order) and cf_order:
                    children[name] = cf_order
                else:
                    children[name] = kids_sorted + extras
        return children, parent, types

    def _observe(
        self,
        last: Optional[TickRecord],
        structure_map: Mapping[str, FailureNode],
        children: Mapping[str, List[str]],
        parent: Mapping[str, Optional[str]],
        types: Mapping[str, str],
    ) -> Dict[str, CounterfactualNodeState]:
        names: Set[str] = set(structure_map) | set(parent) | set(children)
        for kids in children.values():
            names.update(kids)
        failed_children: Set[str] = set()
        if last is not None:
            for entry in last.control_flow or []:
                names.add(entry.composite_name)
                names.update(entry.children or [])
                if entry.failed_child:
                    failed_children.add(entry.failed_child)

        states: Dict[str, CounterfactualNodeState] = {}
        for name in names:
            observed_status = get_node_status(last, name) if last is not None else None
            if observed_status is None and name in failed_children:
                observed_status = FAILURE
            if observed_status is None:
                status = NOT_EXECUTED
                observed = False
                executed = False
                reachable = False
            else:
                status = observed_status
                observed = True
                executed = True
                reachable = True
            states[name] = CounterfactualNodeState(
                node_name=name,
                status=status,
                observed=observed,
                executed=executed,
                reachable=reachable,
                node_type=types.get(name) or (
                    structure_map[name].node_type if name in structure_map else None
                ),
                observed_status=observed_status,
            )
        return states

    def _affected_nodes(
        self,
        interventions: Sequence[SetNodeOutcome],
        freezes: Sequence[FreezeNode],
        parent: Mapping[str, Optional[str]],
        children: Mapping[str, List[str]],
        states: Mapping[str, CounterfactualNodeState],
    ) -> Set[str]:
        seeds = [item.node_name for item in interventions] + [item.node_name for item in freezes]
        affected: Set[str] = set()
        for seed in seeds:
            cur: Optional[str] = seed
            seen: Set[str] = set()
            while cur and cur not in seen:
                seen.add(cur)
                affected.add(cur)
                cur = parent.get(cur)
        return affected

    def _mark_reachable_unknowns(
        self,
        affected: Set[str],
        children: Mapping[str, List[str]],
        types: Mapping[str, str],
        states: Dict[str, CounterfactualNodeState],
    ) -> int:
        count = 0
        for name in list(affected):
            if _normalize_composite_type(types.get(name)) != "Sequence":
                continue
            kids = children.get(name, [])
            saw_success_after_repair = False
            for child in kids:
                st = states.get(child)
                if st is None:
                    continue
                if st.intervened and st.status == SUCCESS:
                    saw_success_after_repair = True
                    continue
                if saw_success_after_repair and st.status == NOT_EXECUTED and not st.frozen:
                    st.status = UNKNOWN
                    st.reachable = True
                    st.executed = False
                    count += 1
                    affected.add(child)
        return count

    def _mark_reachable_after_absence(
        self,
        absent: Set[str],
        children: Mapping[str, List[str]],
        types: Mapping[str, str],
        states: Dict[str, CounterfactualNodeState],
        affected: Set[str],
        structure_map: Mapping[str, FailureNode],
        parent: Mapping[str, Optional[str]],
    ) -> int:
        """After RemoveNode, previously blocked Sequence siblings become UNKNOWN."""
        if not absent:
            return 0
        count = 0
        parents: Set[str] = set()
        for name in absent:
            p = parent.get(name)
            if p is None and name in structure_map:
                p = structure_map[name].parent_name
            if p:
                parents.add(p)
        for pname in parents:
            if _normalize_composite_type(types.get(pname) or (
                structure_map[pname].node_type if pname in structure_map else None
            )) != "Sequence":
                continue
            for child in children.get(pname, []):
                if child in absent:
                    continue
                st = states.get(child)
                if st is None:
                    continue
                if st.status == NOT_EXECUTED and not st.frozen:
                    st.status = UNKNOWN
                    st.reachable = True
                    st.executed = False
                    count += 1
                    affected.add(child)
            affected.add(pname)
        return count

    def _depth(self, name: str, parent: Mapping[str, Optional[str]]) -> int:
        depth = 0
        cur: Optional[str] = name
        seen: Set[str] = set()
        while cur and cur not in seen:
            seen.add(cur)
            nxt = parent.get(cur)
            if not nxt:
                break
            cur = nxt
            depth += 1
        return depth

    def _recompute_composite(
        self,
        name: str,
        kids: List[str],
        node_type: Optional[str],
        states: Mapping[str, CounterfactualNodeState],
        parallel_policies: Mapping[str, ParallelPolicy],
    ) -> str:
        kind = _normalize_composite_type(node_type)
        child_statuses = [
            states[c].status if c in states else NOT_EXECUTED for c in kids
        ]
        if kind == "Sequence":
            return self._sequence(child_statuses)
        if kind == "Selector":
            return self._selector(child_statuses)
        if kind == "Parallel":
            return self._parallel(child_statuses, parallel_policies.get(name))
        if kind == "Decorator":
            return self._decorator(child_statuses)
        if not child_statuses:
            st = states.get(name)
            return st.status if st else UNKNOWN
        return UNKNOWN

    def _sequence(self, child_statuses: List[str]) -> str:
        if not child_statuses:
            return SUCCESS
        for status in child_statuses:
            if status == FAILURE:
                return FAILURE
            if status == RUNNING:
                return RUNNING
            if status in (UNKNOWN, NOT_EXECUTED):
                return UNKNOWN
            if status != SUCCESS:
                return UNKNOWN
        return SUCCESS

    def _selector(self, child_statuses: List[str]) -> str:
        if not child_statuses:
            return FAILURE
        for status in child_statuses:
            if status == SUCCESS:
                return SUCCESS
            if status == RUNNING:
                return RUNNING
            if status in (UNKNOWN, NOT_EXECUTED):
                return UNKNOWN
            if status == FAILURE:
                continue
            return UNKNOWN
        return FAILURE

    def _parallel(
        self,
        child_statuses: List[str],
        policy: Optional[ParallelPolicy],
    ) -> str:
        if not child_statuses:
            return SUCCESS
        n_success = sum(1 for s in child_statuses if s == SUCCESS)
        n_fail = sum(1 for s in child_statuses if s == FAILURE)
        n_unknown = sum(1 for s in child_statuses if s in (UNKNOWN, NOT_EXECUTED, RUNNING))
        n = len(child_statuses)
        if n_success == n:
            return SUCCESS
        kind = policy.kind if policy is not None else None
        if kind == PARALLEL_ONE_SUCCESS:
            if n_success >= 1:
                return SUCCESS
            if n_fail == n:
                return FAILURE
            return UNKNOWN
        if kind == PARALLEL_ALL_SUCCESS:
            if n_fail >= 1:
                return FAILURE
            if n_success == n:
                return SUCCESS
            return UNKNOWN
        if kind == PARALLEL_SUCCESS_THRESHOLD and policy and policy.success_threshold is not None:
            if n_success >= policy.success_threshold:
                return SUCCESS
            remaining = n - n_fail
            if remaining < policy.success_threshold:
                return FAILURE
            return UNKNOWN
        if kind == PARALLEL_FAILURE_THRESHOLD and policy and policy.failure_threshold is not None:
            if n_fail >= policy.failure_threshold:
                return FAILURE
            if n_unknown:
                return UNKNOWN
            return SUCCESS if n_fail < policy.failure_threshold else FAILURE
        if n_fail == n:
            return FAILURE
        return UNKNOWN

    def _decorator(self, child_statuses: List[str]) -> str:
        if not child_statuses:
            return UNKNOWN
        child = child_statuses[0]
        if child in (SUCCESS, FAILURE, RUNNING, UNKNOWN, NOT_EXECUTED):
            if child == NOT_EXECUTED:
                return UNKNOWN
            return child
        return UNKNOWN
