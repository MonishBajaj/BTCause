"""
Phase 3.5: canonical planner / BTML node names for BTrace ``structure_map`` alignment.

No ``repr(set)``; no reliance on ``id()``-style strings. Resolves planner ``cost_tick``
objects to names that match ``build_structure_map`` keys when possible.
"""

from __future__ import annotations

from typing import Dict, Optional, Set, Tuple

from btrace.shared.data_types import FailureNode, TickRecord

# Planner / ControlBT sentinel ``obj`` values — not BTML leaves; excluded from strict coverage.
_SYNTHETIC_NODE_NAMES = frozenset({">success", "?fails", "?fail", ">fail"})


def _is_planning_action(obj: object) -> bool:
    return (
        hasattr(obj, "name")
        and hasattr(obj, "pre")
        and hasattr(obj, "add")
        and hasattr(obj, "del_set")
        and not isinstance(obj, (frozenset, set))
    )


def raw_planner_node_label(obj: object) -> str:
    """
    Stable label from a BTPG ``cost_tick`` ``obj`` (before structure_map resolution).

    - ``PlanningAction`` → ``str(obj.name)``
    - singleton condition set → the single predicate string
    - multi-element condition set → ``pred1 & pred2`` (sorted), never ``repr(set)``
    """
    if _is_planning_action(obj):
        return str(getattr(obj, "name", obj))
    if isinstance(obj, (frozenset, set)):
        if len(obj) == 0:
            return "<empty_condition>"
        if len(obj) == 1:
            return str(next(iter(obj)))
        return " & ".join(sorted(str(x) for x in obj))
    return str(obj)


def _underscore_from_parenthetical(name: str) -> str:
    """``Walk(fridge)`` → ``Walk_fridge``; ``IsIn(apple,fridge)`` → ``IsIn_apple_fridge``."""
    if "(" not in name or not name.endswith(")"):
        return name
    verb, rest = name.split("(", 1)
    inner = rest[:-1].replace(" ", "")
    if not inner:
        return f"{verb}()"
    parts = inner.split(",")
    return verb + "_" + "_".join(p.strip() for p in parts if p.strip())


def _parenthetical_from_underscore(name: str) -> Optional[str]:
    """``Walk_fridge`` → ``Walk(fridge)`` (best-effort; mirrors BTPG underscore goals)."""
    if "(" in name:
        return name
    if "_" not in name:
        return None
    first, rest = name.split("_", 1)
    if not rest:
        return None
    args = rest.split("_")
    if len(args) == 1 and args[0]:
        return f"{first}({args[0]})"
    return f"{first}({', '.join(args)})"


def build_structure_map_aliases(structure_map: Dict[str, FailureNode]) -> Dict[str, str]:
    """
    Map alternate spellings → canonical ``structure_map`` key (identity on keys).

    Adds underscore forms for each parenthetical key so planner and BTML names align.
    Also maps bare display names (without ``@path``) onto a structure_map identity
    when the display is unique; ambiguous displays are left unmapped so callers must
    use the path-qualified key.
    """
    from btrace.integrations.kios.naming import display_kios_name

    out: Dict[str, str] = {}
    display_to_keys: Dict[str, list] = {}
    for key in structure_map:
        out[key] = key
        us = _underscore_from_parenthetical(key)
        if us != key:
            out.setdefault(us, key)
        display = display_kios_name(key)
        display_to_keys.setdefault(display, []).append(key)
        us_display = _underscore_from_parenthetical(display)
        if us_display != display:
            display_to_keys.setdefault(us_display, []).append(key)
    for display, keys in display_to_keys.items():
        unique = list(dict.fromkeys(keys))
        if len(unique) == 1:
            out.setdefault(display, unique[0])
    return out


def is_synthetic_planner_node_name(name: str) -> bool:
    n = name.strip()
    if n in _SYNTHETIC_NODE_NAMES:
        return True
    if n.startswith(">") or n.startswith("?"):
        return True
    if n == "<empty_condition>":
        return True
    return False


def canonical_node_name(
    obj: object,
    alias_map: Optional[Dict[str, str]] = None,
) -> Tuple[str, bool]:
    """
    Return ``(name, matched_structure_map)``.

    When ``alias_map`` is from :func:`build_structure_map_aliases`, ``matched`` means
    every resolved leaf predicate / action name exists as a ``structure_map`` key
    (or the name is a known synthetic planner marker, counted as unmatched structurally
    but not an error).
    """
    raw = raw_planner_node_label(obj)
    if alias_map is None:
        return raw, False

    canonical_keys: Set[str] = set(alias_map.values())

    if is_synthetic_planner_node_name(raw):
        return raw, False

    def _resolve_token(tok: str) -> str:
        t = tok.strip()
        if t in alias_map:
            return alias_map[t]
        alt = _parenthetical_from_underscore(t)
        if alt and alt in alias_map:
            return alias_map[alt]
        return t

    if "&" not in raw:
        c = _resolve_token(raw)
        in_map = c in canonical_keys
        return c, in_map

    parts = [p.strip() for p in raw.split("&") if p.strip()]
    resolved = [_resolve_token(p) for p in parts]
    merged = " & ".join(resolved)
    matched = all(r in canonical_keys for r in resolved)
    return merged, matched


def validate_tick_records_against_structure_map(
    tick_records: list[TickRecord],
    structure_map: Dict[str, FailureNode],
    *,
    print_report: bool = True,
) -> Tuple[int, int, list[str]]:
    """
    Soft validation: coverage of ``NodeEvent.node_name`` vs ``structure_map`` keys.

    Returns ``(matched_events, total_events, missing_unique_names)``.
    Synthetic planner markers are treated as matched for ratio (not BTML leaves).
    """
    matched = 0
    total = 0
    missing_set: Set[str] = set()
    keys = set(structure_map.keys())

    for rec in tick_records:
        for ev in rec.node_events:
            total += 1
            if ev.node_name in keys or is_synthetic_planner_node_name(ev.node_name):
                matched += 1
            else:
                missing_set.add(ev.node_name)

    missing_sorted = sorted(missing_set)
    if print_report and tick_records:
        ratio = matched / total if total else 1.0
        print(
            f"[symbol_table] structure_map coverage: {matched}/{total} "
            f"({ratio:.1%}) unique_missing={len(missing_sorted)}"
        )
        if missing_sorted:
            preview = missing_sorted[:20]
            more = " ..." if len(missing_sorted) > 20 else ""
            print(f"[symbol_table] node_names not in structure_map: {preview}{more}")

    return matched, total, missing_sorted
