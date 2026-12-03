"""Guard / structural-constraint justification (Prompt-7).

Pure generic helpers: does a Condition N that fails and blocks Sequence
siblings impose a constraint that complete ordinary semantics justify?

No RemoveNode. No reference-tree comparison. Adapter-independent core.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from btrace.shared.behavior_contract import (
    SOURCE_ADAPTER,
    SOURCE_DECLARED,
    SOURCE_DECLARED_DOMAIN_MODEL,
    SOURCE_INFERRED,
    SOURCE_UNKNOWN,
    BehaviorContract,
)
from btrace.shared.causal_gap import (
    GAP_PRODUCER_NOT_EXECUTED,
    GAP_UNESTABLISHED_REQUIRED_STATE,
    GAP_UNSATISFIED_REQUIREMENT,
    CausalGap,
    CausalGapAnalysis,
)
from btrace.shared.data_types import FailureNode, TickRecord
from btrace.shared.requirement_graph import (
    EDGE_AND,
    EDGE_OR,
    MEMBERSHIP_TREE_NOT_EXECUTED,
    NODE_BEHAVIOR,
    RequirementGraphForest,
)
from btrace.shared.status_lookup import COMPOSITE_NODE_TYPES

JUSTIFIED_BY_CONTRACT = "JUSTIFIED_BY_CONTRACT"
JUSTIFIED_BY_REQUIREMENT_GRAPH = "JUSTIFIED_BY_REQUIREMENT_GRAPH"
NOT_JUSTIFIED_BY_AVAILABLE_COMPLETE_SEMANTICS = (
    "NOT_JUSTIFIED_BY_AVAILABLE_COMPLETE_SEMANTICS"
)
UNKNOWN_SEMANTIC_JUSTIFICATION = "UNKNOWN_SEMANTIC_JUSTIFICATION"

# Declared catalogue / domain contracts are treated as complete for requires[].
# Adapter is complete only when metadata explicitly marks completeness.
# Inferred / unknown → cannot prove unjustified from absence.
_DECLARED_COMPLETE_SOURCES = frozenset(
    {SOURCE_DECLARED, SOURCE_DECLARED_DOMAIN_MODEL}
)

_CONDITION_TYPES = frozenset({"Condition", "condition", "Precondition", "Guard"})


def is_condition_node(node: FailureNode) -> bool:
    return str(node.node_type or "") in _CONDITION_TYPES


def is_forbidden_structural_target(node: FailureNode) -> bool:
    """Prompt-7: never target root / composites / actions / decorators."""
    if node.parent_name is None and (node.depth or 0) == 0:
        return True
    nt = str(node.node_type or "")
    if nt in COMPOSITE_NODE_TYPES:
        return True
    if nt in {"Action", "action", "Decorator", "decorator"}:
        return True
    if not is_condition_node(node):
        return True
    return False


def contract_is_complete_for_requires(contract: BehaviorContract) -> bool:
    """Whether absence of p from requires[] is strong evidence."""
    src = str(contract.source or SOURCE_UNKNOWN)
    if src in _DECLARED_COMPLETE_SOURCES:
        return True
    if src == SOURCE_ADAPTER:
        meta = contract.metadata or {}
        return bool(
            meta.get("contract_complete")
            or meta.get("requires_complete")
            or meta.get("complete")
        )
    if src in {SOURCE_INFERRED, SOURCE_UNKNOWN}:
        return False
    return False


def extract_guard_predicate(node: FailureNode) -> Optional[str]:
    reads = list(node.blackboard_reads or [])
    if reads:
        return str(reads[0])
    name = str(node.node_name or "")
    m = re.search(r"(?:precondition|condition|target):\s*(.+)$", name, re.I)
    if m:
        return m.group(1).strip()
    m = re.search(r"([A-Za-z_][A-Za-z0-9_]*\([^)]*\))", name)
    if m:
        return m.group(1)
    return None


def _children_of(
    structure_map: Mapping[str, FailureNode], parent_name: str
) -> List[FailureNode]:
    kids = [
        n
        for n in structure_map.values()
        if n.parent_name == parent_name
    ]
    kids.sort(key=lambda n: (n.child_index if n.child_index is not None else 0, n.node_name))
    return kids


def later_sequence_siblings(
    structure_map: Mapping[str, FailureNode], blocker: FailureNode
) -> List[FailureNode]:
    if not blocker.parent_name:
        return []
    if str(blocker.parent_type or "") not in {"Sequence", "sequence"}:
        return []
    idx = blocker.child_index if blocker.child_index is not None else -1
    return [
        n
        for n in _children_of(structure_map, blocker.parent_name)
        if (n.child_index if n.child_index is not None else -1) > idx
    ]


def action_descendants(
    structure_map: Mapping[str, FailureNode], root: FailureNode
) -> List[FailureNode]:
    """Actions at or under ``root`` (by parent-name descent)."""
    out: List[FailureNode] = []
    if str(root.node_type or "") in {"Action", "action"}:
        out.append(root)
    stack = [root.node_name]
    seen: Set[str] = set()
    while stack:
        parent = stack.pop()
        if parent in seen:
            continue
        seen.add(parent)
        for child in _children_of(structure_map, parent):
            if str(child.node_type or "") in {"Action", "action"}:
                out.append(child)
            if str(child.node_type or "") in COMPOSITE_NODE_TYPES or str(
                child.node_type or ""
            ) in {"Action", "action", "Condition", "condition"}:
                stack.append(child.node_name)
    # stable unique by node_name
    uniq: Dict[str, FailureNode] = {}
    for a in out:
        uniq[a.node_name] = a
    return list(uniq.values())


def node_failed(tick_records: Sequence[TickRecord], node_name: str) -> bool:
    for rec in tick_records:
        for ev in rec.node_events:
            if ev.node_name == node_name and ev.status == "FAILURE":
                return True
    return False


def node_reached_execution(
    tick_records: Sequence[TickRecord], node_name: str
) -> bool:
    for rec in tick_records:
        for ev in rec.node_events:
            if ev.node_name == node_name and ev.status in {
                "RUNNING",
                "SUCCESS",
                "FAILURE",
            }:
                return True
    return False


@dataclass
class GuardJustificationResult:
    status: str
    predicate: str
    blocker: str
    blocked_actions: List[str] = field(default_factory=list)
    contract_evidence: List[Dict[str, Any]] = field(default_factory=list)
    requirement_graph_hit: bool = False
    limitations: List[str] = field(default_factory=list)
    completeness: str = "UNKNOWN"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "status": self.status,
            "predicate": self.predicate,
            "blocker": self.blocker,
            "blocked_actions": list(self.blocked_actions),
            "contract_evidence": list(self.contract_evidence),
            "requirement_graph_hit": self.requirement_graph_hit,
            "limitations": list(self.limitations),
            "completeness": self.completeness,
        }


@dataclass
class StructuralBlockerCandidate:
    blocker: FailureNode
    predicate: str
    blocked_siblings: List[FailureNode]
    blocked_actions: List[FailureNode]
    relevance: Dict[str, Any]
    justification: GuardJustificationResult

    def identity_key(self) -> Tuple[str, str, str]:
        primary = self.blocked_actions[0].node_name if self.blocked_actions else ""
        return (self.blocker.node_name, self.predicate, primary)


class GuardJustificationEvaluator:
    """Evaluate whether guard predicate p is required by governed actions."""

    def __init__(
        self,
        *,
        contracts: Sequence[BehaviorContract],
        structure_map: Mapping[str, FailureNode],
        forest: Optional[RequirementGraphForest] = None,
    ) -> None:
        self.contracts = list(contracts)
        self.structure_map = dict(structure_map)
        self.forest = forest

    def _contract_for(self, action: FailureNode) -> Optional[BehaviorContract]:
        name = action.node_name
        for c in self.contracts:
            if c.behavior_id == name:
                return c
        # schema fallback: action: schema(...)
        m = re.match(r"action:\s*([A-Za-z0-9_]+)\(", name)
        schema = m.group(1) if m else None
        if schema:
            for c in self.contracts:
                if c.behavior_id == schema or schema in str(c.behavior_id):
                    return c
                if (c.metadata or {}).get("schema_id") == schema:
                    return c
        return None

    def _requires_keys(self, contract: BehaviorContract) -> Set[str]:
        return {str(p.key) for p in (contract.requires or []) if p.key}

    def _rg_predicates_for_behavior(self, action_name: str, schema: Optional[str]) -> Set[str]:
        if self.forest is None:
            return set()
        keys: Set[str] = set()
        behavior_ids: List[str] = []
        for node in self.forest.nodes.values():
            if node.node_type != NODE_BEHAVIOR:
                continue
            label = str(node.label or "")
            schema_id = node.behavior_schema
            if action_name == label or action_name in label:
                behavior_ids.append(node.node_id)
            elif schema and (schema_id == schema or schema in label):
                behavior_ids.append(node.node_id)
        # BFS: AND requirements of the behavior, and AND requirements of OR-producers
        # that establish those requirements (indirect p → B → r → A).
        stack = list(behavior_ids)
        seen_nodes: Set[str] = set()
        while stack:
            nid = stack.pop()
            if nid in seen_nodes:
                continue
            seen_nodes.add(nid)
            for edge in self.forest.edges:
                if edge.source != nid:
                    continue
                tgt = self.forest.nodes.get(edge.target)
                if tgt is None:
                    continue
                if edge.edge_type == EDGE_AND:
                    if tgt.predicate is not None and tgt.predicate.key:
                        keys.add(str(tgt.predicate.key))
                    stack.append(edge.target)
                elif edge.edge_type == EDGE_OR:
                    stack.append(edge.target)
        return keys

    def evaluate(
        self,
        *,
        blocker: FailureNode,
        predicate: str,
        blocked_actions: Sequence[FailureNode],
    ) -> GuardJustificationResult:
        if not blocked_actions:
            return GuardJustificationResult(
                status=UNKNOWN_SEMANTIC_JUSTIFICATION,
                predicate=predicate,
                blocker=blocker.node_name,
                limitations=["no_blocked_actions"],
            )

        evidence: List[Dict[str, Any]] = []
        saw_complete_absent = False
        saw_incomplete = False
        saw_justified_contract = False
        saw_rg = False

        for action in blocked_actions:
            contract = self._contract_for(action)
            schema_m = re.match(r"action:\s*([A-Za-z0-9_]+)\(", action.node_name)
            schema = schema_m.group(1) if schema_m else None
            row: Dict[str, Any] = {
                "action": action.node_name,
                "schema": schema,
                "contract_found": contract is not None,
            }
            if contract is None:
                saw_incomplete = True
                row["completeness"] = "NO_CONTRACT"
                evidence.append(row)
                continue
            complete = contract_is_complete_for_requires(contract)
            row["source"] = contract.source
            row["completeness"] = "COMPLETE" if complete else "INCOMPLETE"
            reqs = self._requires_keys(contract)
            row["requires"] = sorted(reqs)
            row["predicate_in_requires"] = predicate in reqs
            if complete and predicate in reqs:
                saw_justified_contract = True
            elif complete and predicate not in reqs:
                saw_complete_absent = True
            else:
                saw_incomplete = True
            rg_keys = self._rg_predicates_for_behavior(action.node_name, schema)
            row["rg_and_predicates"] = sorted(rg_keys)
            if predicate in rg_keys:
                saw_rg = True
                row["predicate_in_requirement_graph"] = True
            evidence.append(row)

        limitations: List[str] = []
        if saw_justified_contract:
            return GuardJustificationResult(
                status=JUSTIFIED_BY_CONTRACT,
                predicate=predicate,
                blocker=blocker.node_name,
                blocked_actions=[a.node_name for a in blocked_actions],
                contract_evidence=evidence,
                requirement_graph_hit=saw_rg,
                completeness="COMPLETE",
            )
        if saw_rg:
            return GuardJustificationResult(
                status=JUSTIFIED_BY_REQUIREMENT_GRAPH,
                predicate=predicate,
                blocker=blocker.node_name,
                blocked_actions=[a.node_name for a in blocked_actions],
                contract_evidence=evidence,
                requirement_graph_hit=True,
                completeness="COMPLETE" if saw_complete_absent else "MIXED",
            )
        if saw_complete_absent and not saw_incomplete:
            return GuardJustificationResult(
                status=NOT_JUSTIFIED_BY_AVAILABLE_COMPLETE_SEMANTICS,
                predicate=predicate,
                blocker=blocker.node_name,
                blocked_actions=[a.node_name for a in blocked_actions],
                contract_evidence=evidence,
                requirement_graph_hit=False,
                completeness="COMPLETE",
            )
        if saw_complete_absent and saw_incomplete:
            # Strong complete mismatch on at least one governed action, but
            # other actions lack complete contracts — still allow unjustified
            # if the causally relevant primary action was complete-absent.
            limitations.append("some_blocked_actions_incomplete_contract")
            return GuardJustificationResult(
                status=NOT_JUSTIFIED_BY_AVAILABLE_COMPLETE_SEMANTICS,
                predicate=predicate,
                blocker=blocker.node_name,
                blocked_actions=[a.node_name for a in blocked_actions],
                contract_evidence=evidence,
                requirement_graph_hit=False,
                limitations=limitations,
                completeness="MIXED",
            )
        limitations.append("NOT_KNOWN_DUE_TO_INCOMPLETE_SEMANTICS")
        return GuardJustificationResult(
            status=UNKNOWN_SEMANTIC_JUSTIFICATION,
            predicate=predicate,
            blocker=blocker.node_name,
            blocked_actions=[a.node_name for a in blocked_actions],
            contract_evidence=evidence,
            limitations=limitations,
            completeness="INCOMPLETE",
        )


def blocked_path_causally_relevant(
    *,
    blocked_actions: Sequence[FailureNode],
    analysis: CausalGapAnalysis,
    forest: Optional[RequirementGraphForest],
    tick_records: Sequence[TickRecord],
) -> Dict[str, Any]:
    """Link blocked actions to current failure via gaps / requirement graph."""
    names = {a.node_name for a in blocked_actions}
    schemas: Set[str] = set()
    for a in blocked_actions:
        m = re.match(r"action:\s*([A-Za-z0-9_]+)\(", a.node_name)
        if m:
            schemas.add(m.group(1))

    gap_hits: List[str] = []
    for gap in analysis.gaps:
        prod = gap.producer_behavior
        if not prod:
            continue
        if gap.gap_type not in {
            GAP_PRODUCER_NOT_EXECUTED,
            GAP_UNSATISFIED_REQUIREMENT,
            GAP_UNESTABLISHED_REQUIRED_STATE,
        }:
            # producer_not_executed is primary; also allow if producer named in gap
            if gap.gap_type != GAP_PRODUCER_NOT_EXECUTED:
                continue
        if prod in names or any(s in str(prod) for s in schemas):
            if gap.gap_type == GAP_PRODUCER_NOT_EXECUTED or prod in names:
                gap_hits.append(gap.gap_id)

    # Also: producer_not_executed explicitly
    for gap in analysis.gaps:
        if gap.gap_type != GAP_PRODUCER_NOT_EXECUTED:
            continue
        prod = str(gap.producer_behavior or "")
        if prod in names or any(prod == s or s in prod for s in schemas):
            if gap.gap_id not in gap_hits:
                gap_hits.append(gap.gap_id)

    rg_hits: List[str] = []
    if forest is not None:
        for node in forest.nodes.values():
            if node.node_type != NODE_BEHAVIOR:
                continue
            if node.membership != MEMBERSHIP_TREE_NOT_EXECUTED:
                continue
            label = str(node.label or "")
            schema = node.behavior_schema
            if any(n in label or label in n for n in names):
                rg_hits.append(node.node_id)
            elif schema and schema in schemas:
                rg_hits.append(node.node_id)

    never_reached = [
        a.node_name
        for a in blocked_actions
        if not node_reached_execution(tick_records, a.node_name)
    ]

    # Relevance requires gap or requirement-graph linkage to blocked actions —
    # not merely "some other gap exists while a sibling was skipped".
    relevant = bool(gap_hits) or bool(rg_hits)
    return {
        "relevant": relevant,
        "gap_ids": gap_hits,
        "rg_behavior_nodes": rg_hits,
        "never_reached_actions": never_reached,
    }


def find_unexpected_structure_candidates(
    *,
    tick_records: Sequence[TickRecord],
    structure_map: Mapping[str, FailureNode],
    contracts: Sequence[BehaviorContract],
    analysis: CausalGapAnalysis,
    forest: Optional[RequirementGraphForest],
) -> List[StructuralBlockerCandidate]:
    """Enumerate Condition blockers meeting Prompt-7 evidence rules."""
    evaluator = GuardJustificationEvaluator(
        contracts=contracts, structure_map=structure_map, forest=forest
    )
    out: List[StructuralBlockerCandidate] = []
    seen: Set[Tuple[str, str, str]] = set()

    for node in structure_map.values():
        if is_forbidden_structural_target(node):
            continue
        if not is_condition_node(node):
            continue
        if not node_failed(tick_records, node.node_name):
            continue
        if str(node.parent_type or "") not in {"Sequence", "sequence"}:
            continue
        predicate = extract_guard_predicate(node)
        if not predicate:
            continue
        siblings = later_sequence_siblings(structure_map, node)
        if not siblings:
            continue
        actions: List[FailureNode] = []
        for sib in siblings:
            actions.extend(action_descendants(structure_map, sib))
        if not actions:
            continue
        # Control-flow blockage: at least one governed action never executed
        if not any(
            not node_reached_execution(tick_records, a.node_name) for a in actions
        ):
            # If all reached, Sequence did not block — skip
            continue
        relevance = blocked_path_causally_relevant(
            blocked_actions=actions,
            analysis=analysis,
            forest=forest,
            tick_records=tick_records,
        )
        if not relevance.get("relevant"):
            continue
        just = evaluator.evaluate(
            blocker=node, predicate=predicate, blocked_actions=actions
        )
        if just.status != NOT_JUSTIFIED_BY_AVAILABLE_COMPLETE_SEMANTICS:
            continue
        cand = StructuralBlockerCandidate(
            blocker=node,
            predicate=predicate,
            blocked_siblings=siblings,
            blocked_actions=actions,
            relevance=relevance,
            justification=just,
        )
        key = cand.identity_key()
        if key in seen:
            continue
        seen.add(key)
        out.append(cand)
    return out
