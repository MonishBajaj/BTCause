from __future__ import annotations

import copy
import warnings
from itertools import combinations
from typing import Any, Dict, List, Optional, Set

from btrace.shared.data_types import (
    CausalityResult,
    ConcurrentRootCause,
    FailureNode,
    NodeEvent,
    RootCauseResult,
    TickRecord,
)
from btrace.shared.mission_outcome import (
    FAILURE as OUTCOME_FAILURE,
    RUNNING as OUTCOME_RUNNING,
    SUCCESS as OUTCOME_SUCCESS,
    UNKNOWN as OUTCOME_UNKNOWN,
    MissionOutcomeEvaluator,
    MissionOutcomeInputs,
    default_outcome_evaluator,
    evaluate_mission_outcome,
    last_tick,
)
from btrace.shared.counterfactual_state import (
    FAILURE as CF_FAILURE,
    METHOD_STRUCTURAL,
    NOT_EXECUTED,
    SUCCESS as CF_SUCCESS,
    TAXONOMY_COUNTERFACTUAL_RUNNING,
    TAXONOMY_COUNTERFACTUAL_UNKNOWN,
    TAXONOMY_MISSION_FAILURE,
    TAXONOMY_MISSION_SUCCESS,
    FreezeNode,
    SetNodeOutcome,
)
from btrace.shared.status_lookup import ROOT_SOURCE_EXPLICIT, ROOT_SOURCE_INFERRED, get_node_status
from btrace.step4_causality_testing.structural_counterfactual import StructuralCounterfactualEngine


def _set_event_status(rec: TickRecord, node_name: str, status: str) -> None:
    """Replace event status for a node in one tick record."""
    new_events: List[NodeEvent] = []
    for ev in rec.node_events:
        if ev.node_name == node_name:
            new_events.append(NodeEvent(node_name=ev.node_name, node_type=ev.node_type, status=status))
        else:
            new_events.append(ev)
    rec.node_events = new_events


def _infer_root_name(
    tick_records: List[TickRecord],
    structure_map: Dict[str, FailureNode],
) -> str:
    """Legacy root inference for traces that do not supply ``root_node_name``.

    Prefer an explicit structural root from the caller. This fallback exists for
    incomplete/manual traces only. It is **not** the production root mechanism.

    Order: unique parent-less structure-map node, then most frequent tick event,
    then first composite on the last tick, then ``root_sequence``.
    """
    from btrace.shared.status_lookup import structural_root_name

    structural = structural_root_name(structure_map)
    if structural:
        return structural

    # Option 2: most frequently observed event (legacy incomplete traces).
    counts: Dict[str, int] = {}
    for rec in tick_records:
        for ev in rec.node_events:
            counts[ev.node_name] = counts.get(ev.node_name, 0) + 1
    if counts:
        ranked = sorted(
            counts.items(),
            key=lambda kv: (
                kv[1],
                kv[0] in structure_map and structure_map[kv[0]].node_type == "Sequence",
            ),
            reverse=True,
        )
        if ranked:
            return ranked[0][0]

    # Option 3 fallback: first composite in last tick.
    if tick_records:
        last = max(tick_records, key=lambda r: r.tick)
        for ev in last.node_events:
            if ev.node_type in ("Sequence", "Selector", "Parallel"):
                return ev.node_name

    return "root_sequence"


def recompute_mission_outcome(
    tick_records: List[TickRecord],
    structure_map: Dict[str, FailureNode],
    root_node_name: Optional[str] = None,
    *,
    outcome_evaluator: Optional[MissionOutcomeEvaluator] = None,
    goal_predicates: Optional[List[str]] = None,
    termination_status: Optional[str] = None,
) -> str:
    """Canonical φ. Production default is ROOT_STATUS; never guesses SUCCESS from leaves."""
    return evaluate_mission_outcome(
        tick_records,
        structure_map,
        root_node_name=root_node_name,
        evaluator=outcome_evaluator,
        goal_predicates=goal_predicates,
        termination_status=termination_status,
    )


def _is_node_success_from(
    mod: List[TickRecord],
    node_name: str,
    from_tick: int,
) -> bool:
    """Return True if every event for ``node_name`` in ticks >= ``from_tick``
    has status SUCCESS, OR the node does not appear in those ticks at all.

    Return False if any event for ``node_name`` in ticks >= ``from_tick`` has
    status != SUCCESS.

    Used as a monotonicity guard by ``_propagate_intervention`` so already-fixed
    nodes are not re-added to the fixed-point worklist.
    """
    for rec in mod:
        if rec.tick < from_tick:
            continue
        for ev in rec.node_events:
            if ev.node_name == node_name:
                if ev.status != "SUCCESS":
                    return False
    return True


