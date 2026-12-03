"""Grounded Sequence sibling reorder plans for ORDER/REACHABILITY executable replay.

Tests a specific producer-before-consumer or enable-participation relation.
Does not search permutations or relocate subtrees arbitrarily.
"""

from __future__ import annotations

import copy
from typing import Any, Dict, Mapping, Optional, Tuple

from btrace.shared.data_types import FailureNode
from btrace.shared.executable_replay import ReplayIntervention
from btrace.shared.semantic_fault import HYP_ORDER, HYP_REACH
from btrace.integrations.kios.naming import parse_kios_name
from btrace.shared.structural_tree_ops import (
    TreeNode,
    clone_tree,
    ensure_sequence_child_before,
    find_exact_name,
    parent_of,
    walk,
)

META_EXECUTABLE_SEQUENCE_REORDER = "executable_sequence_reorder"
META_SEQUENCE_PARENT = "sequence_parent_name"
META_MOVE_BEHAVIOR = "move_behavior"
META_BEFORE_BEHAVIOR = "before_behavior"
META_INTERVENTION_SEMANTICS = "intervention_semantics"


def _direct_child_index(parent: TreeNode, child_name: str) -> Optional[int]:
    for idx, child in enumerate(parent.get("children") or []):
        if isinstance(child, Mapping) and str(child.get("name", "")) == str(child_name):
            return idx
    return None


def _behavior_signature(name: str) -> Optional[str]:
    parsed = parse_kios_name(str(name))
    if parsed is not None:
        return parsed.signature
    text = str(name)
    if "(" not in text:
        return None
    body = text.split(":", 1)[-1].strip()
    return body if "(" in body else None


def _resolve_direct_child_name(parent: TreeNode, behavior_ref: str) -> Optional[str]:
    """Resolve a sequence direct child by exact name or shared behavior signature."""
    if _direct_child_index(parent, str(behavior_ref)) is not None:
        return str(behavior_ref)
    sig = _behavior_signature(behavior_ref)
    if not sig:
        return None
    for child in parent.get("children") or []:
        if not isinstance(child, Mapping):
            continue
        cname = str(child.get("name", ""))
        if cname == str(behavior_ref):
            return cname
        if _behavior_signature(cname) == sig:
            return cname
    return None


def find_sequence_parent_for_siblings(
    root: TreeNode,
    behavior_a: str,
    behavior_b: str,
    *,
    parent_hint: Optional[str] = None,
) -> Optional[str]:
    """Return Sequence parent name when both behaviors are its direct children."""
    if str(behavior_a) == str(behavior_b):
        return None
    for _path, node in walk(root):
        if str(node.get("type_name", "")).lower() != "sequence":
            continue
        pname = str(node.get("name", ""))
        if parent_hint and pname != str(parent_hint):
            continue
        child_a = _resolve_direct_child_name(node, str(behavior_a))
        child_b = _resolve_direct_child_name(node, str(behavior_b))
        if child_a and child_b:
            return pname
    return None


def find_sequence_parent_from_structure_map(
    structure_map: Mapping[str, FailureNode],
    behavior_a: str,
    behavior_b: str,
) -> Optional[str]:
    node_a = structure_map.get(behavior_a)
    node_b = structure_map.get(behavior_b)
    if node_a is None or node_b is None:
        return None
    if node_a.parent_name != node_b.parent_name:
        return None
    parent = structure_map.get(node_a.parent_name or "")
    if parent is None:
        return None
    if str(parent.node_type).lower() != "sequence":
        return None
    return str(node_a.parent_name)


def plan_order_intervention(
    intervention: ReplayIntervention,
    *,
    tree: Optional[TreeNode] = None,
    structure_map: Optional[Mapping[str, FailureNode]] = None,
) -> Optional[Dict[str, Any]]:
    """Plan producer-before-consumer reorder within an existing Sequence parent."""
    producer = intervention.producer or (intervention.metadata or {}).get("producer")
    consumer = intervention.consumer or (intervention.metadata or {}).get("consumer")
    if not producer or not consumer:
        return None
    meta = dict(intervention.metadata or {})
    parent_hint = meta.get("sequence_parent_name") or meta.get("parent_name")
    parent_name = None
    if tree is not None:
        parent_name = find_sequence_parent_for_siblings(
            tree, str(producer), str(consumer), parent_hint=parent_hint
        )
    if parent_name is None and structure_map is not None:
        parent_name = find_sequence_parent_from_structure_map(
            structure_map, str(producer), str(consumer)
        )
    if not parent_name:
        return None
    move_name = str(producer)
    before_name = str(consumer)
    if tree is not None:
        parents = find_exact_name(tree, parent_name)
        if len(parents) == 1:
            _ppath, parent_node = parents[0]
            resolved_move = _resolve_direct_child_name(parent_node, str(producer))
            resolved_before = _resolve_direct_child_name(parent_node, str(consumer))
            if resolved_move and resolved_before:
                move_name = resolved_move
                before_name = resolved_before
    return {
        META_EXECUTABLE_SEQUENCE_REORDER: True,
        META_SEQUENCE_PARENT: parent_name,
        META_MOVE_BEHAVIOR: move_name,
        META_BEFORE_BEHAVIOR: before_name,
        META_INTERVENTION_SEMANTICS: "producer_before_consumer",
        "producer": str(producer),
        "consumer": str(consumer),
    }


