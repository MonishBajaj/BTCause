"""Generalized structural counterfactual tree mutation for executable replay.

Mutates an isolated *copy* of a behavior tree according to ``ReplayIntervention``
semantics. Does not access benchmark oracles or reference repair trees.

Phase-1 strengthening: targeted PARAMETER_REBIND, ORDER_REPAIR dispatch, and
mutation-integrity diffing shared by KIOS and unit tests.
"""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from btrace.integrations.kios.naming import canonical_kios_name, parse_kios_name
from btrace.shared.executable_replay import (
    INT_INSERT_BEHAVIOR,
    INT_ORDER,
    INT_REACHABILITY,
    INT_REBIND_PARAMETER,
    INT_REMOVE_NODE,
    INT_REPLACE_BEHAVIOR,
    ReplayIntervention,
)
from btrace.shared.structural_tree_ops import (
    TreeNode,
    TreePath,
    clone_tree,
    ensure_sequence_child_before,
    find_exact_name,
    get_at,
    insert_before_name,
    remove_at_path,
    replace_at_path,
    resolve_behavior_unit_path,
    resolve_remove_target_path,
    walk,
)

MUTATION_OK = "MUTATION_APPLIED"
MUTATION_AMBIGUOUS = "INTERVENTION_TARGET_AMBIGUOUS"
MUTATION_NOT_EXECUTABLE = "INTERVENTION_NOT_EXECUTABLE"


@dataclass
class MutationResult:
    """Outcome of ``apply_counterfactual_intervention`` on a tree copy."""

    success: bool
    mutated_tree: TreeNode
    mutation_applied: bool = False
    status: str = MUTATION_NOT_EXECUTABLE
    description: str = ""
    target_resolution: str = ""
    before_state: Dict[str, Any] = field(default_factory=dict)
    after_state: Dict[str, Any] = field(default_factory=dict)
    validation_metadata: Dict[str, Any] = field(default_factory=dict)
    limitations: List[str] = field(default_factory=list)
    integrity_diff: Dict[str, Any] = field(default_factory=dict)


