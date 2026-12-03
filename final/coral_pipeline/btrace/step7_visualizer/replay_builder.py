from __future__ import annotations

from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from btrace.shared.data_types import CausalityResult, FailureNode, MissionExplanation, TickRecord

_ALLOWED_STATUS = {"SUCCESS", "FAILURE", "RUNNING"}


def _normalize_status(value: Any) -> str:
    if value is None:
        return "UNKNOWN"
    if hasattr(value, "name"):
        value = value.name
    status = str(value).upper()
    if status in _ALLOWED_STATUS:
        return status
    return "UNKNOWN"


def _to_jsonable(value: Any) -> Any:
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, dict):
        return {str(k): _to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_to_jsonable(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def _normalize_node_type(value: Optional[str]) -> str:
    if not value:
        return "Unknown"
    text = str(value)
    for suffix in ("Node", "Behaviour", "Behavior"):
        if text.endswith(suffix):
            text = text[: -len(suffix)]
    return text


def _iter_parents(structure_map: Dict[str, FailureNode]) -> Iterable[Tuple[str, Optional[str], Optional[str]]]:
    for fn in structure_map.values():
        if fn.parent_name:
            yield fn.parent_name, fn.parent_type, fn.node_name


def build_replay_payload(
    *,
    tick_records: List[TickRecord],
    structure_map: Dict[str, FailureNode],
    explanation: Optional[MissionExplanation] = None,
    causality_results: Optional[List[CausalityResult]] = None,
    chain_ordering: Any = None,
    merit: Any = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Build a replay payload from stored BTrace outputs.

    The payload is intentionally framework-agnostic (no py_trees UUID dependency):
    it can be rendered post-hoc from JSON artifacts alone.
    """
    nodes: Dict[str, Dict[str, Any]] = {}

    # 1) Leaf nodes from structure_map
    for name, fn in structure_map.items():
        nodes[name] = {
            "name": name,
            "parent": fn.parent_name,
            "type": _normalize_node_type(fn.node_type),
            "depth": fn.depth,
            "child_index": fn.child_index,
        }

    # 2) Composite parents from structure_map back-references
    parent_depths: Dict[str, int] = {}
    for parent_name, parent_type, child_name in _iter_parents(structure_map):
        if parent_name not in nodes:
            child_depth = nodes.get(child_name, {}).get("depth", 1)
            parent_depths[parent_name] = min(parent_depths.get(parent_name, child_depth - 1), child_depth - 1)
            nodes[parent_name] = {
                "name": parent_name,
                "parent": None,
                "type": _normalize_node_type(parent_type),
                "depth": parent_depths[parent_name],
                "child_index": 0,
            }

    # 3) Use control-flow data to fill composite-parent relationships and types
    for rec in tick_records:
        for flow in rec.control_flow:
            cname = flow.composite_name
            if cname not in nodes:
                nodes[cname] = {
                    "name": cname,
                    "parent": None,
                    "type": _normalize_node_type(flow.composite_type),
                    "depth": 0,
                    "child_index": 0,
                }
            else:
                if nodes[cname].get("type") in ("Unknown", "Action"):
                    nodes[cname]["type"] = _normalize_node_type(flow.composite_type)
            for idx, child in enumerate(flow.children):
                if child not in nodes:
                    nodes[child] = {
                        "name": child,
                        "parent": cname,
                        "type": "Unknown",
                        "depth": nodes[cname]["depth"] + 1,
                        "child_index": idx,
                    }
                else:
                    if not nodes[child].get("parent"):
                        nodes[child]["parent"] = cname
                    if nodes[child].get("depth", 0) <= nodes[cname]["depth"]:
                        nodes[child]["depth"] = nodes[cname]["depth"] + 1
                    if nodes[child].get("child_index", 0) == 0 and idx > 0:
                        nodes[child]["child_index"] = idx

    # 4) Infer missing depth from parent pointers
    changed = True
    while changed:
        changed = False
        for item in nodes.values():
            parent = item.get("parent")
            if not parent or parent not in nodes:
                continue
            expected = int(nodes[parent].get("depth", 0)) + 1
            if item.get("depth") != expected:
                item["depth"] = expected
                changed = True

    # 5) Build tick frames
    frames: List[Dict[str, Any]] = []
    for rec in sorted(tick_records, key=lambda r: r.tick):
        status_by_node: Dict[str, str] = {}
        for event in rec.node_events:
            status_by_node[event.node_name] = _normalize_status(event.status)
            if event.node_name not in nodes:
                nodes[event.node_name] = {
                    "name": event.node_name,
                    "parent": None,
                    "type": _normalize_node_type(event.node_type),
                    "depth": 0,
                    "child_index": 0,
                }
            elif nodes[event.node_name].get("type") in ("Unknown",):
                nodes[event.node_name]["type"] = _normalize_node_type(event.node_type)
        failed_children: Dict[str, str] = {}
        for flow in rec.control_flow:
            status_by_node[flow.composite_name] = _normalize_status(flow.final_status)
            if flow.failed_child:
                failed_children[flow.composite_name] = flow.failed_child
        frames.append(
            {
                "tick": rec.tick,
                "nodes": status_by_node,
                "failed_children": failed_children,
                "blackboard_updates": _to_jsonable(rec.blackboard_updates),
                "blackboard_reads": _to_jsonable(rec.blackboard_reads),
                "blackboard_state": _to_jsonable(rec.blackboard_state),
            }
        )

    # 6) Causal overlay
    root_cause: Optional[str] = None
    if explanation and explanation.root_cause:
        root_cause = str(explanation.root_cause.get("node_name"))

    causal_chain: List[List[str]] = []
    if explanation:
        for link in explanation.causal_chain:
            src = link.get("from_node")
            dst = link.get("to_node")
            if isinstance(src, str) and isinstance(dst, str):
                causal_chain.append([src, dst])

    responsibility: Dict[str, float] = {}
    for r in causality_results or []:
        if r.is_actual_cause:
            responsibility[r.node_name] = float(r.responsibility)

    # 7) Final deterministic sort
    tree_structure = sorted(
        nodes.values(),
        key=lambda n: (int(n.get("depth", 0)), str(n.get("parent") or ""), int(n.get("child_index", 0)), str(n["name"])),
    )

    return {
        "metadata": metadata or {},
        "tree_structure": tree_structure,
        "frames": frames,
        "root_cause": root_cause,
        "causal_chain": causal_chain,
        "responsibility": responsibility,
        "merit_composite": float(getattr(merit, "composite", 0.0)) if merit is not None else None,
        "chain_ordering": _to_jsonable(chain_ordering) if chain_ordering is not None else None,
        "frame_count": len(frames),
        "max_tick": max((f["tick"] for f in frames), default=0),
    }


def write_replay_json(payload: Dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        __import__("json").dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