def plan_reachability_sequence_intervention(
    intervention: ReplayIntervention,
    *,
    tree: Optional[TreeNode] = None,
    structure_map: Optional[Mapping[str, FailureNode]] = None,
    control_context: Optional[Mapping[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """Plan enable-participation reorder when Sequence blocking is grounded."""
    ctx = dict(control_context or (intervention.metadata or {}).get("sequence_control_context") or {})
    if str(ctx.get("controlling_type", "")).lower() != "sequence":
        return None
    producer = intervention.subject or (intervention.metadata or {}).get("producer")
    blocking = ctx.get("blocking_child")
    parent = ctx.get("controlling_node")
    if not producer or not blocking or not parent:
        return None
    if str(producer) == str(blocking):
        return None
    if tree is not None:
        parent_name = find_sequence_parent_for_siblings(
            tree, str(producer), str(blocking), parent_hint=str(parent)
        )
        if not parent_name:
            return None
    elif structure_map is not None:
        parent_name = find_sequence_parent_from_structure_map(
            structure_map, str(producer), str(blocking)
        )
        if not parent_name or parent_name != str(parent):
            return None
    else:
        parent_name = str(parent)
    return {
        META_EXECUTABLE_SEQUENCE_REORDER: True,
        META_SEQUENCE_PARENT: parent_name,
        META_MOVE_BEHAVIOR: str(producer),
        META_BEFORE_BEHAVIOR: str(blocking),
        META_INTERVENTION_SEMANTICS: "enable_sequence_participation_before_blocker",
        "blocking_child": str(blocking),
        "controlling_type": "Sequence",
    }


def apply_sequence_reorder_plan(
    tree: TreeNode,
    plan: Mapping[str, Any],
) -> Tuple[TreeNode, Dict[str, Any]]:
    """Apply a grounded sequence reorder plan; returns cloned tree and provenance."""
    cloned = clone_tree(tree)
    parent = str(plan.get(META_SEQUENCE_PARENT) or plan.get("sequence_parent_name") or "")
    move = str(plan.get(META_MOVE_BEHAVIOR) or plan.get("move_behavior") or "")
    before = str(plan.get(META_BEFORE_BEHAVIOR) or plan.get("before_behavior") or "")
    applied = ensure_sequence_child_before(cloned, parent, move, before)
    if applied is None:
        raise ValueError("sequence_reorder_not_applicable")
    return cloned, applied


def enrich_intervention_with_sequence_plan(
    intervention: ReplayIntervention,
    *,
    hyp_type: Optional[str] = None,
    tree: Optional[TreeNode] = None,
    structure_map: Optional[Mapping[str, FailureNode]] = None,
    control_context: Optional[Mapping[str, Any]] = None,
) -> ReplayIntervention:
    """Attach executable sequence reorder metadata when unambiguous."""
    meta = dict(intervention.metadata or {})
    if hyp_type == HYP_ORDER or intervention.kind.endswith("ORDER_REPAIR"):
        plan = plan_order_intervention(
            intervention, tree=tree, structure_map=structure_map
        )
    elif hyp_type == HYP_REACH or intervention.kind.endswith("REACHABILITY_REPAIR"):
        plan = plan_reachability_sequence_intervention(
            intervention,
            tree=tree,
            structure_map=structure_map,
            control_context=control_context,
        )
    else:
        plan = None
    if plan:
        meta.update(plan)
        limitations = [x for x in (intervention.limitations or []) if x != "requires_concrete_structural_control_intervention"]
        if "AMBIGUOUS_ORDER_REPAIR" in limitations and plan.get("producer") and plan.get("consumer"):
            limitations = [x for x in limitations if x != "AMBIGUOUS_ORDER_REPAIR"]
        return ReplayIntervention(
            kind=intervention.kind,
            subject=intervention.subject,
            producer=intervention.producer or plan.get("producer"),
            consumer=intervention.consumer or plan.get("consumer"),
            insertion_before=intervention.insertion_before,
            replacement_behavior=intervention.replacement_behavior,
            binding=intervention.binding,
            state_key=intervention.state_key,
            state_value=intervention.state_value,
            parameters=intervention.parameters,
            observed_binding=intervention.observed_binding,
            limitations=limitations,
            provenance=list(intervention.provenance or []),
            metadata=meta,
        )
    return intervention


def has_executable_sequence_plan(intervention: ReplayIntervention) -> bool:
    return bool((intervention.metadata or {}).get(META_EXECUTABLE_SEQUENCE_REORDER))


def _simulate_sequence_tree(
    tree: TreeNode,
    world: Mapping[str, Any],
    *,
    contracts: Optional[Mapping[str, Mapping[str, Any]]] = None,
    root_name: Optional[str] = None,
) -> Tuple[str, list]:
    """Minimal deterministic Sequence interpreter for generic executable tests."""
    contracts = dict(contracts or {})
    events: list = []

    def run_node(node: Mapping[str, Any]) -> str:
        ntype = str(node.get("type_name", "Action")).lower()
        name = str(node.get("name", ""))
        if ntype == "sequence":
            for child in node.get("children") or []:
                if not isinstance(child, Mapping):
                    continue
                status = run_node(child)
                events.append((name, status))
                if status == "FAILURE":
                    return "FAILURE"
            return "SUCCESS"
        spec = contracts.get(name, {})
        for req in spec.get("requires") or []:
            if not world.get(req):
                events.append((name, "FAILURE"))
                return "FAILURE"
        for eff in spec.get("provides") or []:
            world[eff] = True
        events.append((name, "SUCCESS"))
        return "SUCCESS"

    root = tree
    if root_name:
        hits = find_exact_name(tree, root_name)
        if hits:
            root = hits[0][1]
    outcome = run_node(root)
    return outcome, events


class GenericSequenceCounterfactualExecutor:
    """Applies grounded sequence reorder and re-executes a dict BT (tests)."""

    def __init__(
        self,
        *,
        contracts: Optional[Mapping[str, Mapping[str, Any]]] = None,
        root_name: str = "Root",
    ) -> None:
        self.contracts = dict(contracts or {})
        self.root_name = root_name
        self.last_request = None
        self.last_tree = None

    def supports(self, intervention: ReplayIntervention) -> bool:
        from btrace.shared.executable_replay import INT_ORDER, INT_REACHABILITY, INT_UNSUPPORTED

        if intervention.kind in {INT_UNSUPPORTED}:
            return False
        if intervention.kind not in {INT_ORDER, INT_REACHABILITY}:
            return False
        return bool(intervention.producer and intervention.consumer) or bool(
            (intervention.metadata or {}).get("sequence_control_context")
        )

    def execute(self, request: Any) -> Any:
        from btrace.shared.executable_replay import (
            INIT_VERIFIED,
            OUTCOME_FAILURE,
            OUTCOME_SUCCESS,
            VAL_INCONCLUSIVE,
            VAL_UNSUPPORTED,
            ExecutableReplayResult,
        )

        self.last_request = request
        intervention = request.intervention
        result = ExecutableReplayResult(
            cause_id=request.cause_id,
            symbolic_evidence_method=request.symbolic_evidence_method,
            provenance=["GENERIC_SEQUENCE_EXECUTOR"],
        )
        if request.original_bt is None or request.initial_state is None:
            result.replay_validation = VAL_INCONCLUSIVE
            result.limitations.append("missing_original_bt_or_initial_state")
            return result
        enriched = enrich_intervention_with_sequence_plan(
            intervention,
            hyp_type=request.hypothesis_type,
            tree=copy.deepcopy(request.original_bt),
            control_context=(intervention.metadata or {}).get("sequence_control_context"),
        )
        if not has_executable_sequence_plan(enriched):
            if intervention.kind.endswith("ORDER_REPAIR"):
                plan = plan_order_intervention(enriched, tree=request.original_bt)
            else:
                plan = plan_reachability_sequence_intervention(
                    enriched,
                    tree=request.original_bt,
                    control_context=(intervention.metadata or {}).get("sequence_control_context"),
                )
            if plan:
                meta = dict(enriched.metadata or {})
                meta.update(plan)
                enriched = ReplayIntervention(
                    kind=enriched.kind,
                    subject=enriched.subject,
                    producer=enriched.producer,
                    consumer=enriched.consumer,
                    metadata=meta,
                    provenance=list(enriched.provenance or []),
                    limitations=list(enriched.limitations or []),
                )
        if not has_executable_sequence_plan(enriched):
            result.supported = False
            result.replay_validation = VAL_UNSUPPORTED
            result.limitations.append("no_executable_sequence_reorder_plan")
            return result
        modified, applied = apply_sequence_reorder_plan(request.original_bt, enriched.metadata)
        self.last_tree = modified
        world = dict(request.initial_state)
        outcome, events = _simulate_sequence_tree(
            modified,
            world,
            contracts=self.contracts,
            root_name=self.root_name,
        )
        result.supported = True
        result.replay_started = True
        result.replay_completed = True
        result.initial_state_equivalence = INIT_VERIFIED
        result.intervention_applied = True
        result.mission_outcome = OUTCOME_SUCCESS if outcome == "SUCCESS" else OUTCOME_FAILURE
        result.runtime_outcome = result.mission_outcome
        result.btrace_outcome = result.mission_outcome
        result.outcome_alignment = True
        result.metadata["sequence_reorder_context"] = applied
        result.metadata["execution_events"] = events
        result.metadata["bt_unchanged"] = False
        original = str((request.metadata or {}).get("original_mission_outcome") or OUTCOME_FAILURE)
        result.replay_validation = (
            "CONFIRMS" if original != result.mission_outcome else "CONTRADICTS"
        )
        return result