def tree_content_hash(tree: Mapping[str, Any]) -> str:
    """Stable hash of tree structure and node names (for immutability checks)."""
    payload = json.dumps(tree, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def _template_param_names(predicate: str) -> List[str]:
    from btrace.integrations.kios.contracts import load_world_definition

    world = load_world_definition() or {}
    template = str(((world.get("actions") or {}).get(predicate) or {}).get("template") or "")
    if not template:
        return []
    import re

    return [m[1:] for m in re.findall(r"\?[A-Za-z_][A-Za-z0-9_]*", template)]


def _collect_subtree_nodes(root: TreeNode) -> List[TreeNode]:
    out: List[TreeNode] = []
    stack: List[TreeNode] = [root]
    while stack:
        node = stack.pop()
        out.append(node)
        for child in node.get("children") or []:
            if isinstance(child, Mapping):
                stack.append(dict(child) if not isinstance(child, dict) else child)
    return out


def _paths_in_subtree(root: TreeNode, unit_path: TreePath) -> List[TreePath]:
    unit = get_at(root, unit_path)
    rel_paths: List[TreePath] = []

    def visit(node: TreeNode, rel: TreePath) -> None:
        rel_paths.append(rel)
        for idx, child in enumerate(node.get("children") or []):
            if isinstance(child, Mapping):
                visit(child, rel + (idx,))

    visit(unit, unit_path)
    return rel_paths


def compute_mutation_integrity_diff(
    before_tree: TreeNode,
    after_tree: TreeNode,
    *,
    intended_paths: Optional[Sequence[TreePath]] = None,
) -> Dict[str, Any]:
    """Classify node-name changes into intended vs unintended edits."""
    intended_set = {tuple(p) for p in (intended_paths or [])}
    before_names = {p: str(n.get("name", "")) for p, n in walk(before_tree)}
    after_names = {p: str(n.get("name", "")) for p, n in walk(after_tree)}
    all_paths = set(before_names) | set(after_names)
    intended_changed: List[Dict[str, str]] = []
    unintended_changed: List[Dict[str, str]] = []
    for path in sorted(all_paths, key=lambda x: (len(x), x)):
        b = before_names.get(path)
        a = after_names.get(path)
        if b == a:
            continue
        entry = {"path": list(path), "before": b, "after": a}
        if path in intended_set or any(
            path[: len(ip)] == ip[: len(path)] and len(path) >= len(ip) for ip in intended_set
        ):
            intended_changed.append(entry)
        else:
            unintended_changed.append(entry)
    return {
        "intended_changed_elements": intended_changed,
        "unintended_changed_elements": unintended_changed,
        "unintended_change_count": len(unintended_changed),
        "intended_change_count": len(intended_changed),
    }


def rebind_parameters_in_behavior_unit(
    tree: TreeNode,
    *,
    subject: str,
    parameters: Mapping[str, Any],
    observed_binding: Mapping[str, Any],
    parent_hint: Optional[str] = None,
    child_index_hint: Optional[int] = None,
) -> Tuple[TreeNode, Dict[str, Any], List[str]]:
    """Targeted parameter rebind scoped to one resolved behavior unit."""
    limitations: List[str] = []
    path, resolve_reason = resolve_behavior_unit_path(
        tree,
        str(subject),
        parent_hint=parent_hint,
        child_index_hint=child_index_hint,
    )
    if path is None:
        if "ambiguous" in resolve_reason:
            return tree, {}, [MUTATION_AMBIGUOUS, resolve_reason]
        return tree, {}, [MUTATION_NOT_EXECUTABLE, resolve_reason]

    diffs: Dict[str, Tuple[Optional[str], str]] = {}
    for key, new_val in parameters.items():
        old_val = observed_binding.get(key) if observed_binding else None
        if old_val is not None and str(old_val) != str(new_val):
            diffs[str(key)] = (str(old_val), str(new_val))
        elif old_val is None:
            diffs[str(key)] = (None, str(new_val))

    if not diffs:
        limitations.append("no_parameter_diff")

    subject_parsed = parse_kios_name(str(subject))
    predicate = subject_parsed.predicate if subject_parsed else None
    param_order = _template_param_names(predicate) if predicate else []

    unit = get_at(tree, path)
    changed_nodes: List[Dict[str, str]] = []

    for node in _collect_subtree_nodes(unit):
        old_name = str(node.get("name", ""))
        new_name = old_name
        parsed = parse_kios_name(old_name)
        if parsed and predicate and parsed.predicate == predicate and param_order:
            params = list(parsed.params)
            for param_name, (old_v, new_v) in diffs.items():
                if param_name not in param_order:
                    continue
                idx = param_order.index(param_name)
                if idx >= len(params):
                    continue
                if old_v is None or params[idx] == old_v:
                    params[idx] = new_v
            new_name = f"{parsed.node_type}: {parsed.predicate}({', '.join(params)})"
        else:
            for _param_name, (old_v, new_v) in diffs.items():
                if old_v and old_v in new_name:
                    new_name = new_name.replace(old_v, new_v)
        if new_name != old_name:
            changed_nodes.append({"before": old_name, "after": new_name})
            node["name"] = canonical_kios_name(new_name)

    applied = {
        "subject": subject,
        "resolve_reason": resolve_reason,
        "behavior_unit_path": list(path),
        "behavior_unit_name": unit.get("name"),
        "applied": {k: v[1] for k, v in diffs.items()},
        "preserved_observed": dict(observed_binding or {}),
        "changed_nodes": changed_nodes,
        "operation": "PARAMETER_REBIND",
    }
    return tree, applied, limitations


def apply_order_repair(
    tree: TreeNode,
    plan: Mapping[str, Any],
) -> Tuple[TreeNode, Dict[str, Any], List[str]]:
    """Apply a grounded sequence reorder plan."""
    parent = str(plan.get("sequence_parent_name") or plan.get("sequence_parent") or "")
    move = str(plan.get("move_behavior") or "")
    before = str(plan.get("before_behavior") or "")
    if not parent or not move or not before:
        return tree, {}, [MUTATION_NOT_EXECUTABLE, "incomplete_order_plan"]
    applied = ensure_sequence_child_before(tree, parent, move, before)
    if applied is None:
        return tree, {}, [MUTATION_NOT_EXECUTABLE, "sequence_reorder_not_applicable"]
    applied["operation"] = "ORDER_REPAIR"
    return tree, applied, []


def apply_counterfactual_intervention(
    tree: Mapping[str, Any],
    intervention: ReplayIntervention,
    *,
    build_replacement: Optional[Callable[[ReplayIntervention], Optional[TreeNode]]] = None,
    order_plan: Optional[Mapping[str, Any]] = None,
) -> MutationResult:
    """Dispatch structural mutation by intervention kind on a cloned tree."""
    original_hash = tree_content_hash(tree)
    cloned = clone_tree(tree)
    meta = dict(intervention.metadata or {})
    parent_hint = meta.get("parent_name") or meta.get("target_parent")
    child_hint = meta.get("child_index")
    if child_hint is None:
        child_hint = meta.get("existing_child_index")
    limitations: List[str] = list(intervention.limitations or [])
    applied: Dict[str, Any] = {}
    intended_paths: Optional[List[TreePath]] = None
    status = MUTATION_NOT_EXECUTABLE

    try:
        if intervention.kind == INT_REBIND_PARAMETER:
            cloned, applied, lim = rebind_parameters_in_behavior_unit(
                cloned,
                subject=str(intervention.subject or ""),
                parameters=dict(intervention.parameters or {}),
                observed_binding=dict(intervention.observed_binding or {}),
                parent_hint=str(parent_hint) if parent_hint else None,
                child_index_hint=int(child_hint) if child_hint is not None else None,
            )
            limitations.extend(lim)
            if applied:
                unit_path = tuple(applied.get("behavior_unit_path") or ())
                intended_paths = _paths_in_subtree(cloned, unit_path) if unit_path else None
                status = MUTATION_OK
            elif MUTATION_AMBIGUOUS in lim:
                status = MUTATION_AMBIGUOUS
        elif intervention.kind in {INT_ORDER, INT_REACHABILITY}:
            plan = order_plan or meta
            cloned, applied, lim = apply_order_repair(cloned, plan)
            limitations.extend(lim)
            if applied:
                parent_name = str(applied.get("parent_name") or "")
                parents = find_exact_name(cloned, parent_name)
                if len(parents) == 1:
                    intended_paths = _paths_in_subtree(cloned, parents[0][0])
                status = MUTATION_OK
        elif intervention.kind == INT_REPLACE_BEHAVIOR:
            if build_replacement is None:
                return MutationResult(
                    success=False,
                    mutated_tree=cloned,
                    limitations=[MUTATION_NOT_EXECUTABLE, "build_replacement_required"],
                    before_state={"tree_hash": original_hash},
                )
            replacement = build_replacement(intervention)
            if replacement is None:
                return MutationResult(
                    success=False,
                    mutated_tree=cloned,
                    limitations=[MUTATION_NOT_EXECUTABLE, "could_not_build_replacement"],
                    before_state={"tree_hash": original_hash},
                )
            path, resolve_reason = resolve_behavior_unit_path(
                cloned,
                str(intervention.subject),
                parent_hint=str(parent_hint) if parent_hint else None,
                child_index_hint=int(child_hint) if child_hint is not None else None,
            )
            if path is None:
                lim = [MUTATION_AMBIGUOUS if "ambiguous" in resolve_reason else MUTATION_NOT_EXECUTABLE]
                return MutationResult(
                    success=False,
                    mutated_tree=cloned,
                    limitations=lim + [resolve_reason],
                    before_state={"tree_hash": original_hash},
                    status=MUTATION_AMBIGUOUS if MUTATION_AMBIGUOUS in lim else MUTATION_NOT_EXECUTABLE,
                )
            applied = replace_at_path(cloned, path, replacement)
            applied["operation"] = "REPLACE_BEHAVIOR"
            applied["resolve_reason"] = resolve_reason
            intended_paths = [path]
            status = MUTATION_OK
        elif intervention.kind == INT_INSERT_BEHAVIOR:
            if build_replacement is None or not intervention.insertion_before:
                return MutationResult(
                    success=False,
                    mutated_tree=cloned,
                    limitations=[MUTATION_NOT_EXECUTABLE, "insert_subtree_required"],
                    before_state={"tree_hash": original_hash},
                )
            subtree = build_replacement(intervention)
            if subtree is None:
                return MutationResult(
                    success=False,
                    mutated_tree=cloned,
                    limitations=[MUTATION_NOT_EXECUTABLE, "could_not_build_insertion"],
                    before_state={"tree_hash": original_hash},
                )
            applied = insert_before_name(cloned, str(intervention.insertion_before), subtree)
            if applied is None:
                return MutationResult(
                    success=False,
                    mutated_tree=cloned,
                    limitations=[MUTATION_AMBIGUOUS, "ambiguous_insertion_location"],
                    status=MUTATION_AMBIGUOUS,
                    before_state={"tree_hash": original_hash},
                )
            applied["operation"] = "INSERT_BEHAVIOR"
            status = MUTATION_OK
        elif intervention.kind == INT_REMOVE_NODE:
            path, resolve_reason = resolve_remove_target_path(
                cloned,
                str(intervention.subject),
                parent_hint=str(parent_hint) if parent_hint else None,
                child_index_hint=int(child_hint) if child_hint is not None else None,
            )
            if path is None:
                st = MUTATION_AMBIGUOUS if "ambiguous" in resolve_reason else MUTATION_NOT_EXECUTABLE
                return MutationResult(
                    success=False,
                    mutated_tree=cloned,
                    limitations=[st, resolve_reason],
                    status=st,
                    before_state={"tree_hash": original_hash},
                )
            applied = remove_at_path(cloned, path)
            applied["operation"] = "REMOVE_NODE"
            applied["resolve_reason"] = resolve_reason
            intended_paths = [path]
            status = MUTATION_OK
        else:
            return MutationResult(
                success=False,
                mutated_tree=cloned,
                limitations=[MUTATION_NOT_EXECUTABLE, f"unsupported_kind:{intervention.kind}"],
                before_state={"tree_hash": original_hash},
            )
    except ValueError as exc:
        return MutationResult(
            success=False,
            mutated_tree=cloned,
            limitations=[MUTATION_NOT_EXECUTABLE, str(exc)],
            before_state={"tree_hash": original_hash},
        )

    integrity = compute_mutation_integrity_diff(
        clone_tree(tree),
        cloned,
        intended_paths=intended_paths,
    )
    after_hash = tree_content_hash(cloned)
    source_unchanged = tree_content_hash(tree) == original_hash

    return MutationResult(
        success=status == MUTATION_OK and source_unchanged,
        mutated_tree=cloned,
        mutation_applied=bool(applied),
        status=status,
        description=str(applied.get("operation") or intervention.kind),
        target_resolution=str(applied.get("resolve_reason") or applied.get("behavior_unit_path") or ""),
        before_state={"tree_hash": original_hash},
        after_state={"tree_hash": after_hash, "applied": applied},
        validation_metadata={
            "source_tree_unchanged": source_unchanged,
            "counterfactual_tree_hash": after_hash,
        },
        limitations=limitations,
        integrity_diff=integrity,
    )


def rebind_behavior_parameters(
    tree: Dict[str, Any],
    subject: Optional[str],
    parameters: Mapping[str, Any],
    observed: Mapping[str, Any],
) -> Dict[str, Any]:
    """Backward-compatible wrapper used by KIOS executor."""
    result = apply_counterfactual_intervention(
        tree,
        ReplayIntervention(
            kind=INT_REBIND_PARAMETER,
            subject=subject,
            parameters=dict(parameters),
            observed_binding=dict(observed),
        ),
    )
    if result.mutation_applied:
        tree.clear()
        tree.update(result.mutated_tree)
    if not result.mutation_applied:
        return {
            "subject": subject,
            "applied": {},
            "preserved_observed": dict(observed),
            "limitations": result.limitations,
        }
    applied = dict(result.after_state.get("applied") or {})
    applied["mutation_integrity"] = result.integrity_diff
    applied["validation_metadata"] = result.validation_metadata
    if result.limitations:
        applied["limitations"] = list(result.limitations)
    return applied
