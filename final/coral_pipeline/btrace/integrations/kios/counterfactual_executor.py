"""KIOS adapter for Phase-13 executable replay.

Translates independently inferred semantic interventions into copies of the
original experiment BT/world/fault configuration. Core never imports this
module. Mutation/planted labels are used only as runtime fault machinery after
causal selection, never to choose which cause to replay.
"""

from __future__ import annotations

import copy
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from btrace.integrations.kios.contracts import (
    ground_from_world_definition,
    load_world_definition,
)
from btrace.integrations.kios.world_blackboard import object_property_key
from btrace.integrations.kios.naming import parse_kios_name
from btrace.integrations.kios.symbolic_runner import (
    BlockActionFault,
    EnsureStateBeforeBehaviorHook,
    NullEffectFault,
    PersistentRemovalFault,
    RemovePredicateFault,
    run_kios_skeleton,
)
from btrace.shared.executable_replay import (
    INIT_PARTIAL,
    INIT_UNVERIFIED,
    INIT_VERIFIED,
    INT_ENV_INIT_REPAIR,
    INT_ENSURE_STATE_BEFORE_BEHAVIOR,
    INT_INSERT_BEHAVIOR,
    INT_ORDER,
    INT_REACHABILITY,
    INT_REBIND_PARAMETER,
    INT_REMOVE_EFFECT_FAULT,
    INT_REMOVE_EXECUTION_FAULT,
    INT_REMOVE_NODE,
    INT_REPLACE_BEHAVIOR,
    INT_STATE_INIT_REPAIR,
    INT_UNSUPPORTED,
    OUTCOME_FAILURE,
    OUTCOME_SUCCESS,
    OUTCOME_TIMEOUT,
    VAL_INCONCLUSIVE,
    VAL_UNSUPPORTED,
    CounterfactualReplayRequest,
    ExecutableReplayResult,
    ReplayContext,
    ReplayIntervention,
    classify_replay_outcome,
)
from btrace.shared.structural_tree_ops import (
    clone_tree,
    remove_at_path,
    replace_at_path,
    resolve_behavior_unit_path,
    resolve_remove_target_path,
)
from btrace.shared.mission_outcome import (
    ABORT,
    ERROR,
    MissionOutcomeInputs,
    TIMEOUT,
    default_outcome_evaluator,
)
from btrace.shared.status_lookup import structural_root_name

_KIOS_RUNTIME_OUTCOME = {
    "success": OUTCOME_SUCCESS,
    "failure": OUTCOME_FAILURE,
    "timeout": OUTCOME_TIMEOUT,
    "invalid": ABORT,
    "error": ERROR,
}
_KIOS_TERMINATION = {
    "timeout": TIMEOUT,
    "invalid": ABORT,
    "error": ERROR,
}


def _kios_runtime_evidence(kios_result: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    if not kios_result:
        return None, None
    key = str(kios_result).strip().lower()
    return _KIOS_RUNTIME_OUTCOME.get(key), _KIOS_TERMINATION.get(key)


_TERM = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)\((.*)\)$")