def _propagate_intervention(
    mod: List[TickRecord],
    candidate: FailureNode,
    structure_map: Dict[str, FailureNode],
    root_node_name: Optional[str] = None,
) -> None:
    """Apply structural + intra-agent data propagation from a candidate
    intervention, transitively, via a fixed-point loop.

    Fixes two bugs in the previous single-pass version:
      (1) The sequence short-circuit rule used an exact-equality check
          against the string "Sequence" which never matched the stored
          class-name style "SequenceNode". The check is now a
          case-insensitive ``startswith("sequence")``.
      (2) Blackboard-key propagation was single-hop. The loop below
          repeats until no new nodes are flipped, so multi-hop
          write/read chains (e.g. A writes K1, B reads K1 and writes K2,
          C reads K2) are all covered when A is the intervened candidate.
    """
    if structure_map.get(candidate.node_name) is None:
        return

    from_tick = candidate.tick
    nodes_just_fixed: Set[str] = {candidate.node_name}

    max_iterations = len(structure_map) + 1
    for _ in range(max_iterations):
        newly_fixed: Set[str] = set()

        for node_name in nodes_just_fixed:
            fn = structure_map.get(node_name)
            if fn is None:
                continue

            # Rule A: sequence short-circuit — unblock later siblings.
            if (fn.parent_type or "").lower().startswith("sequence") \
                    and fn.parent_name is not None:
                for sib_name, sib_fn in structure_map.items():
                    if sib_name == node_name:
                        continue
                    if sib_fn.parent_name != fn.parent_name:
                        continue
                    if sib_fn.child_index <= fn.child_index:
                        continue
                    if _is_node_success_from(mod, sib_name, from_tick):
                        continue
                    for rec in mod:
                        if rec.tick >= from_tick:
                            _set_event_status(rec, sib_name, "SUCCESS")
                    newly_fixed.add(sib_name)

            # Rule B: intra-agent data propagation — writers fixed =>
            # readers can succeed.
            #
            # CRITICAL: use ``fn.blackboard_writes`` (the writes of
            # node_name, the currently-propagating node), NOT
            # ``candidate.blackboard_writes``. That is what makes the
            # chain follow multiple hops instead of only one.
            written_keys = set(fn.blackboard_writes)
            if written_keys:
                for other_name, other_fn in structure_map.items():
                    if other_name == node_name:
                        continue
                    if not (written_keys & set(other_fn.blackboard_reads)):
                        continue
                    if _is_node_success_from(mod, other_name, from_tick):
                        continue
                    for rec in mod:
                        if rec.tick >= from_tick:
                            _set_event_status(rec, other_name, "SUCCESS")
                    newly_fixed.add(other_name)

        if not newly_fixed:
            break
        nodes_just_fixed = newly_fixed

    _lift_root_if_no_failed_leaves(mod, structure_map, root_node_name)


def _lift_root_if_no_failed_leaves(
    mod: List[TickRecord],
    structure_map: Dict[str, FailureNode],
    root_node_name: Optional[str] = None,
) -> None:
    if not mod:
        return
    root = root_node_name or _infer_root_name(mod, structure_map)
    last = max(mod, key=lambda r: r.tick)
    has_failed_leaf = any(
        ev.node_name in structure_map
        and structure_map[ev.node_name].node_type in ("Action", "Condition")
        and ev.status == "FAILURE"
        for ev in last.node_events
    )
    if not has_failed_leaf:
        _set_event_status(last, root, "SUCCESS")


def _node_failed_in_trace(original: List[TickRecord], candidate: FailureNode) -> bool:
    for rec in original:
        if rec.tick < candidate.tick:
            continue
        for ev in rec.node_events:
            if ev.node_name == candidate.node_name:
                return ev.status == "FAILURE"
    return False


