"""KIOS task/goal → Registry query adapters (P9.2)."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Set

from btrace.integrations.kios.naming import canonical_kios_name, parse_kios_name

from integration.kios_registry_loop.models import KIOS_DOMAIN_ID, KIOSRegistryQuery

_BARE_PREDICATE = re.compile(r"^(\w+)\((.*)\)$")
_GOAL_SEP = re.compile(r"\s*&\s*")


def _normalize_predicate_fragment(fragment: str) -> Optional[str]:
    """Normalize one predicate to ``name(arg1,arg2)`` without spaces."""
    text = canonical_kios_name(fragment.strip())
    if not text:
        return None
    if ":" in text:
        # ``target: is_screwed_to(a, b)`` or similar KIOS node form
        parsed = parse_kios_name(text)
        if parsed is not None:
            params = ",".join(p.strip() for p in parsed.params)
            return f"{parsed.predicate}({params})"
        _, _, rest = text.partition(":")
        text = rest.strip()
    match = _BARE_PREDICATE.match(text)
    if not match:
        return text.replace(" ", "")
    params = [p.strip() for p in match.group(2).split(",") if p.strip()]
    return f"{match.group(1)}({','.join(params)})"


def normalize_kios_goal(goal: str) -> List[str]:
    """Deterministic goal normalization for Registry ``goal_predicates``.

    - Preserves predicate semantics (no synonym expansion)
    - Stable sorted output
    - Supports ``&``-separated conjunctions
    - Accepts ``target: pred(args)`` or bare ``pred(args)``
    """
    raw = str(goal or "").strip()
    if not raw:
        return []
    parts = _GOAL_SEP.split(raw) if "&" in raw else [raw]
    normalized: Set[str] = set()
    for part in parts:
        norm = _normalize_predicate_fragment(part)
        if norm:
            normalized.add(norm)
    return sorted(normalized)


def extract_kios_key_objects(
    world_state: Optional[Mapping[str, Any]] = None,
    *,
    extra_objects: Optional[List[str]] = None,
) -> List[str]:
    """Extract deterministic ``key_objects`` from KIOS world state.

    Uses ``initial_world_state.objects[].name`` only — no oracle/reference trees,
    no scenario IDs, no goal-argument inference alone (scene objects are authoritative
    for Registry ``is_scene_compatible`` subset checks).
    """
    names: Set[str] = set()
    if world_state is not None:
        for obj in world_state.get("objects") or []:
            if isinstance(obj, Mapping):
                name = obj.get("name")
                if name is not None and str(name).strip():
                    names.add(str(name).strip())
    if extra_objects:
        for name in extra_objects:
            if name and str(name).strip():
                names.add(str(name).strip())
    return sorted(names)


def kios_nl_description(goal: str) -> str:
    """Human-readable mission string — verbatim goal unless empty."""
    text = str(goal or "").strip()
    return text if text else "kios_task"


def build_kios_registry_query(
    *,
    target: str,
    initial_world_state: Optional[Mapping[str, Any]] = None,
    domain_id: str = KIOS_DOMAIN_ID,
    threshold: float = 0.6,
    include_candidates: bool = False,
    allow_cross_domain: bool = False,
) -> KIOSRegistryQuery:
    """Build a Registry lookup query from KIOS task inputs."""
    predicates = set(normalize_kios_goal(target))
    return KIOSRegistryQuery(
        goal_predicates=predicates,
        nl_description=kios_nl_description(target),
        key_objects=extract_kios_key_objects(initial_world_state),
        domain_id=domain_id,
        threshold=threshold,
        include_candidates=include_candidates,
        allow_cross_domain=allow_cross_domain,
    )