def serialize_fault_kwargs(fault_kwargs: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    data = dict(fault_kwargs or {})
    blocks = []
    for item in data.get("block_actions") or []:
        blocks.append(getattr(item, "action", str(item)))
    nulls = []
    for item in data.get("null_effect_actions") or []:
        nulls.append(getattr(item, "action", str(item)))
    persistent = []
    for item in data.get("persistent_removals") or []:
        persistent.append(getattr(item, "key", str(item)))
    removals = []
    for item in data.get("remove_predicates") or []:
        removals.append(
            {
                "key": getattr(item, "key", None),
                "at_tick": getattr(item, "at_tick", None),
            }
        )
    out = {
        "block_actions": blocks,
        "null_effect_actions": nulls,
        "persistent_removals": persistent,
        "remove_predicates": removals,
        "exclude_node_types": list(data.get("exclude_node_types") or []),
    }
    # Evaluation-track fidelity only; never interpreted by causal diagnosis.
    if "predicate_removal_fidelity" in data and data.get("predicate_removal_fidelity") is not None:
        out["predicate_removal_fidelity"] = str(data.get("predicate_removal_fidelity"))
    return out


def deserialize_fault_kwargs(config: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    data = dict(config or {})
    out: Dict[str, Any] = {
        "block_actions": [BlockActionFault(str(a)) for a in data.get("block_actions") or []],
        "null_effect_actions": [NullEffectFault(str(a)) for a in data.get("null_effect_actions") or []],
        "persistent_removals": [
            PersistentRemovalFault(str(k)) for k in data.get("persistent_removals") or []
        ],
        "remove_predicates": [
            RemovePredicateFault(key=str(row["key"]), at_tick=int(row["at_tick"]))
            for row in data.get("remove_predicates") or []
            if row.get("key") is not None and row.get("at_tick") is not None
        ],
    }
    if "exclude_node_types" in data:
        out["exclude_node_types"] = list(data.get("exclude_node_types") or [])
    if data.get("predicate_removal_fidelity") is not None:
        out["predicate_removal_fidelity"] = str(data.get("predicate_removal_fidelity"))
    return out


def make_kios_replay_context(
    *,
    skeleton: Mapping[str, Any],
    world: Mapping[str, Any],
    fault_kwargs: Optional[Mapping[str, Any]] = None,
    loop_max: int = 40,
    exclude_node_types: Optional[Sequence[str]] = None,
    original_tick_records: Optional[Sequence[Any]] = None,
    original_mission_outcome: Optional[str] = None,
    replay_structural_controls: bool = False,
    goal_predicates: Optional[Sequence[str]] = None,
    structure_map: Optional[Mapping[str, Any]] = None,
    extra_metadata: Optional[Mapping[str, Any]] = None,
) -> ReplayContext:
    serialized = serialize_fault_kwargs(fault_kwargs)
    if exclude_node_types is not None:
        serialized["exclude_node_types"] = list(exclude_node_types)
    meta = {
        "fault_config": serialized,
        "initial_state_source": "experiment_fixture",
        "original_bt_source": "experiment_skeleton",
        "replay_structural_controls": bool(replay_structural_controls),
        "inferred_not_planted_restore": True,
    }
    if structure_map is not None:
        meta["structure_map"] = dict(structure_map)
    if extra_metadata:
        meta.update(dict(extra_metadata))
    spec = {}
    if goal_predicates:
        spec["goal_predicates"] = list(goal_predicates)
    return ReplayContext(
        original_bt=copy.deepcopy(skeleton),
        initial_state=copy.deepcopy(dict(world)),
        mission_specification=spec or None,
        execution_limits={"loop_max": loop_max},
        original_tick_records=list(original_tick_records or []),
        original_mission_outcome=original_mission_outcome,
        metadata=meta,
    )


def _walk(node: Dict[str, Any], path: Tuple[int, ...] = ()):
    yield path, node
    for index, child in enumerate(node.get("children") or []):
        yield from _walk(child, path + (index,))


def _get_at(root: Dict[str, Any], path: Tuple[int, ...]) -> Dict[str, Any]:
    node = root
    for index in path:
        node = (node.get("children") or [])[index]
    return node


def _parent_of(root: Dict[str, Any], path: Tuple[int, ...]) -> Optional[Dict[str, Any]]:
    if not path:
        return None
    return _get_at(root, path[:-1])


def _find_first(root: Dict[str, Any], predicate) -> Optional[Tuple[Tuple[int, ...], Dict[str, Any]]]:
    for path, node in _walk(root):
        if predicate(node):
            return path, node
    return None


def _parse_term(key: str) -> Tuple[str, List[str]]:
    match = _TERM.match(str(key).strip())
    if not match:
        return str(key).strip(), []
    inner = match.group(2).strip()
    args = [p.strip() for p in inner.split(",") if p.strip()] if inner else []
    return match.group(1), args


def _subject_token(subject: Optional[str]) -> Optional[str]:
    if not subject:
        return None
    parsed = parse_kios_name(subject)
    if parsed is not None:
        return parsed.predicate
    text = str(subject)
    if "(" in text:
        head = text.split(":", 1)[-1].strip()
        return head.split("(", 1)[0].strip()
    return text.strip()


def _matches_subject(name: str, subject: Optional[str]) -> bool:
    token = _subject_token(subject)
    if not token:
        return False
    parsed = parse_kios_name(name)
    if parsed is not None and parsed.predicate == token:
        return True
    return token in str(name)


def _fault_matches(fault_action: str, subject: Optional[str]) -> bool:
    return BlockActionFault(str(fault_action)).matches(str(subject or fault_action))


def _ordered_params(behavior: str, binding: Mapping[str, Any]) -> List[str]:
    world = load_world_definition() or {}
    template = str(((world.get("actions") or {}).get(behavior) or {}).get("template") or "")
    names = [m[1:] for m in re.findall(r"\?[A-Za-z_][A-Za-z0-9_]*", template)]
    if names:
        return [str(binding.get(name) or "") for name in names]
    preferred = ("hand", "tool1", "tool2", "tool", "part", "part1", "part2", "object")
    out = [str(binding[k]) for k in preferred if k in binding and binding[k]]
    if out:
        return out
    return [str(v) for v in binding.values() if v not in (None, "")]


def build_inferred_behavior_subtree(
    behavior: str,
    binding: Mapping[str, Any],
) -> Optional[Dict[str, Any]]:
    """Build a KIOS selector/sequence from an inferred grounded schema.

    Must not copy a planted reference tree. The subtree is generated from the
    inferred behavior name, binding, and domain preconditions/effects.
    """
    params = [p for p in _ordered_params(behavior, binding) if p]
    if not params:
        return None
    signature = f"{behavior}({', '.join(params)})"
    world = load_world_definition() or {}
    try:
        preconds, effects = ground_from_world_definition(behavior, params, world)
    except Exception:
        preconds, effects = [], []
    seq_children: List[Dict[str, Any]] = []
    for prop in preconds:
        key = object_property_key(prop)
        seq_children.append(
            {
                "summary": f"inferred precondition {key}",
                "name": f"precondition: {key}",
                "type_name": "precondition",
            }
        )
    seq_children.append(
        {
            "summary": f"inferred action {signature}",
            "name": f"action: {signature}",
            "type_name": "action",
        }
    )
    target_name = None
    for prop in effects:
        if object_property_key(prop) and prop.get("status", True):
            target_name = object_property_key(prop)
            break
    children: List[Dict[str, Any]] = []
    if target_name:
        children.append(
            {
                "summary": f"inferred target {target_name}",
                "name": f"target: {target_name}",
                "type_name": "target",
            }
        )
    children.append(
        {
            "summary": f"inferred sequence {signature}",
            "name": f"sequence: {signature}",
            "type_name": "sequence",
            "children": seq_children,
        }
    )
    return {
        "summary": f"inferred selector {signature} from BTRACE hypothesis (not planted restore)",
        "name": f"selector: {signature}",
        "type_name": "selector",
        "children": children,
        "metadata": {
            "constructed_from": "INFERRED_HYPOTHESIS",
            "materialization_source": "EXISTING_INFERRED",
            "not_planted_reference_restore": True,
            "binding": dict(binding),
        },
    }


def insert_before_dependency(
    tree: Dict[str, Any],
    insertion_before: str,
    subtree: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    hit = _find_first(
        tree,
        lambda n: str(n.get("name", "")) == insertion_before
        or insertion_before in str(n.get("name", "")),
    )
    if hit is None:
        return None
    path, _node = hit
    parent = _parent_of(tree, path)
    if parent is None:
        return None
    children = parent.setdefault("children", [])
    children.insert(path[-1], subtree)
    return {
        "parent_name": parent.get("name"),
        "index": path[-1],
        "insertion_before": insertion_before,
        "inserted_name": subtree.get("name"),
        "constructed_from": "INFERRED_HYPOTHESIS",
        "not_planted_reference_restore": True,
    }


from btrace.shared.counterfactual_tree_mutation import (  # noqa: E402
    MUTATION_AMBIGUOUS,
    MUTATION_NOT_EXECUTABLE,
    apply_counterfactual_intervention,
    rebind_behavior_parameters,
    tree_content_hash,
)


def apply_state_key(
    world: Dict[str, Any],
    key: str,
    value: Any,
) -> Dict[str, Any]:
    pred, args = _parse_term(key)
    out = copy.deepcopy(world)
    truthy = value not in (False, 0, "FALSE", "false", None)
    if len(args) >= 2:
        relations = list(out.get("relations") or [])
        if pred == "hold" and truthy:
            relations = [r for r in relations if not (r.get("name") == "hold" and r.get("source") == args[0])]
            relations.append({"source": args[0], "name": "hold", "target": args[1]})
        elif truthy:
            if not any(
                r.get("name") == pred and r.get("source") == args[0] and r.get("target") == args[1]
                for r in relations
            ):
                relations.append({"source": args[0], "name": pred, "target": args[1]})
        else:
            relations = [
                r
                for r in relations
                if not (r.get("name") == pred and r.get("source") == args[0] and r.get("target") == args[1])
            ]
        out["relations"] = relations
        return out
    if len(args) == 1:
        objects = list(out.get("objects") or [])
        found = False
        for obj in objects:
            if obj.get("name") != args[0]:
                continue
            found = True
            props = list(obj.get("properties") or [])
            if truthy and pred not in props:
                props.append(pred)
            if not truthy:
                props = [p for p in props if p != pred]
            obj["properties"] = props
        if truthy and not found:
            objects.append({"name": args[0], "properties": [pred]})
        out["objects"] = objects
    return out


def attest_kios_state_writability(predicate_key: str) -> str:
    """Attest whether ``apply_state_key`` can mutate underlying world JSON.

    This is world-relation/object mutation — not an observation-cache write.
    Legitimate for grounded ``name(args...)`` facts representable in KIOS world.
    """
    from btrace.shared.temporal_counterfactual import (
        WRITE_UNKNOWN,
        WRITE_WRITABLE,
    )

    pred, args = _parse_term(str(predicate_key or ""))
    if not pred or not args:
        return WRITE_UNKNOWN
    # apply_state_key handles 1-arg properties and ≥2-arg relations.
    return WRITE_WRITABLE


class KIOSTemporalWritabilityAdapter:
    """Adapter-side writability for Prompt-6 temporal admissibility/replay."""

    def can_write_state(self, predicate_key: str) -> str:
        return attest_kios_state_writability(predicate_key)

    def can_apply(self, intervention: ReplayIntervention) -> bool:
        if intervention.kind != INT_ENSURE_STATE_BEFORE_BEHAVIOR:
            return False
        if not intervention.state_key or not intervention.consumer:
            return False
        return self.can_write_state(str(intervention.state_key)) in {
            "WRITABLE",
            "ENVIRONMENTAL_WRITABLE",
        }


def _tick_status_map(record: Any) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for event in getattr(record, "node_events", None) or []:
        out[getattr(event, "node_name", "")] = getattr(event, "status", "")
    return out


def compare_traces(
    original: Optional[Sequence[Any]],
    replay: Optional[Sequence[Any]],
) -> Dict[str, Any]:
    orig = list(original or [])
    rep = list(replay or [])
    first_tick = None
    first_behavior = None
    n = min(len(orig), len(rep))
    for index in range(n):
        left = _tick_status_map(orig[index])
        right = _tick_status_map(rep[index])
        if left != right:
            first_tick = getattr(rep[index], "tick", index)
            for name in sorted(set(left) | set(right)):
                if left.get(name) != right.get(name):
                    first_behavior = name
                    break
            break
    orig_bb = dict(getattr(orig[-1], "blackboard_state", None) or {}) if orig else {}
    rep_bb = dict(getattr(rep[-1], "blackboard_state", None) or {}) if rep else {}
    changed = sorted(k for k in set(orig_bb) | set(rep_bb) if orig_bb.get(k) != rep_bb.get(k))
    return {
        "first_divergence_tick": first_tick,
        "first_divergence_behavior": first_behavior,
        "changed_state_predicates": changed,
        "mission_divergence": None,
    }


def _initial_equivalence(request: CounterfactualReplayRequest) -> str:
    meta = request.metadata or {}
    bt_ok = request.original_bt is not None and meta.get("original_bt_source") in {
        "experiment_skeleton",
        "experiment_initial",
        "experiment_fixture",
    }
    world_ok = request.initial_state is not None and meta.get("initial_state_source") in {
        "experiment_fixture",
        "experiment_initial",
    }
    if request.original_bt is None or request.initial_state is None:
        return INIT_UNVERIFIED
    if bt_ok and world_ok:
        return INIT_VERIFIED
    if request.original_bt is not None and request.initial_state is not None:
        return INIT_PARTIAL
    return INIT_UNVERIFIED


def _runtime_to_outcome(kios_result: Optional[str]) -> str:
    key = str(kios_result or "").strip().lower()
    if key == "success":
        return OUTCOME_SUCCESS
    if key == "timeout":
        return OUTCOME_TIMEOUT
    if key in {"failure", "invalid", "error"}:
        return OUTCOME_FAILURE
    return OUTCOME_FAILURE


def replace_behavior_at_position(
    tree: Dict[str, Any],
    subject: str,
    subtree: Dict[str, Any],
    *,
    parent_hint: Optional[str] = None,
    child_index_hint: Optional[int] = None,
) -> Optional[Dict[str, Any]]:
    """Replace behavior unit A with inferred B at the same structural position.

    Exact-name identity preferred. Ambiguous multi-match without hints → None.
    Does not restore a reference tree.
    """
    path, reason = resolve_behavior_unit_path(
        tree,
        subject,
        parent_hint=parent_hint,
        child_index_hint=child_index_hint,
    )
    if path is None:
        return None
    applied = replace_at_path(tree, path, subtree)
    applied["resolve_reason"] = reason
    applied["constructed_from"] = "INFERRED_HYPOTHESIS"
    applied["not_planted_reference_restore"] = True
    applied["replaced_subject"] = subject
    applied["replacement_name"] = subtree.get("name")
    return applied


def remove_node_at_position(
    tree: Dict[str, Any],
    subject: str,
    *,
    parent_hint: Optional[str] = None,
    child_index_hint: Optional[int] = None,
) -> Optional[Dict[str, Any]]:
    """Remove exact Condition/node N from parent children by parent+index+name.

    Local structural mutation only — never restores a reference/clean tree.
    Rejects root removal and empty-parent outcomes.
    """
    path, reason = resolve_remove_target_path(
        tree,
        subject,
        parent_hint=parent_hint,
        child_index_hint=child_index_hint,
    )
    if path is None:
        return None
    try:
        applied = remove_at_path(tree, path)
    except ValueError:
        return None
    applied["resolve_reason"] = reason
    applied["constructed_from"] = "INFERRED_HYPOTHESIS"
    applied["not_planted_reference_restore"] = True
    applied["inferred_not_planted_restore"] = True
    applied["node_absent"] = True
    applied["not_force_success"] = True
    return applied


def _materialize_insert_or_replace_subtree(
    intervention: "ReplayIntervention",
    *,
    request_hypothesis_id: Optional[str] = None,
):
    """Build INSERT/REPLACE subtree via configured materializer mode.

    Default: EXISTING_MATERIALIZER (``build_inferred_behavior_subtree``).
    Optional: REGISTRY_TEMPLATE_MATERIALIZER after frozen intervention gate.
    Never searches alternate templates after a failed replay.
    """
    from bt_registry.semantic.template import (
        MATERIALIZER_EXISTING,
        MATERIALIZER_REGISTRY,
        get_template_materializer_mode,
    )
    from bt_registry.semantic.template_materializer import try_registry_materialize

    mode = get_template_materializer_mode()
    if mode == MATERIALIZER_EXISTING:
        schema = (
            str(intervention.subject)
            if intervention.kind == INT_INSERT_BEHAVIOR
            else str(intervention.replacement_behavior)
        )
        subtree = build_inferred_behavior_subtree(schema, intervention.binding)
        return subtree, None, MATERIALIZER_EXISTING

    subtree, audit, used = try_registry_materialize(
        intervention,
        mode=mode,
        request_hypothesis_id=request_hypothesis_id,
    )
    if subtree is not None:
        return subtree, audit, used
    if used == MATERIALIZER_EXISTING:
        # Pre-replay fallback only (REGISTRY_THEN_EXISTING).
        schema = (
            str(intervention.subject)
            if intervention.kind == INT_INSERT_BEHAVIOR
            else str(intervention.replacement_behavior)
        )
        existing = build_inferred_behavior_subtree(schema, intervention.binding)
        return existing, audit, MATERIALIZER_EXISTING
    return None, audit, MATERIALIZER_REGISTRY


class KIOSCounterfactualExecutor:
    """Apply ReplayIntervention to cloned KIOS skeletons/worlds and execute."""

    SUPPORTED = {
        INT_INSERT_BEHAVIOR,
        INT_REPLACE_BEHAVIOR,
        INT_REMOVE_NODE,
        INT_REBIND_PARAMETER,
        INT_STATE_INIT_REPAIR,
        INT_ENV_INIT_REPAIR,
        INT_ENSURE_STATE_BEFORE_BEHAVIOR,
        INT_REMOVE_EXECUTION_FAULT,
        INT_REMOVE_EFFECT_FAULT,
        INT_REACHABILITY,
        INT_ORDER,
    }

    def supports(self, intervention: ReplayIntervention) -> bool:
        if intervention.kind == INT_UNSUPPORTED:
            return False
        if intervention.kind in {INT_REACHABILITY, INT_ORDER}:
            from btrace.shared.sequence_order_intervention import has_executable_sequence_plan

            if has_executable_sequence_plan(intervention):
                return True
            if intervention.kind == INT_ORDER:
                return bool(intervention.producer and intervention.consumer)
            return bool((intervention.metadata or {}).get("sequence_control_context"))
        if intervention.kind == INT_INSERT_BEHAVIOR:
            if not intervention.insertion_before or not intervention.binding:
                return False
        if intervention.kind == INT_REPLACE_BEHAVIOR:
            if not intervention.subject or not intervention.replacement_behavior:
                return False
            if not intervention.binding:
                return False
            if any(
                x in (intervention.limitations or [])
                for x in (
                    "ungrounded_behavior_binding",
                    "target_A_is_condition_not_action",
                    "A_equals_B",
                    "ambiguous_target",
                )
            ):
                return False
        if intervention.kind == INT_REMOVE_NODE:
            if not intervention.subject:
                return False
            meta = intervention.metadata or {}
            if meta.get("parent_name") is None or meta.get("child_index") is None:
                if "AMBIGUOUS_STRUCTURAL_TARGET" in (intervention.limitations or []):
                    return False
            if any(
                x in (intervention.limitations or [])
                for x in (
                    "AMBIGUOUS_STRUCTURAL_TARGET",
                    "missing_target_node",
                    "remove_target_provenance_incomplete",
                )
            ):
                return False
        if intervention.kind == INT_REBIND_PARAMETER and not intervention.parameters:
            return False
        if intervention.kind in {INT_STATE_INIT_REPAIR, INT_ENV_INIT_REPAIR} and not intervention.state_key:
            return False
        if intervention.kind == INT_ENSURE_STATE_BEFORE_BEHAVIOR:
            if not intervention.state_key or not intervention.consumer:
                return False
            if "AMBIGUOUS_CONSUMER" in (intervention.limitations or []):
                return False
            if "known_committed_delete_explains_loss" in (intervention.limitations or []):
                return False
            write = attest_kios_state_writability(str(intervention.state_key))
            if write not in {"WRITABLE", "ENVIRONMENTAL_WRITABLE"}:
                return False
        return intervention.kind in self.SUPPORTED

    def execute(self, request: CounterfactualReplayRequest) -> ExecutableReplayResult:
        intervention = request.intervention
        result = ExecutableReplayResult(
            cause_id=request.cause_id,
            symbolic_evidence_method=request.symbolic_evidence_method,
            provenance=["KIOS_COUNTERFACTUAL_EXECUTOR", "EXECUTABLE_REPLAY"],
        )
        result.metadata["hypothesis_type"] = request.hypothesis_type
        result.metadata["intervention"] = intervention.to_dict()
        result.metadata["inferred_not_planted_restore"] = True
        if not self.supports(intervention):
            result.supported = False
            result.replay_validation = VAL_UNSUPPORTED
            result.limitations.extend(intervention.limitations or ["unsupported_kios_intervention"])
            if intervention.kind == INT_ORDER and not (
                (intervention.metadata or {}).get("executable_sequence_reorder")
            ):
                result.limitations.append("AMBIGUOUS_ORDER_REPAIR")
            if intervention.kind == INT_REACHABILITY and not (
                (intervention.metadata or {}).get("executable_sequence_reorder")
            ):
                result.limitations.append("no_concrete_structural_control_intervention")
            return result

        result.supported = True
        result.replay_started = True
        result.initial_state_equivalence = _initial_equivalence(request)
        if result.initial_state_equivalence == INIT_UNVERIFIED:
            result.replay_validation = VAL_INCONCLUSIVE
            result.limitations.append("unverified_initial_state_equivalence")
            return result
        if request.original_bt is None or request.initial_state is None:
            result.replay_validation = VAL_INCONCLUSIVE
            result.limitations.append("missing_original_bt_or_initial_state")
            return result

        # Deepcopy clones — never mutate the caller's original tree/world.
        original_bt_snapshot = copy.deepcopy(request.original_bt)
        original_world_snapshot = copy.deepcopy(request.initial_state)
        skeleton = clone_tree(request.original_bt)
        world = copy.deepcopy(request.initial_state)
        faults = deserialize_fault_kwargs((request.metadata or {}).get("fault_config"))
        if "exclude_node_types" in faults:
            exclude = list(faults.pop("exclude_node_types") or [])
        elif request.metadata and "exclude_node_types" in request.metadata:
            exclude = list(request.metadata.get("exclude_node_types") or [])
        else:
            exclude = []
        loop_max = int((request.execution_limits or {}).get("loop_max") or 40)
        applied_meta: Dict[str, Any] = {}

        try:
            if intervention.kind == INT_INSERT_BEHAVIOR:
                subtree, mat_audit, mat_mode = _materialize_insert_or_replace_subtree(
                    intervention,
                    request_hypothesis_id=request.hypothesis_id,
                )
                if subtree is None:
                    result.replay_validation = VAL_INCONCLUSIVE
                    if mat_audit is not None and mat_mode != "EXISTING_MATERIALIZER":
                        result.limitations.append("registry_template_materialization_failed")
                        result.limitations.extend(list(mat_audit.reasons or []))
                        result.metadata["template_materialization"] = mat_audit.to_dict()
                        # TEMPLATE_INVALID ≠ AC2 contradiction
                        result.metadata["template_vs_causal"] = "TEMPLATE_INVALID_OR_UNAVAILABLE"
                    else:
                        result.limitations.append("could_not_construct_inferred_subtree")
                    return result
                if mat_audit is not None:
                    result.metadata["template_materialization"] = mat_audit.to_dict()
                    result.metadata["materialization_source"] = mat_audit.materialization_source
                else:
                    result.metadata["materialization_source"] = "EXISTING_INFERRED"
                inserted = insert_before_dependency(
                    skeleton, str(intervention.insertion_before), subtree
                )
                if inserted is None:
                    result.replay_validation = VAL_INCONCLUSIVE
                    result.limitations.append("ambiguous_insertion_location")
                    return result
                # Structural location still comes from BTRACE intervention only.
                inserted = dict(inserted)
                inserted["constructed_from"] = (
                    "REGISTRY_TEMPLATE"
                    if mat_audit is not None
                    and mat_audit.materialization_source == "REGISTRY_TEMPLATE"
                    else "INFERRED_HYPOTHESIS"
                )
                result.insertion_context = inserted
                applied_meta = inserted
                result.intervention_applied = True
            elif intervention.kind == INT_REPLACE_BEHAVIOR:
                schema_b = str(intervention.replacement_behavior)
                subtree, mat_audit, mat_mode = _materialize_insert_or_replace_subtree(
                    intervention,
                    request_hypothesis_id=request.hypothesis_id,
                )
                if subtree is None:
                    result.replay_validation = VAL_INCONCLUSIVE
                    if mat_audit is not None and mat_mode != "EXISTING_MATERIALIZER":
                        result.limitations.append("registry_template_materialization_failed")
                        result.limitations.extend(list(mat_audit.reasons or []))
                        result.metadata["template_materialization"] = mat_audit.to_dict()
                        result.metadata["template_vs_causal"] = "TEMPLATE_INVALID_OR_UNAVAILABLE"
                    else:
                        result.limitations.append("could_not_construct_inferred_replacement")
                    return result
                if mat_audit is not None:
                    result.metadata["template_materialization"] = mat_audit.to_dict()
                    result.metadata["materialization_source"] = mat_audit.materialization_source
                else:
                    result.metadata["materialization_source"] = "EXISTING_INFERRED"
                meta = intervention.metadata or {}
                parent_hint = meta.get("parent_name") or meta.get("target_parent")
                child_hint = meta.get("child_index")
                if child_hint is None:
                    child_hint = meta.get("existing_child_index")
                role_ev = meta.get("role_evidence") if isinstance(meta.get("role_evidence"), Mapping) else {}
                if parent_hint is None and isinstance(role_ev, Mapping):
                    parent_hint = role_ev.get("parent_name")
                if child_hint is None and isinstance(role_ev, Mapping):
                    child_hint = role_ev.get("existing_child_index")
                # Registry supplies B subtree only; location from BTRACE metadata.
                replaced = replace_behavior_at_position(
                    skeleton,
                    str(intervention.subject),
                    subtree,
                    parent_hint=str(parent_hint) if parent_hint else None,
                    child_index_hint=int(child_hint) if child_hint is not None else None,
                )
                if replaced is None:
                    result.replay_validation = VAL_INCONCLUSIVE
                    result.limitations.append("ambiguous_or_missing_replace_target")
                    return result
                applied_meta = {
                    **replaced,
                    "existing_A": intervention.subject,
                    "replacement_B": schema_b,
                    "binding": dict(intervention.binding),
                    "hypothesis_id": meta.get("hypothesis_id") or request.hypothesis_id,
                    "required_predicate": meta.get("required_predicate"),
                    "consumer": meta.get("consumer") or intervention.consumer,
                    "role_evidence": role_ev or None,
                    "inferred_not_planted_restore": True,
                    "materialization_source": result.metadata.get(
                        "materialization_source", "EXISTING_INFERRED"
                    ),
                }
                result.insertion_context = applied_meta
                result.metadata["replace_context"] = applied_meta
                result.intervention_applied = True
            elif intervention.kind == INT_REMOVE_NODE:
                meta = intervention.metadata or {}
                parent_hint = meta.get("parent_name") or meta.get("target_parent")
                child_hint = meta.get("child_index")
                removed = remove_node_at_position(
                    skeleton,
                    str(intervention.subject),
                    parent_hint=str(parent_hint) if parent_hint else None,
                    child_index_hint=int(child_hint) if child_hint is not None else None,
                )
                if removed is None:
                    result.replay_validation = VAL_INCONCLUSIVE
                    result.limitations.append("ambiguous_or_missing_remove_target")
                    return result
                applied_meta = {
                    **removed,
                    "hypothesis_id": meta.get("hypothesis_id"),
                    "blocker_predicate": meta.get("blocker_predicate"),
                    "justification_status": meta.get("justification_status"),
                    "inferred_not_planted_restore": True,
                    "no_reference_tree": True,
                    "node_absent": True,
                    "not_force_success": True,
                    "original_world_unchanged": True,
                    "initial_world_unchanged": True,
                }
                result.insertion_context = applied_meta
                result.metadata["remove_context"] = applied_meta
                result.intervention_applied = True
            elif intervention.kind in {INT_ORDER, INT_REACHABILITY}:
                from btrace.shared.sequence_order_intervention import (
                    apply_sequence_reorder_plan,
                    enrich_intervention_with_sequence_plan,
                    has_executable_sequence_plan,
                    plan_order_intervention,
                    plan_reachability_sequence_intervention,
                )

                structure_map = (request.metadata or {}).get("structure_map")
                enriched = enrich_intervention_with_sequence_plan(
                    intervention,
                    hyp_type=request.hypothesis_type,
                    tree=skeleton,
                    structure_map=structure_map,
                    control_context=(intervention.metadata or {}).get("sequence_control_context"),
                )
                if not has_executable_sequence_plan(enriched):
                    if intervention.kind == INT_ORDER:
                        plan = plan_order_intervention(enriched, tree=skeleton, structure_map=structure_map)
                    else:
                        plan = plan_reachability_sequence_intervention(
                            enriched,
                            tree=skeleton,
                            structure_map=structure_map,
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
                            limitations=[x for x in (enriched.limitations or []) if x != "requires_concrete_structural_control_intervention"],
                            provenance=list(enriched.provenance or []),
                            metadata=meta,
                        )
                if not has_executable_sequence_plan(enriched):
                    result.replay_validation = VAL_INCONCLUSIVE
                    result.limitations.append("no_executable_sequence_reorder_plan")
                    return result
                skeleton, applied_meta = apply_sequence_reorder_plan(skeleton, enriched.metadata)
                applied_meta["intervention_kind"] = intervention.kind
                applied_meta["bt_unchanged"] = False
                applied_meta["same_world_initial_state"] = True
                result.insertion_context = applied_meta
                result.metadata["sequence_reorder_context"] = applied_meta
                result.intervention_applied = True
            elif intervention.kind == INT_REBIND_PARAMETER:
                meta_rb = dict(intervention.metadata or {})
                mutation = apply_counterfactual_intervention(
                    skeleton,
                    ReplayIntervention(
                        kind=intervention.kind,
                        subject=intervention.subject,
                        parameters=intervention.parameters,
                        observed_binding=intervention.observed_binding,
                        metadata=meta_rb,
                    ),
                )
                if mutation.status == MUTATION_AMBIGUOUS:
                    result.replay_validation = VAL_INCONCLUSIVE
                    result.limitations.append(MUTATION_AMBIGUOUS)
                    result.metadata["mutation_provenance"] = mutation.integrity_diff
                    return result
                if mutation.status == MUTATION_NOT_EXECUTABLE or not mutation.mutation_applied:
                    result.replay_validation = VAL_INCONCLUSIVE
                    result.limitations.extend(
                        mutation.limitations or [MUTATION_NOT_EXECUTABLE]
                    )
                    result.metadata["mutation_provenance"] = mutation.integrity_diff
                    return result
                skeleton.clear()
                skeleton.update(mutation.mutated_tree)
                applied_meta = dict(mutation.after_state.get("applied") or {})
                applied_meta["mutation_integrity"] = mutation.integrity_diff
                applied_meta["source_tree_hash"] = tree_content_hash(original_bt_snapshot)
                applied_meta["counterfactual_tree_hash"] = mutation.validation_metadata.get(
                    "counterfactual_tree_hash"
                )
                result.intervention_applied = True
            elif intervention.kind in {INT_STATE_INIT_REPAIR, INT_ENV_INIT_REPAIR}:
                world = apply_state_key(world, str(intervention.state_key), intervention.state_value)
                applied_meta = {
                    "kind": intervention.kind,
                    "state_key": intervention.state_key,
                    "state_value": intervention.state_value,
                    "bt_unchanged": True,
                }
                # If a persistent remover undoes the repaired predicate, disable it
                # as the runtime implementation of keeping State(q)=required.
                key = str(intervention.state_key)
                kept = []
                removed = []
                for fault in faults.get("persistent_removals") or []:
                    if getattr(fault, "key", None) == key:
                        removed.append(key)
                    else:
                        kept.append(fault)
                if removed:
                    faults["persistent_removals"] = kept
                    applied_meta["disabled_persistent_removals_for_state_repair"] = removed
                    result.limitations.append(
                        "disabled_persistent_removal_to_preserve_repaired_state"
                    )
                result.intervention_applied = True
            elif intervention.kind == INT_ENSURE_STATE_BEFORE_BEHAVIOR:
                # Do NOT mutate initial world — schedule one-shot before consumer.
                write = attest_kios_state_writability(str(intervention.state_key))
                hook = EnsureStateBeforeBehaviorHook(
                    consumer_name=str(intervention.consumer),
                    state_key=str(intervention.state_key),
                    state_value=intervention.state_value
                    if intervention.state_value is not None
                    else True,
                )
                faults.setdefault("ensure_before_behaviors", [])
                faults["ensure_before_behaviors"] = list(
                    faults.get("ensure_before_behaviors") or []
                ) + [hook]
                applied_meta = {
                    "kind": INT_ENSURE_STATE_BEFORE_BEHAVIOR,
                    "state_key": intervention.state_key,
                    "state_value": intervention.state_value,
                    "consumer": intervention.consumer,
                    "temporal_anchor": "BEFORE_BEHAVIOR",
                    "writability_attestation": write,
                    "bt_unchanged": True,
                    "initial_world_unchanged": True,
                    "one_shot": True,
                    "last_true_tick": (intervention.metadata or {}).get("last_true_tick"),
                    "first_false_tick": (intervention.metadata or {}).get(
                        "first_false_tick"
                    ),
                    "hypothesis_id": (intervention.metadata or {}).get("hypothesis_id"),
                }
                # Do NOT disable remove_predicates / persistent removals — one-shot
                # semantics: if mechanism re-clears q, replay may fail (valid AC2).
                result.intervention_applied = True
            elif intervention.kind == INT_REMOVE_EXECUTION_FAULT:
                before = list(faults.get("block_actions") or [])
                kept = [f for f in before if not _fault_matches(f.action, intervention.subject)]
                if len(kept) == len(before):
                    result.replay_validation = VAL_UNSUPPORTED
                    result.limitations.append("no_matching_block_or_fault_injector")
                    result.limitations.append("refusing_to_force_node_status_success")
                    return result
                faults["block_actions"] = kept
                applied_meta = {
                    "removed_block_actions": [f.action for f in before if f not in kept]
                }
                result.intervention_applied = True
            elif intervention.kind == INT_REMOVE_EFFECT_FAULT:
                before = list(faults.get("null_effect_actions") or [])
                kept = [f for f in before if not _fault_matches(f.action, intervention.subject)]
                if len(kept) == len(before):
                    result.replay_validation = VAL_UNSUPPORTED
                    result.limitations.append("no_matching_null_effect_injector")
                    result.limitations.append("refusing_to_force_mission_predicate")
                    return result
                faults["null_effect_actions"] = kept
                applied_meta = {
                    "removed_null_effect_actions": [f.action for f in before if f not in kept]
                }
                result.intervention_applied = True
            else:
                result.replay_validation = VAL_UNSUPPORTED
                return result
        except Exception as exc:
            result.replay_validation = "EXECUTION_ERROR"
            result.limitations.append(f"intervention_error:{type(exc).__name__}:{exc}")
            return result

        # Immutability: originals must be unchanged after clone surgery.
        if original_bt_snapshot != request.original_bt:
            result.replay_validation = "EXECUTION_ERROR"
            result.limitations.append("original_bt_mutated")
            return result
        if original_world_snapshot != request.initial_state:
            result.replay_validation = "EXECUTION_ERROR"
            result.limitations.append("original_world_mutated")
            return result

        try:
            run = run_kios_skeleton(
                skeleton,
                world,
                loop_max=loop_max,
                exclude_node_types=exclude,
                **faults,
            )
        except Exception as exc:
            result.replay_validation = "EXECUTION_ERROR"
            result.limitations.append(f"runtime_error:{type(exc).__name__}:{exc}")
            return result

        if intervention.kind == INT_ENSURE_STATE_BEFORE_BEHAVIOR:
            hooks = list(faults.get("ensure_before_behaviors") or [])
            applied_meta["hook_applied"] = any(getattr(h, "applied", False) for h in hooks)
            applied_meta["hook_nodes"] = [
                getattr(h, "applied_on_node", None) for h in hooks if getattr(h, "applied", False)
            ]
            if not applied_meta["hook_applied"]:
                result.limitations.append("before_behavior_hook_never_fired")

        result.replay_completed = True
        result.execution_trace = list(run.tick_records)
        runtime_outcome, termination = _kios_runtime_evidence(run.result)
        result.runtime_outcome = runtime_outcome or _runtime_to_outcome(run.result)
        goals = list((request.mission_specification or {}).get("goal_predicates") or [])
        structured = default_outcome_evaluator().evaluate(
            MissionOutcomeInputs(
                tick_records=list(run.tick_records),
                structure_map=run.structure_map,
                root_node_name=structural_root_name(run.structure_map),
                goal_predicates=goals or None,
                termination_status=termination,
            )
        )
        result.btrace_outcome = structured.outcome
        replay_mission = result.runtime_outcome
        if replay_mission == OUTCOME_TIMEOUT:
            result.mission_outcome = OUTCOME_TIMEOUT
        else:
            result.mission_outcome = structured.outcome or replay_mission
        result.outcome_alignment = result.runtime_outcome == result.btrace_outcome or (
            result.runtime_outcome == OUTCOME_TIMEOUT and result.btrace_outcome == OUTCOME_FAILURE
        )
        original = str((request.metadata or {}).get("original_mission_outcome") or OUTCOME_FAILURE)
        comparison = compare_traces(
            (request.metadata or {}).get("original_tick_records"),
            run.tick_records,
        )
        result.first_divergence_tick = comparison.get("first_divergence_tick")
        result.first_divergence_behavior = comparison.get("first_divergence_behavior")
        result.changed_state_predicates = list(comparison.get("changed_state_predicates") or [])
        result.mission_divergence = original != result.mission_outcome
        result.state_changes = {
            "final_world": run.world_state,
            "applied": applied_meta,
        }
        result.metadata["kios_result"] = run.result
        result.metadata["tick_count"] = run.tick_count
        result.metadata["applied"] = applied_meta
        result.metadata["execution_mode"] = "COUNTERFACTUAL_REPLAY"
        validation, conflict = classify_replay_outcome(
            original_outcome=original,
            replay_outcome=result.mission_outcome
            if result.mission_outcome != OUTCOME_TIMEOUT
            else OUTCOME_TIMEOUT,
            intervention_applied=result.intervention_applied,
            initial_state_equivalence=result.initial_state_equivalence,
            supported=True,
            completed=True,
        )
        result.replay_validation = validation
        result.symbolic_replay_conflict = conflict
        if result.initial_state_equivalence == INIT_PARTIAL:
            result.limitations.append("initial_state_partially_verified")
        return result
