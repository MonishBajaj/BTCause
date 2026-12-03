"""Structural sequence ordering candidates from producer/consumer dependencies.

Infers BEHAVIOR ordering from ordinary contracts + BT structure + runtime state.
Never consults reference trees, oracles, or planted mutation metadata.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from btrace.shared.data_types import FailureNode
from btrace.shared.domain_catalogue import ground_behavior, parse_term
from btrace.shared.state_model import EFFECT_ADD, EFFECT_DELETE, eq_true
from btrace.shared.semantic_index import predicate_holds

DEPENDENCY_PRODUCES_REQUIREMENT = "PRODUCES_REQUIREMENT"
DEPENDENCY_DELETES_REQUIREMENT = "DELETES_REQUIREMENT"

ORDER_PRODUCER_BEFORE_CONSUMER = "PRODUCER_BEFORE_CONSUMER"
ORDER_CONSUMER_BEFORE_DELETER = "CONSUMER_BEFORE_DELETER"


def _action_schema(name: Optional[str]) -> Optional[str]:
    if not name:
        return None
    text = re.sub(r"@(\d+(?:/\d+)*)$", "", str(name))
    if text.startswith("action:"):
        body = text.split(":", 1)[1].strip()
        return body.split("(", 1)[0].strip()
    if text.startswith("selector:") or text.startswith("sequence:"):
        body = text.split(":", 1)[1].strip()
        return body.split("(", 1)[0].strip()
    if "(" in text:
        return text.split("(", 1)[0].strip()
    return text


def _action_args(name: Optional[str]) -> List[str]:
    if not name:
        return []
    text = re.sub(r"@(\d+(?:/\d+)*)$", "", str(name))
    if "(" not in text:
        return []
    m = re.search(r"\((.*)\)\s*$", text)
    if m is None:
        return []
    return [a.strip() for a in m.group(1).split(",") if a.strip()]


def _sequence_ancestors(
    structure_map: Mapping[str, FailureNode], node_name: str
) -> List[str]:
    out: List[str] = []
    seen: Set[str] = set()
    cur: Optional[str] = node_name
    while cur and cur not in seen:
        seen.add(cur)
        node = structure_map.get(cur)
        if node is None:
            break
        parent = node.parent_name
        if parent and str(parent).startswith("sequence:"):
            out.append(parent)
        cur = parent
    return out


def _branch_child_under_parent(
    structure_map: Mapping[str, FailureNode], node_name: str, parent_name: str
) -> Optional[Tuple[int, str]]:
    """Return (child_index, direct_child_name) of the branch containing node under parent."""
    cur: Optional[str] = node_name
    seen: Set[str] = set()
    while cur and cur not in seen:
        seen.add(cur)
        node = structure_map.get(cur)
        if node is None:
            return None
        if node.parent_name == parent_name:
            return (int(node.child_index or 0), cur)
        cur = node.parent_name
    return None


def _action_in_subtree(
    structure_map: Mapping[str, FailureNode], root_name: str
) -> Optional[str]:
    """Deepest/last action node under root_name (inclusive)."""
    children: Dict[str, List[str]] = {}
    for name, node in structure_map.items():
        parent = node.parent_name
        if parent:
            children.setdefault(parent, []).append(name)
    actions: List[Tuple[int, str]] = []

    def walk(nid: str, depth: int) -> None:
        node = structure_map.get(nid)
        if node is None:
            return
        nname = str(nid)
        if nname.startswith("action:") or str(node.node_type or "") in {"Action", "action"}:
            actions.append((depth * 1000 + int(node.child_index or 0), nname))
        for child in sorted(
            children.get(nid, []),
            key=lambda c: int((structure_map.get(c).child_index if structure_map.get(c) else 0) or 0),
        ):
            walk(child, depth + 1)

    walk(root_name, 0)
    if not actions:
        # root itself may be selector; also try direct name as action
        node = structure_map.get(root_name)
        if node and (
            str(root_name).startswith("action:")
            or str(node.node_type or "") in {"Action", "action"}
        ):
            return root_name
        return None
    actions.sort(key=lambda row: row[0])
    return actions[-1][1]


def _binding_for_action(action_name: str, domain_catalogue: Any) -> Tuple[Optional[str], Dict[str, Any]]:
    schema = _action_schema(action_name)
    if not schema:
        return None, {}
    names: List[str] = []
    if domain_catalogue is not None and hasattr(domain_catalogue, "get_behavior"):
        entry = domain_catalogue.get_behavior(schema)
        if entry is not None:
            names = list(getattr(entry, "parameter_schema", None) or [])
    args = _action_args(action_name)
    if not names:
        names = [f"arg{i}" for i in range(len(args))]
    binding = {str(names[i]): args[i] for i in range(min(len(names), len(args)))}
    return schema, binding


def _provides_predicate(
    schema: str,
    binding: Mapping[str, Any],
    req_key: str,
    domain_catalogue: Any,
    *,
    polarity: str = EFFECT_ADD,
) -> bool:
    if domain_catalogue is None or not hasattr(domain_catalogue, "get_behavior"):
        return False
    entry = domain_catalogue.get_behavior(schema)
    if entry is None:
        return False
    grounded = ground_behavior(entry, dict(binding))
    for effect in grounded.provides or []:
        if str(effect.polarity) != polarity:
            continue
        if str(effect.key) == req_key:
            return True
    return False


def _requires_predicate(
    schema: str,
    binding: Mapping[str, Any],
    req_key: str,
    domain_catalogue: Any,
) -> bool:
    if domain_catalogue is None or not hasattr(domain_catalogue, "get_behavior"):
        return False
    entry = domain_catalogue.get_behavior(schema)
    if entry is None:
        return False
    grounded = ground_behavior(entry, dict(binding))
    for pred in grounded.requires or []:
        if str(pred.key) == req_key:
            return True
    return False


def _producer_depends_on_consumer_effects(
    producer_schema: str,
    producer_binding: Mapping[str, Any],
    consumer_schema: Optional[str],
    consumer_binding: Mapping[str, Any],
    domain_catalogue: Any,
) -> bool:
    """True if proposed producer requires an ADD effect of the consumer.

    Blocks false \"producer-after-consumer\" ordering when the later behavior
    restores a resource only after consuming the earlier behavior's products
    (e.g. place provides is_empty but requires hold(tool, part) from pick_up).
    """
    if not producer_schema or not consumer_schema:
        return False
    if domain_catalogue is None or not hasattr(domain_catalogue, "get_behavior"):
        return False
    prod_entry = domain_catalogue.get_behavior(producer_schema)
    cons_entry = domain_catalogue.get_behavior(consumer_schema)
    if prod_entry is None or cons_entry is None:
        return False
    prod = ground_behavior(prod_entry, dict(producer_binding))
    cons = ground_behavior(cons_entry, dict(consumer_binding))
    consumer_adds = {
        str(e.key)
        for e in (cons.provides or [])
        if str(e.polarity) == EFFECT_ADD
    }
    if not consumer_adds:
        return False
    for pred in prod.requires or []:
        if str(pred.key) in consumer_adds:
            return True
    return False


def find_structural_sequence_ordering_candidates(
    *,
    structure_map: Mapping[str, FailureNode],
    domain_catalogue: Any,
    req_key: str,
    consumer_name: str,
    consumer_tick: Optional[int],
    state_view: Any,
    absent_state_means: str = "UNAVAILABLE",
) -> List[Dict[str, Any]]:
    """Return ordering candidate dicts for producer-after-consumer under one Sequence.

    Pattern PRODUCES_REQUIREMENT:
      later sibling provides q; earlier sibling consumes q; q unsatisfied at failure.
    """
    if not req_key or not consumer_name or consumer_name not in structure_map:
        return []

    # q must be unsatisfied / unestablished at consumer tick
    ticks = list(state_view.ticks()) if state_view is not None else []
    use_tick = int(consumer_tick) if consumer_tick is not None else (ticks[-1] if ticks else 0)
    if state_view is not None:
        if state_view.exists(req_key, use_tick):
            holds = predicate_holds(eq_true(req_key), True, state_view.value(req_key, use_tick))
            if holds is True:
                return []
        elif absent_state_means == "FALSE":
            pass  # treat absent as false → ok for ordering
        # UNAVAILABLE / false → continue

    candidates: List[Dict[str, Any]] = []
    for seq_name in _sequence_ancestors(structure_map, consumer_name):
        branch = _branch_child_under_parent(structure_map, consumer_name, seq_name)
        if branch is None:
            continue
        consumer_idx, consumer_branch = branch
        # Collect sibling branches
        siblings: List[Tuple[int, str]] = []
        for name, node in structure_map.items():
            if node.parent_name == seq_name:
                siblings.append((int(node.child_index or 0), name))
        siblings.sort(key=lambda row: (row[0], row[1]))

        consumer_action = _action_in_subtree(structure_map, consumer_branch)
        if consumer_action is None:
            # precondition itself: use enclosing action in same sequence as consumer
            parent = structure_map[consumer_name].parent_name
            if parent:
                consumer_action = _action_in_subtree(structure_map, parent)
        consumer_schema, consumer_binding = _binding_for_action(
            consumer_action or consumer_name, domain_catalogue
        )

        # Verify consumer requires q (or consumer is the precondition checking q)
        consumer_checks_q = False
        if str(consumer_name).startswith("precondition:") or str(consumer_name).startswith("target:"):
            pred = str(consumer_name).split(":", 1)[1].strip()
            consumer_checks_q = pred == req_key
        if consumer_schema and consumer_binding:
            consumer_checks_q = consumer_checks_q or _requires_predicate(
                consumer_schema, consumer_binding, req_key, domain_catalogue
            )
        if not consumer_checks_q and not (
            str(consumer_name).startswith("precondition:") and req_key in str(consumer_name)
        ):
            # still allow if gap consumer literally is the failed precondition for req_key
            if not (str(consumer_name).endswith(req_key) or req_key in str(consumer_name)):
                continue

        for sib_idx, sib_name in siblings:
            if sib_idx <= consumer_idx:
                continue  # only producers that appear *after* consumer structurally
            producer_action = _action_in_subtree(structure_map, sib_name)
            if not producer_action:
                continue
            prod_schema, prod_binding = _binding_for_action(producer_action, domain_catalogue)
            if not prod_schema or not prod_binding:
                continue
            if not _provides_predicate(
                prod_schema, prod_binding, req_key, domain_catalogue, polarity=EFFECT_ADD
            ):
                continue
            # Reject cyclic producer/consumer pairs (later sibling cannot validly
            # precede the consumer when it depends on the consumer's ADD effects).
            if _producer_depends_on_consumer_effects(
                prod_schema,
                prod_binding,
                consumer_schema,
                consumer_binding,
                domain_catalogue,
            ):
                continue
            # Unique grounded producer for this q after consumer
            candidates.append(
                {
                    "dependency_type": DEPENDENCY_PRODUCES_REQUIREMENT,
                    "dependency_predicate": req_key,
                    "behavior_a": producer_action,  # should come first
                    "behavior_b": consumer_action or consumer_name,
                    "behavior_a_schema": prod_schema,
                    "behavior_b_schema": consumer_schema or _action_schema(consumer_name),
                    "behavior_a_path": sib_name,
                    "behavior_b_path": consumer_branch,
                    "parent": seq_name,
                    "behavior_a_child_index": sib_idx,
                    "behavior_b_child_index": consumer_idx,
                    "observed_relative_order": f"{consumer_action or consumer_name} BEFORE {producer_action}",
                    "required_relative_order": f"{producer_action} BEFORE {consumer_action or consumer_name}",
                    "required_order_kind": ORDER_PRODUCER_BEFORE_CONSUMER,
                    "producer_binding": dict(prod_binding),
                    "consumer_binding": dict(consumer_binding),
                    "no_reference_tree": True,
                    "intervention_supported": False,
                    "note": "structural_sequence_producer_after_consumer",
                }
            )
        # Only use nearest sequence with hits
        if candidates:
            break
    return candidates


def find_structural_deleter_before_consumer_candidates(
    *,
    structure_map: Mapping[str, FailureNode],
    domain_catalogue: Any,
    req_key: str,
    consumer_name: str,
    consumer_tick: Optional[int],
    state_view: Any,
) -> List[Dict[str, Any]]:
    """DELETE-before-consumer: earlier sibling deletes q; later sibling requires q; q was true then false."""
    if not req_key or not consumer_name or consumer_name not in structure_map:
        return []
    ticks = list(state_view.ticks()) if state_view is not None else []
    use_tick = int(consumer_tick) if consumer_tick is not None else (ticks[-1] if ticks else 0)
    # Require q previously true somewhere before consumer tick
    was_true = False
    if state_view is not None:
        for t in ticks:
            if t > use_tick:
                break
            if state_view.exists(req_key, t) and state_view.value(req_key, t) is True:
                was_true = True
                break
    if not was_true:
        return []
    if state_view is not None and state_view.exists(req_key, use_tick):
        if state_view.value(req_key, use_tick) is True:
            return []

    candidates: List[Dict[str, Any]] = []
    for seq_name in _sequence_ancestors(structure_map, consumer_name):
        branch = _branch_child_under_parent(structure_map, consumer_name, seq_name)
        if branch is None:
            continue
        consumer_idx, consumer_branch = branch
        consumer_action = _action_in_subtree(structure_map, consumer_branch)
        if consumer_action is None:
            parent = structure_map[consumer_name].parent_name
            if parent:
                consumer_action = _action_in_subtree(structure_map, parent)
        consumer_schema, consumer_binding = _binding_for_action(
            consumer_action or consumer_name, domain_catalogue
        )
        siblings: List[Tuple[int, str]] = []
        for name, node in structure_map.items():
            if node.parent_name == seq_name:
                siblings.append((int(node.child_index or 0), name))
        siblings.sort(key=lambda row: (row[0], row[1]))
        for sib_idx, sib_name in siblings:
            if sib_idx >= consumer_idx:
                continue
            deleter_action = _action_in_subtree(structure_map, sib_name)
            if not deleter_action:
                continue
            del_schema, del_binding = _binding_for_action(deleter_action, domain_catalogue)
            if not del_schema:
                continue
            if not _provides_predicate(
                del_schema, del_binding, req_key, domain_catalogue, polarity=EFFECT_DELETE
            ):
                continue
            # Consumer should require q
            if consumer_schema and consumer_binding:
                if not _requires_predicate(
                    consumer_schema, consumer_binding, req_key, domain_catalogue
                ):
                    if req_key not in str(consumer_name):
                        continue
            candidates.append(
                {
                    "dependency_type": DEPENDENCY_DELETES_REQUIREMENT,
                    "dependency_predicate": req_key,
                    "behavior_a": consumer_action or consumer_name,
                    "behavior_b": deleter_action,
                    "behavior_a_schema": consumer_schema or _action_schema(consumer_name),
                    "behavior_b_schema": del_schema,
                    "behavior_a_path": consumer_branch,
                    "behavior_b_path": sib_name,
                    "parent": seq_name,
                    "behavior_a_child_index": consumer_idx,
                    "behavior_b_child_index": sib_idx,
                    "observed_relative_order": f"{deleter_action} BEFORE {consumer_action or consumer_name}",
                    "required_relative_order": f"{consumer_action or consumer_name} BEFORE {deleter_action}",
                    "required_order_kind": ORDER_CONSUMER_BEFORE_DELETER,
                    "producer_binding": dict(del_binding),
                    "consumer_binding": dict(consumer_binding),
                    "no_reference_tree": True,
                    "intervention_supported": False,
                    "note": "structural_sequence_deleter_before_consumer",
                }
            )
        if candidates:
            break
    return candidates