class HalpernPearlTester:
    """Halpern-Pearl actual causality for single-agent BT traces.

    When *dag* is supplied (the networkx DiGraph from Step 3), every node
    confirmed by AC1-AC3 automatically triggers upstream recursion via
    ``find_root_cause``, which walks DAG predecessors until it reaches a
    confirmed-cause node with no confirmed-cause predecessors.  That node is
    the true root cause.  The result is stored in
    ``CausalityResult.root_cause_result``.

    Without *dag* the tester behaves exactly as before (proximate cause only).
    """

    def __init__(
        self,
        tick_records: List[TickRecord],
        structure_map: Dict[str, FailureNode],
        root_node_name: Optional[str] = None,
        dag: Optional[Any] = None,
        *,
        outcome_evaluator: Optional[MissionOutcomeEvaluator] = None,
        goal_predicates: Optional[List[str]] = None,
        termination_status: Optional[str] = None,
        use_legacy_propagation: bool = False,
    ) -> None:
        self.original = copy.deepcopy(tick_records)
        self.structure_map = structure_map
        if root_node_name:
            self.root_node_name = root_node_name
            self.root_source = ROOT_SOURCE_EXPLICIT
        else:
            self.root_node_name = _infer_root_name(tick_records, structure_map)
            self.root_source = ROOT_SOURCE_INFERRED
        self.dag = dag
        self.outcome_evaluator = outcome_evaluator or default_outcome_evaluator()
        self.goal_predicates = list(goal_predicates) if goal_predicates else None
        self.termination_status = termination_status
        self.use_legacy_propagation = use_legacy_propagation
        self.structural_engine = StructuralCounterfactualEngine()
        # Populated by test_all_candidates so find_root_cause can HP-test predecessors.
        self._all_failure_nodes: List[FailureNode] = []
        # Covers every structurally known node, not just failure candidates.
        # Used as a fallback in find_root_cause's two-stage predecessor lookup so
        # that non-candidate predecessors (nodes present in the DAG but never
        # collected as failure candidates) can still be HP-tested instead of
        # silently dropped.
        self._all_nodes_fn_map: Dict[str, FailureNode] = dict(structure_map)

    def _observed_status(self, node_name: str) -> Optional[str]:
        last = last_tick(self.original)
        if last is None:
            return None
        return get_node_status(last, node_name)

    def _taxonomy(self, outcome: str) -> tuple[str, str]:
        if outcome == OUTCOME_SUCCESS:
            return "mission_success", TAXONOMY_MISSION_SUCCESS
        if outcome == OUTCOME_RUNNING:
            return "no_effect", TAXONOMY_COUNTERFACTUAL_RUNNING
        if outcome == OUTCOME_UNKNOWN:
            return "no_effect", TAXONOMY_COUNTERFACTUAL_UNKNOWN
        return "no_effect", TAXONOMY_MISSION_FAILURE

    def _structural_counterfactual(
        self, candidate: FailureNode, W: List[FailureNode]
    ):
        freezes: List[FreezeNode] = []
        for w in W:
            status = self._observed_status(w.node_name)
            if status is None:
                status = CF_FAILURE if _node_failed_in_trace(self.original, w) else NOT_EXECUTED
            freezes.append(FreezeNode(w.node_name, status))
        cf = self.structural_engine.evaluate(
            self.original,
            self.structure_map,
            [SetNodeOutcome(candidate.node_name, CF_SUCCESS)],
            self.root_node_name,
            freezes=freezes,
        )
        outcome = self.outcome_evaluator.evaluate(
            MissionOutcomeInputs(
                tick_records=self.original,
                structure_map=self.structure_map,
                root_node_name=self.root_node_name,
                goal_predicates=self.goal_predicates,
                termination_status=None,
                explicit_root_status=cf.root_status,
            )
        ).outcome
        return cf, outcome

    def _legacy_counterfactual_outcome(
        self, candidate: FailureNode, W: List[FailureNode]
    ) -> str:
        mod = self._build_counterfactual(candidate, W)
        return self._mission_outcome(mod)

    def _cf_fields(self, candidate: FailureNode, cf=None, outcome: Optional[str] = None) -> dict:
        ir, taxonomy = self._taxonomy(outcome) if outcome is not None else ("no_effect", None)
        return {
            "counterfactual_method": METHOD_STRUCTURAL,
            "counterfactual_root_status": None if cf is None else cf.root_status,
            "counterfactual_outcome": outcome,
            "intervention_taxonomy": taxonomy,
            "observed_status": self._observed_status(candidate.node_name),
            "intervened_status": None if cf is None else CF_SUCCESS,
            "unknown_node_count": None if cf is None else cf.unknown_node_count,
            "newly_reachable_count": None if cf is None else cf.newly_reachable_count,
            "intervention_result": ir,
        }

    def _mission_outcome(self, tick_records: List[TickRecord]) -> str:
        return self.outcome_evaluator.evaluate_ticks(
            tick_records,
            self.structure_map,
            root_node_name=self.root_node_name,
            goal_predicates=self.goal_predicates,
            termination_status=self.termination_status,
        )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def test_candidate(self, candidate: FailureNode, other_failures: List[FailureNode]) -> CausalityResult:
        """AC1-AC3 test plus optional upstream root-cause recursion."""
        result = self._test_candidate_hp(candidate, other_failures)
        if result.is_actual_cause and self.dag is not None and candidate.node_name in self.dag:
            result.root_cause_result = self.find_root_cause(
                node_name=candidate.node_name,
                dag=self.dag,
                proximate_cause=candidate.node_name,
            )
        return result

    def test_all_candidates(self, candidates: List[FailureNode]) -> List[CausalityResult]:
        # Store the full set so find_root_cause can build HP-test inputs for predecessors.
        self._all_failure_nodes = list(candidates)
        out: List[CausalityResult] = []
        for c in candidates:
            others = [x for x in candidates if x.node_name != c.node_name]
            out.append(self.test_candidate(c, others))
        return out

    def find_root_cause(
        self,
        node_name: str,
        dag: Any,
        proximate_cause: str,
        visited: Optional[Set[str]] = None,
        depth: int = 0,
    ) -> RootCauseResult:
        """Walk DAG predecessors of *node_name*, HP-testing each one.

        Stops when the current node has no predecessor that passes HP
        (making it the root cause) or when all paths have been visited.
        When two or more predecessors simultaneously pass HP the result is
        marked as ``is_concurrent=True`` and the full set is captured in
        ``concurrent_root_cause``.

        Parameters
        ----------
        node_name:
            The confirmed-cause node whose upstream we are exploring.
        dag:
            The Step 3 networkx DiGraph.
        proximate_cause:
            The original HP-confirmed node that started this search.
            Preserved unchanged through all recursion levels.
        visited:
            Cycle guard — node names already explored in this branch.
        depth:
            Number of upstream hops taken so far (0-based at the proximate
            cause).
        """
        if visited is None:
            visited = set()
        visited.add(node_name)

        predecessors = [p for p in dag.predecessors(node_name) if p not in visited]

        if not predecessors:
            # Branch A — no upstream nodes left; current node is the structural root cause.
            return RootCauseResult(
                root_cause=node_name,
                proximate_cause=proximate_cause,
                recursion_depth=depth,
            )

        # Two-stage lookup: prefer failure-candidate FailureNode objects (which
        # carry the observed failure tick), falling back to the full structural
        # map for nodes that appear in the DAG but were never collected as
        # failure candidates.
        fn_by_name: Dict[str, FailureNode] = {f.node_name: f for f in self._all_failure_nodes}

        unresolvable_predecessors: List[str] = []
        causal_predecessors: List[str] = []
        for pred_name in predecessors:
            pred_fn = fn_by_name.get(pred_name)                  # stage 1: failure candidates
            if pred_fn is None:
                pred_fn = self._all_nodes_fn_map.get(pred_name)  # stage 2: all structural nodes
            if pred_fn is None:
                # Node exists in the DAG but has no tick record in structure_map.
                warnings.warn(
                    f"DAG predecessor '{pred_name}' of '{node_name}' exists in the causal "
                    f"graph but has no entry in structure_map; marked as unresolvable.",
                    stacklevel=2,
                )
                unresolvable_predecessors.append(pred_name)
                continue
            others = [f for f in self._all_failure_nodes if f.node_name != pred_name]
            # Use _test_candidate_hp to avoid re-triggering find_root_cause
            # (which would cause unbounded recursion).
            hp_result = self._test_candidate_hp(pred_fn, others)
            if hp_result.is_actual_cause:
                causal_predecessors.append(pred_name)

        if not causal_predecessors:
            # Branch B — predecessors exist but none pass HP; node_name is the root cause.
            return RootCauseResult(
                root_cause=node_name,
                proximate_cause=proximate_cause,
                recursion_depth=depth,
                unresolvable_predecessors=unresolvable_predecessors,
            )

        if len(causal_predecessors) == 1:
            # Branch C — single confirmed predecessor; recurse one level deeper.
            child = self.find_root_cause(
                node_name=causal_predecessors[0],
                dag=dag,
                proximate_cause=proximate_cause,
                visited=visited,
                depth=depth + 1,
            )
            # Merge any unresolvables found at this level into the child result
            # so they are not silently discarded during recursion.
            if unresolvable_predecessors:
                child.unresolvable_predecessors.extend(unresolvable_predecessors)
            return child

        # Branch D — multiple confirmed predecessors; concurrent root causes.
        return RootCauseResult(
            root_cause="",
            proximate_cause=proximate_cause,
            is_concurrent=True,
            concurrent_root_cause=ConcurrentRootCause(
                node_names=causal_predecessors,
                proximate_cause=proximate_cause,
            ),
            recursion_depth=depth + 1,
            unresolvable_predecessors=unresolvable_predecessors,
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _test_candidate_hp(self, candidate: FailureNode, other_failures: List[FailureNode]) -> CausalityResult:
        """Pure AC1-AC3 test with no upstream recursion.

        Called by both the public ``test_candidate`` and internally by
        ``find_root_cause`` when probing predecessor nodes.  Keeping
        recursion out of this method prevents infinite loops.
        """
        mission_failed = self._mission_outcome(self.original) == OUTCOME_FAILURE
        node_failed = _node_failed_in_trace(self.original, candidate)
        base_fields = self._cf_fields(candidate)
        if not (mission_failed and node_failed):
            return CausalityResult(
                node_name=candidate.node_name,
                tick=candidate.tick,
                is_actual_cause=False,
                responsibility=0.0,
                contingency_set=[],
                ac1_passed=False,
                ac2_passed=False,
                ac3_passed=True,
                intervention_result="no_effect",
                counterfactual_method=METHOD_STRUCTURAL,
                observed_status=base_fields["observed_status"],
            )

        others = [f for f in other_failures if f.node_name != candidate.node_name]
        empty_cf = None
        empty_outcome = None
        last_cf = None
        last_outcome = None
        for size in range(0, len(others) + 1):
            for W in combinations(others, size):
                w_list = list(W)
                if self.use_legacy_propagation:
                    outcome = self._legacy_counterfactual_outcome(candidate, w_list)
                    cf = None
                else:
                    cf, outcome = self._structural_counterfactual(candidate, w_list)
                last_cf, last_outcome = cf, outcome
                if size == 0:
                    empty_cf, empty_outcome = cf, outcome
                if outcome == OUTCOME_SUCCESS:
                    fields = self._cf_fields(candidate, cf, outcome)
                    return CausalityResult(
                        node_name=candidate.node_name,
                        tick=candidate.tick,
                        is_actual_cause=True,
                        responsibility=1.0 / (1.0 + len(w_list)),
                        contingency_set=[w.node_name for w in w_list],
                        ac1_passed=True,
                        ac2_passed=True,
                        ac3_passed=True,
                        **fields,
                    )

        report_cf = empty_cf if empty_cf is not None else last_cf
        report_outcome = empty_outcome if empty_outcome is not None else last_outcome
        fields = self._cf_fields(candidate, report_cf, report_outcome)
        return CausalityResult(
            node_name=candidate.node_name,
            tick=candidate.tick,
            is_actual_cause=False,
            responsibility=0.0,
            contingency_set=[],
            ac1_passed=True,
            ac2_passed=False,
            ac3_passed=True,
            **fields,
        )

    def _build_counterfactual(self, candidate: FailureNode, W: List[FailureNode]) -> List[TickRecord]:
        mod = copy.deepcopy(self.original)

        # Candidate intervention.
        for rec in mod:
            if rec.tick >= candidate.tick:
                _set_event_status(rec, candidate.node_name, "SUCCESS")

        _propagate_intervention(mod, candidate, self.structure_map, self.root_node_name)

        # Freeze W at original values.
        for w in W:
            by_tick = {r.tick: r for r in self.original}
            for rec in mod:
                orec = by_tick.get(rec.tick)
                if orec is None:
                    continue
                for ev in orec.node_events:
                    if ev.node_name == w.node_name:
                        _set_event_status(rec, w.node_name, ev.status)
                        break

        _lift_root_if_no_failed_leaves(mod, self.structure_map, self.root_node_name)
        return mod
