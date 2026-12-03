"""AND/OR Requirement Graph. Hypothesis support only; never an HP actual cause."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from btrace.shared.causal_gap import (
    ABSENT_MEANS_FALSE,
    GAP_EXPECTED_EFFECT_MISSING,
    GAP_MISSING_OBSERVATION,
    GAP_PRODUCER_GROUNDING_MISMATCH,
    GAP_UNESTABLISHED_REQUIRED_STATE,
    GAP_UNSATISFIED_REQUIREMENT,
    CausalGap,
    CausalGapAnalysis,
)
from btrace.shared.counterfactual_state import TAXONOMY_COUNTERFACTUAL_UNKNOWN
from btrace.shared.domain_catalogue import (
    CatalogueEntry,
    DomainBehaviorCatalogue,
    apply_binding_to_text,
    ground_behavior,
    grounding_status,
    parse_term,
    placeholder_name,
    unify_terms,
)
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.semantic_index import predicate_holds
from btrace.shared.semantic_ontology import SemanticOntologyProvider
from btrace.shared.semantic_producer import (
    HARD_REJECT,
    GROUNDING_FULLY_GROUNDED,
    SemanticProducerCandidate,
    SemanticProducerQualifier,
)
from btrace.shared.state_model import (
    ROLE_OUTCOME,
    VARIABLE_DERIVED,
    VARIABLE_ENVIRONMENTAL,
    StatePredicate,
)

ACTUAL_CAUSE_UNTESTED = "UNTESTED"

NODE_REQUIREMENT = "REQUIREMENT"
NODE_BEHAVIOR = "BEHAVIOR"
NODE_OBSERVED_STATE = "OBSERVED_STATE"
NODE_UNRESOLVED_PARAMETER = "UNRESOLVED_PARAMETER"
NODE_DEAD_END = "DEAD_END"
NODE_CYCLE = "CYCLE"
NODE_TRUNCATED = "TRUNCATED_SEARCH"
NODE_ENVIRONMENTAL = "ENVIRONMENTAL_REQUIREMENT"
NODE_DERIVATION_UNKNOWN = "DERIVATION_UNKNOWN"

SATISFIED_OBSERVED = "SATISFIED_OBSERVED"
UNSATISFIED_OBSERVED = "UNSATISFIED_OBSERVED"
UNKNOWN_OBSERVATION = "UNKNOWN_OBSERVATION"

EDGE_OR = "OR_PRODUCER"
EDGE_AND = "AND_REQUIREMENT"
EDGE_OBSERVED = "OBSERVED"
EDGE_SUPPORT = "SUPPORT"

MEMBERSHIP_DOMAIN_ONLY = "DOMAIN_ONLY"
MEMBERSHIP_TREE_NOT_EXECUTED = "TREE_NOT_EXECUTED"
MEMBERSHIP_TREE_EXECUTED = "TREE_EXECUTED"

BINDING_GROUNDED = "GROUNDED"
BINDING_PARTIAL = "PARTIAL"
BINDING_AMBIGUOUS = "AMBIGUOUS_BINDING"
BINDING_UNSATISFIABLE = "UNSATISFIABLE"
BINDING_UNCHANGED = "UNCHANGED"

NO_REQUIREMENT_GAP = "NO_REQUIREMENT_GAP"

BACKWARD_ROOT_GAPS = frozenset(
    {
        GAP_UNSATISFIED_REQUIREMENT,
        GAP_UNESTABLISHED_REQUIRED_STATE,
        GAP_MISSING_OBSERVATION,
    }
)

ObserveFn = Callable[[str], Tuple[bool, Any]]


@dataclass
class RequirementGraphLimits:
    max_depth: int = 6
    max_nodes: int = 150
    max_alternatives_per_requirement: int = 10


@dataclass
class RequirementGraphNode:
    node_id: str
    node_type: str
    label: str
    predicate: Optional[StatePredicate] = None
    observed_value: Any = None
    satisfaction_status: Optional[str] = None
    state_role: Optional[str] = None
    tick: Optional[int] = None
    behavior_schema: Optional[str] = None
    binding: Dict[str, str] = field(default_factory=dict)
    unbound_parameters: List[str] = field(default_factory=list)
    grounding_status: Optional[str] = None
    qualification: Optional[str] = None
    feasibility_status: Optional[str] = None
    binding_status: Optional[str] = None
    in_domain_catalogue: Optional[bool] = None
    in_current_tree: Optional[bool] = None
    executed_in_trace: Optional[bool] = None
    membership: Optional[str] = None
    contract_source: Optional[str] = None
    surviving_bindings: List[Dict[str, str]] = field(default_factory=list)
    linked_gap_ids: List[str] = field(default_factory=list)
    structural_unknown: List[str] = field(default_factory=list)
    evidence: Dict[str, Any] = field(default_factory=dict)
    truncated: bool = False
    actual_cause: str = ACTUAL_CAUSE_UNTESTED

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_id": self.node_id,
            "node_type": self.node_type,
            "label": self.label,
            "predicate": None if self.predicate is None else self.predicate.to_dict(),
            "observed_value": self.observed_value,
            "satisfaction_status": self.satisfaction_status,
            "state_role": self.state_role,
            "tick": self.tick,
            "behavior_schema": self.behavior_schema,
            "binding": dict(self.binding),
            "unbound_parameters": list(self.unbound_parameters),
            "grounding_status": self.grounding_status,
            "qualification": self.qualification,
            "feasibility_status": self.feasibility_status,
            "binding_status": self.binding_status,
            "in_domain_catalogue": self.in_domain_catalogue,
            "in_current_tree": self.in_current_tree,
            "executed_in_trace": self.executed_in_trace,
            "membership": self.membership,
            "contract_source": self.contract_source,
            "surviving_bindings": [dict(b) for b in self.surviving_bindings],
            "linked_gap_ids": list(self.linked_gap_ids),
            "structural_unknown": list(self.structural_unknown),
            "evidence": dict(self.evidence),
            "truncated": self.truncated,
            "actual_cause": ACTUAL_CAUSE_UNTESTED,
            "is_actual_cause": False,
        }


@dataclass
class RequirementGraphEdge:
    source: str
    target: str
    edge_type: str
    semantics: str
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "source": self.source,
            "target": self.target,
            "edge_type": self.edge_type,
            "semantics": self.semantics,
            "metadata": dict(self.metadata),
        }


def _membership(in_tree: bool, executed: bool) -> str:
    if executed:
        return MEMBERSHIP_TREE_EXECUTED
    if in_tree:
        return MEMBERSHIP_TREE_NOT_EXECUTED
    return MEMBERSHIP_DOMAIN_ONLY


def _placeholders(key: str) -> List[str]:
    _fun, args = parse_term(key)
    out: List[str] = []
    for arg in args:
        name = placeholder_name(arg)
        if name:
            out.append(name)
    if str(key).startswith("?") and not out:
        name = placeholder_name(key)
        if name:
            out.append(name)
    return out


def observed_unifications(
    pred: StatePredicate,
    snapshot: Mapping[str, Any],
    *,
    observe: ObserveFn,
) -> List[Dict[str, str]]:
    """Bindings from declared-requirement unification with observed keys only."""
    if "?" not in pred.key:
        return []
    hits: List[Dict[str, str]] = []
    seen = set()
    for key in snapshot:
        binding = unify_terms(pred.key, str(key))
        if binding is None:
            continue
        grounded_key = apply_binding_to_text(pred.key, binding)
        available, value = observe(grounded_key)
        grounded = StatePredicate(key=grounded_key, value=pred.value, negated=pred.negated)
        if predicate_holds(grounded, available, value) is not True:
            continue
        token = tuple(sorted(binding.items()))
        if token in seen:
            continue
        seen.add(token)
        hits.append(dict(binding))
    return hits


def intersect_requirement_bindings(
    constraints: Sequence[Tuple[StatePredicate, List[Dict[str, str]]]],
) -> Tuple[str, List[Dict[str, str]], Dict[str, List[str]]]:
    """Intersect per-parameter values from requirements that still contain placeholders.

    Empty candidate lists are skipped (no observed true grounding yet).
    Non-empty disjoint sets for the same parameter are UNSATISFIABLE.
    """
    param_values: Dict[str, Optional[Set[str]]] = {}
    nonempty = 0
    for pred, candidates in constraints:
        names = _placeholders(pred.key)
        if not names:
            continue
        if not candidates:
            continue
        nonempty += 1
        grouped: Dict[str, Set[str]] = defaultdict(set)
        for binding in candidates:
            for name, value in binding.items():
                grouped[name].add(str(value))
        for name, values in grouped.items():
            current = param_values.get(name)
            if current is None:
                param_values[name] = set(values)
            else:
                param_values[name] = current & values
    allowed = {k: sorted(v) for k, v in param_values.items() if v is not None}
    if any(v is not None and len(v) == 0 for v in param_values.values()):
        return BINDING_UNSATISFIABLE, [], allowed
    multi = [k for k, vals in allowed.items() if len(vals) > 1]
    unique = {k: vals[0] for k, vals in allowed.items() if len(vals) == 1}
    if multi:
        alternatives = _product_bindings(allowed)
        return BINDING_AMBIGUOUS, alternatives, allowed
    if unique:
        return BINDING_GROUNDED, [unique], allowed
    return BINDING_UNCHANGED, [], allowed


def _product_bindings(allowed: Mapping[str, Sequence[str]]) -> List[Dict[str, str]]:
    items = list(allowed.items())
    out: List[Dict[str, str]] = [{}]
    for name, values in items:
        nxt = []
        for base in out:
            for value in values:
                row = dict(base)
                row[name] = value
                nxt.append(row)
        out = nxt
    return out


def derive_bindings(
    entry: CatalogueEntry,
    seed: Mapping[str, str],
    snapshot: Mapping[str, Any],
    observe: ObserveFn,
) -> Tuple[str, List[Dict[str, str]], Dict[str, Any]]:
    """Extend Phase-7 bindings using declared requires only."""
    combined = dict(seed)
    grounded = ground_behavior(entry, combined)
    constraints: List[Tuple[StatePredicate, List[Dict[str, str]]]] = []
    details: List[Dict[str, Any]] = []
    for pred in grounded.requires:
        if "?" not in pred.key:
            continue
        hits = observed_unifications(pred, snapshot, observe=observe)
        constraints.append((pred, hits))
        details.append({"requirement": pred.key, "candidates": hits})
    status, alternatives, allowed = intersect_requirement_bindings(constraints)
    if status == BINDING_UNSATISFIABLE:
        return status, [], {"allowed": allowed, "constraints": details}
    if status == BINDING_UNCHANGED:
        return status, [combined], {"allowed": allowed, "constraints": details}
    merged: List[Dict[str, str]] = []
    seen = set()
    for extra in alternatives:
        row = dict(combined)
        conflict = False
        for name, value in extra.items():
            if name in row and row[name] != value:
                conflict = True
                break
            row[name] = value
        if conflict:
            continue
        token = tuple(sorted(row.items()))
        if token in seen:
            continue
        seen.add(token)
        merged.append(row)
    if not merged:
        return BINDING_UNSATISFIABLE, [], {"allowed": allowed, "constraints": details}
    if len(merged) > 1:
        return BINDING_AMBIGUOUS, merged, {"allowed": allowed, "constraints": details}
    return BINDING_GROUNDED, merged, {"allowed": allowed, "constraints": details}


@dataclass
class RequirementGraphForest:
    nodes: Dict[str, RequirementGraphNode] = field(default_factory=dict)
    edges: List[RequirementGraphEdge] = field(default_factory=list)
    root_ids: List[str] = field(default_factory=list)
    root_gaps: List[Dict[str, Any]] = field(default_factory=list)
    branch_descriptors: List[Dict[str, Any]] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)
    no_requirement_gap: bool = False
    truncated: bool = False
    note: str = (
        "Requirement Graph paths are hypotheses, not actual causes. "
        "Not consumed by HP."
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "nodes": [n.to_dict() for n in self.nodes.values()],
            "edges": [e.to_dict() for e in self.edges],
            "root_ids": list(self.root_ids),
            "root_gaps": list(self.root_gaps),
            "bindings": {
                n.node_id: dict(n.binding)
                for n in self.nodes.values()
                if n.node_type == NODE_BEHAVIOR
            },
            "statuses": {
                n.node_id: n.satisfaction_status or n.binding_status
                for n in self.nodes.values()
            },
            "branch_descriptors": list(self.branch_descriptors),
            "metrics": dict(self.metrics),
            "no_requirement_gap": self.no_requirement_gap,
            "truncated": self.truncated,
            "consumed_by_hp": False,
            "actual_cause": ACTUAL_CAUSE_UNTESTED,
            "note": self.note,
        }

    def to_dot(self) -> str:
        lines = ["digraph RequirementGraph {", "  rankdir=TB;"]
        for node in self.nodes.values():
            shape = "box" if node.node_type == NODE_BEHAVIOR else "ellipse"
            safe = node.label.replace('"', "'")
            lines.append(f'  "{node.node_id}" [shape={shape}, label="{safe}"];')
        for edge in self.edges:
            lines.append(
                f'  "{edge.source}" -> "{edge.target}" [label="{edge.semantics}"];'
            )
        lines.append("}")
        return "\n".join(lines) + "\n"

    def to_text(self) -> str:
        children: Dict[str, List[str]] = defaultdict(list)
        for edge in self.edges:
            children[edge.source].append(edge.target)
        lines: List[str] = []

        def walk(nid: str, indent: int, seen: Set[str]) -> None:
            node = self.nodes[nid]
            pad = "  " * indent
            extra = node.satisfaction_status or node.binding_status or node.node_type
            lines.append(f"{pad}{node.label} [{extra}]")
            if nid in seen:
                return
            seen.add(nid)
            for cid in children.get(nid, []):
                walk(cid, indent + 1, seen)

        for rid in self.root_ids:
            walk(rid, 0, set())
        return "\n".join(lines) + ("\n" if lines else "")


class RequirementGraphBuilder:
    """Backward AND/OR expansion from semantic gaps. Does not score causes."""

    def __init__(
        self,
        *,
        state_view: Optional[ExecutionStateView] = None,
        domain_catalogue: Optional[DomainBehaviorCatalogue] = None,
        ontology_provider: Optional[SemanticOntologyProvider] = None,
        qualifier: Optional[SemanticProducerQualifier] = None,
        variable_types: Optional[Mapping[str, str]] = None,
        absent_state_means: str = "UNAVAILABLE",
        causality_results: Optional[Sequence[Any]] = None,
        limits: Optional[RequirementGraphLimits] = None,
        tree_schema_ids: Optional[Sequence[str]] = None,
        executed_schema_ids: Optional[Sequence[str]] = None,
    ) -> None:
        self.view = state_view
        self.catalogue = domain_catalogue
        self.qualifier = qualifier or SemanticProducerQualifier(ontology_provider)
        self.variable_types = dict(variable_types or {})
        self.absent_state_means = absent_state_means
        self.causality_results = list(causality_results or [])
        self.limits = limits or RequirementGraphLimits()
        self.tree_schema_ids = set(tree_schema_ids or [])
        self.executed_schema_ids = set(executed_schema_ids or [])
        self._forest = RequirementGraphForest()
        self._seq = 0
        self._memo: Dict[Tuple[Any, ...], str] = {}
        self._stack: List[str] = []
        self._gaps: List[CausalGap] = []

    def build(self, analysis: CausalGapAnalysis) -> RequirementGraphForest:
        self._forest = RequirementGraphForest()
        self._seq = 0
        self._memo = {}
        self._stack = []
        self._gaps = list(analysis.gaps)
        pops = analysis.populations or {}
        self.tree_schema_ids |= set(pops.get("tree_schema_ids") or [])
        self.executed_schema_ids |= set(pops.get("executed_schema_ids") or [])
        backward = 0
        seen_outcome: Set[Tuple[Any, ...]] = set()
        for gap in analysis.gaps:
            if gap.gap_type in BACKWARD_ROOT_GAPS and gap.state_predicate is not None:
                pred = gap.state_predicate
                role = gap.semantic_role or (pred.metadata or {}).get("semantic_role")
                if role == ROLE_OUTCOME:
                    token = (pred.key, pred.value, pred.negated)
                    if token in seen_outcome:
                        self._forest.root_gaps.append(
                            {
                                "gap_id": gap.gap_id,
                                "gap_type": gap.gap_type,
                                "node_id": None,
                                "expansion": "outcome_deduplicated",
                                "semantic_role": ROLE_OUTCOME,
                            }
                        )
                        continue
                    seen_outcome.add(token)
                backward += 1
                node_id = self._expand_requirement(
                    pred,
                    gap.tick,
                    gap_candidates=gap.evidence.get("qualified_domain_producers"),
                    root_gap=gap,
                    depth=0,
                    search_producers=True,
                )
                if node_id and node_id not in self._forest.root_ids:
                    self._forest.root_ids.append(node_id)
                self._forest.root_gaps.append(
                    {
                        "gap_id": gap.gap_id,
                        "gap_type": gap.gap_type,
                        "node_id": node_id,
                        "expansion": "backward_outcome" if role == ROLE_OUTCOME else "backward",
                        "semantic_role": role,
                    }
                )
            elif gap.gap_type == GAP_EXPECTED_EFFECT_MISSING and gap.state_predicate is not None:
                node_id = self._effect_local_branch(gap)
                if node_id and node_id not in self._forest.root_ids:
                    self._forest.root_ids.append(node_id)
                self._forest.root_gaps.append(
                    {
                        "gap_id": gap.gap_id,
                        "gap_type": gap.gap_type,
                        "node_id": node_id,
                        "expansion": "local_effect",
                    }
                )
        self._forest.no_requirement_gap = backward == 0
        if backward == 0:
            self._forest.root_gaps.append({"gap_type": NO_REQUIREMENT_GAP, "expansion": "none"})
        self._finalize()
        return self._forest

    def expand_predicate(
        self,
        pred: StatePredicate,
        tick: Optional[int] = None,
        *,
        candidates: Optional[Sequence[SemanticProducerCandidate]] = None,
    ) -> RequirementGraphForest:
        self._forest = RequirementGraphForest()
        self._seq = 0
        self._memo = {}
        self._stack = []
        rows = None if candidates is None else [c.to_dict() for c in candidates]
        node_id = self._expand_requirement(
            pred, tick, gap_candidates=rows, root_gap=None, depth=0, search_producers=True
        )
        if node_id:
            self._forest.root_ids.append(node_id)
        self._forest.no_requirement_gap = False
        self._finalize()
        return self._forest

    def _observe(self, key: str, tick: Optional[int]) -> Tuple[bool, Any]:
        if self.view is None or tick is None:
            return False, None
        if self.view.exists(key, tick):
            return True, self.view.value(key, tick)
        if self.absent_state_means == ABSENT_MEANS_FALSE:
            return True, False
        return False, None

    def _observe_at(self, tick: Optional[int]) -> ObserveFn:
        def _fn(key: str) -> Tuple[bool, Any]:
            return self._observe(key, tick)

        return _fn

    def _role(self, key: str) -> str:
        return self.variable_types.get(key, "UNKNOWN")

    def _new_id(self, prefix: str) -> str:
        self._seq += 1
        return f"{prefix}{self._seq}"

    def _add(self, node: RequirementGraphNode) -> str:
        if len(self._forest.nodes) >= self.limits.max_nodes:
            trunc = RequirementGraphNode(
                node_id=self._new_id("t"),
                node_type=NODE_TRUNCATED,
                label=NODE_TRUNCATED,
                truncated=True,
                evidence={"reason": "max_nodes"},
            )
            self._forest.nodes[trunc.node_id] = trunc
            self._forest.truncated = True
            return trunc.node_id
        self._forest.nodes[node.node_id] = node
        return node.node_id

    def _edge(self, source: str, target: str, edge_type: str, semantics: str) -> None:
        self._forest.edges.append(
            RequirementGraphEdge(
                source=source, target=target, edge_type=edge_type, semantics=semantics
            )
        )

    def _satisfaction(self, pred: StatePredicate, tick: Optional[int]) -> Tuple[str, bool, Any]:
        available, value = self._observe(pred.key, tick)
        holds = predicate_holds(pred, available, value)
        if holds is True:
            return SATISFIED_OBSERVED, available, value
        if holds is None:
            return UNKNOWN_OBSERVATION, available, value
        return UNSATISFIED_OBSERVED, available, value

    def _expand_requirement(
        self,
        pred: StatePredicate,
        tick: Optional[int],
        *,
        gap_candidates: Optional[Sequence[Mapping[str, Any]]],
        root_gap: Optional[CausalGap],
        depth: int,
        search_producers: bool,
    ) -> str:
        memo_key = (pred.key, pred.value, pred.negated, tick, search_producers)
        if pred.key in self._stack:
            node = RequirementGraphNode(
                node_id=self._new_id("c"),
                node_type=NODE_CYCLE,
                label=f"CYCLE:{pred.key}",
                predicate=pred,
                tick=tick,
                evidence={"cycle_predicate": pred.key, "stack": list(self._stack)},
            )
            nid = self._add(node)
            return nid
        if memo_key in self._memo:
            return self._memo[memo_key]
        if depth > self.limits.max_depth:
            node = RequirementGraphNode(
                node_id=self._new_id("t"),
                node_type=NODE_TRUNCATED,
                label=NODE_TRUNCATED,
                predicate=pred,
                tick=tick,
                truncated=True,
                evidence={"reason": "max_depth"},
            )
            self._forest.truncated = True
            return self._add(node)

        status, available, value = self._satisfaction(pred, tick)
        role = self._role(pred.key)
        node = RequirementGraphNode(
            node_id=self._new_id("r"),
            node_type=NODE_REQUIREMENT,
            label=pred.key,
            predicate=pred,
            observed_value=value if available else None,
            satisfaction_status=status,
            state_role=role,
            tick=tick,
            linked_gap_ids=[] if root_gap is None else [root_gap.gap_id],
            evidence={"observed_available": available},
        )
        nid = self._add(node)
        self._memo[memo_key] = nid

        if status == SATISFIED_OBSERVED:
            obs = RequirementGraphNode(
                node_id=self._new_id("o"),
                node_type=NODE_OBSERVED_STATE,
                label=f"observed:{pred.key}",
                predicate=pred,
                observed_value=value,
                satisfaction_status=SATISFIED_OBSERVED,
                tick=tick,
            )
            oid = self._add(obs)
            self._edge(nid, oid, EDGE_OBSERVED, EDGE_OBSERVED)
            return nid

        if role == VARIABLE_ENVIRONMENTAL:
            env = RequirementGraphNode(
                node_id=self._new_id("e"),
                node_type=NODE_ENVIRONMENTAL,
                label=NODE_ENVIRONMENTAL,
                predicate=pred,
                satisfaction_status=status,
                state_role=role,
                tick=tick,
                evidence={"note": "no_automatic_controllable_producer_search"},
            )
            eid = self._add(env)
            self._edge(nid, eid, EDGE_SUPPORT, NODE_ENVIRONMENTAL)
            return nid

        if role == VARIABLE_DERIVED:
            der = RequirementGraphNode(
                node_id=self._new_id("d"),
                node_type=NODE_DERIVATION_UNKNOWN,
                label=NODE_DERIVATION_UNKNOWN,
                predicate=pred,
                satisfaction_status=status,
                state_role=role,
                tick=tick,
                evidence={"note": "no_derivation_provider"},
            )
            did = self._add(der)
            self._edge(nid, did, EDGE_SUPPORT, NODE_DERIVATION_UNKNOWN)
            return nid

        if not search_producers:
            return nid

        self._stack.append(pred.key)
        try:
            producers = self._producers_for(pred, tick, gap_candidates)
            producers = [p for p in producers if p.get("qualification") not in HARD_REJECT]
            if len(producers) > self.limits.max_alternatives_per_requirement:
                extra = producers[self.limits.max_alternatives_per_requirement :]
                producers = producers[: self.limits.max_alternatives_per_requirement]
                trunc = RequirementGraphNode(
                    node_id=self._new_id("t"),
                    node_type=NODE_TRUNCATED,
                    label=NODE_TRUNCATED,
                    truncated=True,
                    evidence={
                        "reason": "max_alternatives_per_requirement",
                        "omitted": [p.get("behavior_schema") for p in extra],
                    },
                )
                tid = self._add(trunc)
                self._edge(nid, tid, EDGE_OR, NODE_TRUNCATED)
                self._forest.truncated = True
            if not producers:
                dead = RequirementGraphNode(
                    node_id=self._new_id("x"),
                    node_type=NODE_DEAD_END,
                    label=NODE_DEAD_END,
                    predicate=pred,
                    tick=tick,
                    evidence={"note": "no_known_producer"},
                )
                did = self._add(dead)
                self._edge(nid, did, EDGE_OR, NODE_DEAD_END)
                return nid
            for rec in producers:
                bid = self._expand_behavior(rec, pred, tick, depth + 1)
                self._edge(nid, bid, EDGE_OR, EDGE_OR)
        finally:
            self._stack.pop()
        return nid

    def _producers_for(
        self,
        pred: StatePredicate,
        tick: Optional[int],
        gap_candidates: Optional[Sequence[Mapping[str, Any]]],
    ) -> List[Dict[str, Any]]:
        if gap_candidates:
            return [dict(row) for row in gap_candidates]
        if self.catalogue is None:
            return []
        observe = self._observe_at(tick)
        rows = self.qualifier.qualify_catalogue(
            self.catalogue.iter_behaviors(),
            pred,
            observe=observe,
            tree_schema_ids=sorted(self.tree_schema_ids),
            executed_schema_ids=sorted(self.executed_schema_ids),
        )
        return [r.to_dict() for r in rows]

    def _entry(self, schema: str) -> Optional[CatalogueEntry]:
        if self.catalogue is None:
            return None
        return self.catalogue.get_behavior(schema)

    def _expand_behavior(
        self,
        rec: Mapping[str, Any],
        required: StatePredicate,
        tick: Optional[int],
        depth: int,
    ) -> str:
        schema = str(rec.get("behavior_schema") or rec.get("schema_id") or "")
        seed = dict(rec.get("binding") or {})
        in_tree = bool(rec.get("in_current_tree"))
        executed = bool(rec.get("executed_in_trace"))
        entry = self._entry(schema)
        snapshot: Mapping[str, Any] = {}
        if self.view is not None and tick is not None:
            snapshot = self.view.snapshot(tick)
        observe = self._observe_at(tick)
        alternatives = [seed]
        bind_status = BINDING_UNCHANGED
        bind_evidence: Dict[str, Any] = {}
        if entry is not None:
            bind_status, alternatives, bind_evidence = derive_bindings(
                entry, seed, snapshot, observe
            )
        if not alternatives:
            alternatives = [seed]
        if bind_status == BINDING_AMBIGUOUS and len(alternatives) > self.limits.max_alternatives_per_requirement:
            kept = alternatives[: self.limits.max_alternatives_per_requirement]
            omitted = alternatives[self.limits.max_alternatives_per_requirement :]
            alternatives = kept
            bind_evidence = dict(bind_evidence)
            bind_evidence["omitted_bindings"] = omitted
            self._forest.truncated = True

        parent_id: Optional[str] = None
        if bind_status == BINDING_AMBIGUOUS and len(alternatives) > 1:
            parent = RequirementGraphNode(
                node_id=self._new_id("b"),
                node_type=NODE_BEHAVIOR,
                label=f"{schema}:AMBIGUOUS_BINDING",
                predicate=required,
                tick=tick,
                behavior_schema=schema,
                binding=dict(seed),
                unbound_parameters=list(rec.get("unbound_parameters") or []),
                grounding_status=rec.get("grounding_status"),
                qualification=rec.get("qualification"),
                feasibility_status=rec.get("feasibility_status"),
                binding_status=BINDING_AMBIGUOUS,
                in_domain_catalogue=bool(rec.get("in_domain_catalogue", True)),
                in_current_tree=in_tree,
                executed_in_trace=executed,
                membership=_membership(in_tree, executed),
                contract_source=str((entry.source if entry is not None else rec.get("contract_source")) or ""),
                surviving_bindings=[dict(b) for b in alternatives],
                linked_gap_ids=self._linked_gaps(schema, rec),
                structural_unknown=self._structural_unknown(schema),
                evidence={"phase7": dict(rec), "binding_derivation": bind_evidence},
            )
            parent_id = self._add(parent)

        last_id = parent_id
        for binding in alternatives:
            per_status = bind_status
            if bind_status == BINDING_AMBIGUOUS:
                per_status = BINDING_GROUNDED
            node_id = self._behavior_instance(
                rec, required, tick, depth, entry, binding, per_status, bind_evidence
            )
            last_id = node_id if last_id is None else last_id
            if parent_id is not None:
                self._edge(parent_id, node_id, EDGE_OR, BINDING_AMBIGUOUS)
        return parent_id or last_id or self._new_id("b")

    def _behavior_instance(
        self,
        rec: Mapping[str, Any],
        required: StatePredicate,
        tick: Optional[int],
        depth: int,
        entry: Optional[CatalogueEntry],
        binding: Mapping[str, str],
        bind_status: str,
        bind_evidence: Mapping[str, Any],
    ) -> str:
        schema = str(rec.get("behavior_schema") or "")
        in_tree = bool(rec.get("in_current_tree"))
        executed = bool(rec.get("executed_in_trace"))
        names = list((entry.parameter_schema if entry is not None else rec.get("unbound_parameters")) or [])
        if entry is not None:
            names = list(entry.parameter_schema)
        unbound = [n for n in names if n not in binding]
        ground = rec.get("grounding_status")
        if entry is not None:
            raw = grounding_status(entry, binding)
            ground = "FULLY_GROUNDED" if raw == "GROUNDED" else raw
        instance_status = bind_status
        if bind_status == BINDING_UNCHANGED:
            instance_status = BINDING_GROUNDED if not unbound else BINDING_PARTIAL
        if bind_status == BINDING_GROUNDED and unbound:
            instance_status = BINDING_PARTIAL
        node = RequirementGraphNode(
            node_id=self._new_id("b"),
            node_type=NODE_BEHAVIOR,
            label=f"{schema}{binding}",
            predicate=required,
            tick=tick,
            behavior_schema=schema,
            binding=dict(binding),
            unbound_parameters=unbound,
            grounding_status=ground,
            qualification=rec.get("qualification"),
            feasibility_status=rec.get("feasibility_status"),
            binding_status=instance_status,
            in_domain_catalogue=bool(rec.get("in_domain_catalogue", True)),
            in_current_tree=in_tree,
            executed_in_trace=executed,
            membership=_membership(in_tree, executed),
            contract_source=str((entry.source if entry is not None else "") or ""),
            surviving_bindings=[dict(binding)],
            linked_gap_ids=self._linked_gaps(schema, rec),
            structural_unknown=self._structural_unknown(schema),
            evidence={
                "phase7_qualification": rec.get("qualification"),
                "binding_derivation": dict(bind_evidence),
                "note": "hypothesis_not_actual_cause",
            },
        )
        nid = self._add(node)
        if instance_status == BINDING_UNSATISFIABLE:
            dead = RequirementGraphNode(
                node_id=self._new_id("x"),
                node_type=NODE_DEAD_END,
                label="UNSATISFIABLE",
                tick=tick,
                evidence={"binding_status": BINDING_UNSATISFIABLE, "note": "not_causally_irrelevant"},
            )
            did = self._add(dead)
            self._edge(nid, did, EDGE_AND, BINDING_UNSATISFIABLE)
            return nid
        if entry is None:
            return nid
        grounded = ground_behavior(entry, binding)
        for pred in grounded.requires:
            if "?" in pred.key:
                unresolved = RequirementGraphNode(
                    node_id=self._new_id("u"),
                    node_type=NODE_UNRESOLVED_PARAMETER,
                    label=f"unbound:{pred.key}",
                    predicate=pred,
                    tick=tick,
                    unbound_parameters=_placeholders(pred.key),
                    evidence={"behavior_schema": schema},
                )
                uid = self._add(unresolved)
                self._edge(nid, uid, EDGE_AND, NODE_UNRESOLVED_PARAMETER)
                continue
            child = self._expand_requirement(
                pred,
                tick,
                gap_candidates=None,
                root_gap=None,
                depth=depth + 1,
                search_producers=True,
            )
            self._edge(nid, child, EDGE_AND, EDGE_AND)
        return nid

    def _linked_gaps(self, schema: str, rec: Mapping[str, Any]) -> List[str]:
        out: List[str] = []
        for gap in self._gaps:
            if gap.gap_type not in {GAP_EXPECTED_EFFECT_MISSING, GAP_PRODUCER_GROUNDING_MISMATCH}:
                continue
            producer = gap.producer_behavior or ""
            if producer == schema or schema in producer or producer.endswith(schema):
                out.append(gap.gap_id)
                continue
            qp = (gap.evidence or {}).get("qualified_producer") or {}
            if qp.get("behavior_schema") == schema:
                out.append(gap.gap_id)
        return out

    def _structural_unknown(self, schema: str) -> List[str]:
        names: List[str] = []
        for result in self.causality_results:
            if getattr(result, "intervention_taxonomy", None) != TAXONOMY_COUNTERFACTUAL_UNKNOWN:
                continue
            name = getattr(result, "node_name", None)
            if name and (name == schema or schema in str(name)):
                names.append(str(name))
        return names

    def _effect_local_branch(self, gap: CausalGap) -> str:
        pred = gap.state_predicate
        assert pred is not None
        req = RequirementGraphNode(
            node_id=self._new_id("r"),
            node_type=NODE_REQUIREMENT,
            label=pred.key,
            predicate=pred,
            observed_value=gap.observed,
            satisfaction_status=UNSATISFIED_OBSERVED,
            state_role=gap.state_role,
            tick=gap.tick,
            linked_gap_ids=[gap.gap_id],
            evidence={
                "expansion": "local_effect",
                "note": "no_alternate_producer_search",
                "gap_status": gap.status,
            },
        )
        rid = self._add(req)
        qp = (gap.evidence or {}).get("qualified_producer") or {}
        schema = str(qp.get("behavior_schema") or gap.producer_behavior or "")
        beh = RequirementGraphNode(
            node_id=self._new_id("b"),
            node_type=NODE_BEHAVIOR,
            label=f"{schema}:effect_gap",
            predicate=pred,
            tick=gap.tick,
            behavior_schema=schema,
            binding=dict(qp.get("binding") or {}),
            unbound_parameters=list(qp.get("unbound_parameters") or []),
            grounding_status=qp.get("grounding_status"),
            qualification=qp.get("qualification"),
            feasibility_status=qp.get("feasibility_status"),
            in_current_tree=True,
            executed_in_trace=True,
            membership=MEMBERSHIP_TREE_EXECUTED,
            linked_gap_ids=[gap.gap_id],
            evidence={"phase7": qp, "note": "EXPECTED_EFFECT_MISSING_link"},
        )
        bid = self._add(beh)
        self._edge(rid, bid, EDGE_SUPPORT, GAP_EXPECTED_EFFECT_MISSING)
        return rid

    def _children(self) -> Dict[str, List[str]]:
        out: Dict[str, List[str]] = defaultdict(list)
        for edge in self._forest.edges:
            out[edge.source].append(edge.target)
        return out

    def _finalize(self) -> None:
        children = self._children()
        self._forest.branch_descriptors = []
        for rid in self._forest.root_ids:
            root = self._forest.nodes.get(rid)
            if root is None or root.node_type != NODE_REQUIREMENT:
                continue
            for cid in children.get(rid, []):
                child = self._forest.nodes.get(cid)
                if child is None or child.node_type != NODE_BEHAVIOR:
                    continue
                self._forest.branch_descriptors.append(
                    self._branch_metrics(cid, children, root_id=rid)
                )
        self._forest.metrics = self._metrics(children)

    def _branch_metrics(self, start: str, children: Mapping[str, Sequence[str]], root_id: str) -> Dict[str, Any]:
        req_total = req_sat = req_bad = req_unk = 0
        depth = 0
        off_tree = 0
        tree_unexec = 0
        executed = 0
        unbound = 0
        ambiguous = 0
        cycles = 0
        dead = 0
        seen: Set[str] = set()

        def walk(nid: str, d: int) -> None:
            nonlocal req_total, req_sat, req_bad, req_unk, depth, off_tree, tree_unexec
            nonlocal executed, unbound, ambiguous, cycles, dead
            if nid in seen:
                return
            seen.add(nid)
            node = self._forest.nodes[nid]
            depth = max(depth, d)
            if node.node_type == NODE_REQUIREMENT:
                req_total += 1
                if node.satisfaction_status == SATISFIED_OBSERVED:
                    req_sat += 1
                elif node.satisfaction_status == UNKNOWN_OBSERVATION:
                    req_unk += 1
                elif node.satisfaction_status == UNSATISFIED_OBSERVED:
                    req_bad += 1
            if node.node_type == NODE_BEHAVIOR:
                unbound += len(node.unbound_parameters)
                if node.binding_status == BINDING_AMBIGUOUS:
                    ambiguous += 1
                if node.membership == MEMBERSHIP_DOMAIN_ONLY:
                    off_tree += 1
                elif node.membership == MEMBERSHIP_TREE_NOT_EXECUTED:
                    tree_unexec += 1
                elif node.membership == MEMBERSHIP_TREE_EXECUTED:
                    executed += 1
            if node.node_type == NODE_CYCLE:
                cycles += 1
            if node.node_type == NODE_DEAD_END:
                dead += 1
            for cid in children.get(nid, []):
                walk(cid, d + 1)

        walk(start, 0)
        node = self._forest.nodes[start]
        return {
            "root_requirement": root_id,
            "behavior_schema": node.behavior_schema,
            "behavior_node": start,
            "binding": dict(node.binding),
            "binding_status": node.binding_status,
            "membership": node.membership,
            "qualification": node.qualification,
            "requirements_total": req_total,
            "requirements_observed_satisfied": req_sat,
            "requirements_unsatisfied": req_bad,
            "requirements_unknown": req_unk,
            "additional_behavior_depth": depth,
            "off_tree_behavior_count": off_tree,
            "in_tree_unexecuted_count": tree_unexec,
            "executed_behavior_count": executed,
            "unbound_parameter_count": unbound,
            "ambiguous_binding_count": ambiguous,
            "cycle_count": cycles,
            "dead_end_count": dead,
        }

    def _metrics(self, children: Mapping[str, Sequence[str]]) -> Dict[str, Any]:
        nodes = list(self._forest.nodes.values())
        req = [n for n in nodes if n.node_type == NODE_REQUIREMENT]
        beh = [n for n in nodes if n.node_type == NODE_BEHAVIOR]
        depths: List[int] = []

        def depth_of(nid: str, seen: Set[str]) -> int:
            kids = [c for c in children.get(nid, []) if c not in seen]
            if not kids:
                return 0
            return 1 + max(depth_of(c, seen | {c}) for c in kids)

        for rid in self._forest.root_ids:
            depths.append(depth_of(rid, {rid}))
        branching = [len(children.get(n.node_id, [])) for n in req]
        return {
            "graph_count": max(1, len(self._forest.root_ids)),
            "node_count": len(nodes),
            "edge_count": len(self._forest.edges),
            "requirement_nodes": len(req),
            "behavior_nodes": len(beh),
            "satisfied_leaf_count": sum(
                1 for n in nodes if n.node_type == NODE_OBSERVED_STATE
            ),
            "unknown_leaf_count": sum(
                1
                for n in req
                if n.satisfaction_status == UNKNOWN_OBSERVATION
                and not children.get(n.node_id)
            ),
            "environmental_leaf_count": sum(1 for n in nodes if n.node_type == NODE_ENVIRONMENTAL),
            "dead_end_count": sum(1 for n in nodes if n.node_type == NODE_DEAD_END),
            "cycle_count": sum(1 for n in nodes if n.node_type == NODE_CYCLE),
            "truncated_count": sum(1 for n in nodes if n.node_type == NODE_TRUNCATED),
            "max_depth": max(depths) if depths else 0,
            "average_branching": (sum(branching) / len(branching)) if branching else 0.0,
            "fully_grounded_behavior_nodes": sum(
                1 for n in beh if n.grounding_status == GROUNDING_FULLY_GROUNDED
            ),
            "partial_grounded_behavior_nodes": sum(
                1 for n in beh if n.grounding_status == "PARTIALLY_GROUNDED"
            ),
            "ambiguous_groundings": sum(1 for n in beh if n.binding_status == BINDING_AMBIGUOUS),
            "unresolved_parameter_nodes": sum(
                1 for n in nodes if n.node_type == NODE_UNRESOLVED_PARAMETER
            ),
            "no_requirement_gap": self._forest.no_requirement_gap,
        }
