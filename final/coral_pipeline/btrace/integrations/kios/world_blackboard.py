"""
KIOS world state (``objects`` / ``constraints`` / ``relations``) as a BTrace blackboard.

BTrace treats the blackboard as a flat ``key -> value`` store and derives dataflow
(provenance) from writes and reads of those keys.  The key spelling here is the same
predicate spelling KIOS uses inside node names, so a condition node called
``precondition: is_empty(clampgripper)`` reads exactly the key ``is_empty(clampgripper)``.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Optional

from btrace.shared.data_types import BlackboardDelta

Blackboard = Dict[str, Any]


def predicate_key(predicate: str, *args: Optional[str]) -> str:
    params = [str(a) for a in args if a is not None and str(a) != ""]
    return f"{predicate}({', '.join(params)})"


def object_property_key(prop: Any) -> str:
    """Key for a KIOS ``ObjectProperty`` (duck-typed; also accepts a dict)."""
    if isinstance(prop, Mapping):
        name = prop.get("property_name")
        obj = prop.get("object_name")
        value = prop.get("property_value")
    else:
        name = getattr(prop, "property_name", None)
        obj = getattr(prop, "object_name", None)
        value = getattr(prop, "property_value", None)
    return predicate_key(str(name), obj, value)


def object_property_status(prop: Any) -> bool:
    if isinstance(prop, Mapping):
        return bool(prop.get("status", True))
    return bool(getattr(prop, "status", True))


def world_to_blackboard(
    world_state: Mapping[str, Any],
    *,
    include_constraints: bool = True,
) -> Blackboard:
    """Flatten a KIOS world-state JSON into ``predicate(args) -> True`` entries.

    Constraints are static capability edges; they are included by default because
    condition nodes such as ``can_manipulate(clampgripper, gear1)`` read them.
    """
    out: Blackboard = {}
    for obj in world_state.get("objects") or []:
        name = obj.get("name")
        for prop in obj.get("properties") or []:
            out[predicate_key(str(prop), name)] = True
    for rel in world_state.get("relations") or []:
        out[predicate_key(str(rel.get("name")), rel.get("source"), rel.get("target"))] = True
    if include_constraints:
        for con in world_state.get("constraints") or []:
            out[predicate_key(str(con.get("name")), con.get("source"), con.get("target"))] = True
    return out


def blackboard_deltas(
    tick: int,
    before: Optional[Mapping[str, Any]],
    after: Mapping[str, Any],
    *,
    writer_lookup: Optional[Mapping[str, str]] = None,
) -> List[BlackboardDelta]:
    """Diff two blackboards into BTrace deltas.

    ``writer_lookup`` maps a blackboard key to the node that declares it as a write,
    which is what :func:`btrace.step1_tick_capture.structure_extractor.build_provenance_edges`
    needs to link a writing action to a later reading condition.
    """
    if before is None:
        return []
    prev = dict(before)
    curr = dict(after)
    out: List[BlackboardDelta] = []
    for key in sorted(set(curr) - set(prev)):
        out.append(
            BlackboardDelta(
                tick=tick,
                key=key,
                old_value=None,
                new_value=curr[key],
                writer_node=(writer_lookup or {}).get(key),
            )
        )
    for key in sorted(set(prev) - set(curr)):
        out.append(
            BlackboardDelta(
                tick=tick,
                key=key,
                old_value=prev[key],
                new_value=None,
                writer_node=(writer_lookup or {}).get(key),
            )
        )
    for key in sorted(set(prev) & set(curr)):
        if prev[key] != curr[key]:
            out.append(
                BlackboardDelta(
                    tick=tick,
                    key=key,
                    old_value=prev[key],
                    new_value=curr[key],
                    writer_node=(writer_lookup or {}).get(key),
                )
            )
    return out


def remove_predicate_from_world(
    world_state: Mapping[str, Any],
    key: str,
) -> Dict[str, Any]:
    """Return a copy of ``world_state`` with the fact ``key`` removed.

    Used by fault injection to drop an established precondition mid-run.
    """
    result: Dict[str, Any] = {
        "objects": [
            {"name": o.get("name"), "properties": list(o.get("properties") or [])}
            for o in world_state.get("objects") or []
        ],
        "constraints": [dict(c) for c in world_state.get("constraints") or []],
        "relations": [dict(r) for r in world_state.get("relations") or []],
    }
    for obj in result["objects"]:
        obj["properties"] = [
            p for p in obj["properties"] if predicate_key(str(p), obj["name"]) != key
        ]
    for bucket in ("constraints", "relations"):
        result[bucket] = [
            item
            for item in result[bucket]
            if predicate_key(str(item.get("name")), item.get("source"), item.get("target")) != key
        ]
    return result


def world_keys(world_state: Mapping[str, Any]) -> Iterable[str]:
    return world_to_blackboard(world_state).keys()
