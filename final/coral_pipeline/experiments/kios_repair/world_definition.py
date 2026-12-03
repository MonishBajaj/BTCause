"""Load KIOS ``world_definition.json`` for vocabulary / arity checks (gate B)."""

from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional, Tuple

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_WORLD_DEF = _REPO_ROOT / "kios-main" / "data" / "world_definition.json"


@lru_cache(maxsize=1)
def load_world_definition(path: Optional[str] = None) -> Dict:
    candidate = Path(path) if path else None
    if candidate is None:
        env = os.environ.get("KIOS_DATA_DIR")
        if env:
            candidate = Path(env.format(username=os.getlogin())) / "world_definition.json"
        else:
            candidate = _DEFAULT_WORLD_DEF
    return json.loads(candidate.read_text(encoding="utf-8"))


def action_templates(world_def: Optional[Dict] = None) -> Dict[str, Dict]:
    data = world_def if world_def is not None else load_world_definition()
    return dict(data.get("actions") or {})


def expected_arity(action_name: str, world_def: Optional[Dict] = None) -> Optional[int]:
    """Number of ``?`` placeholders in the action template, or ``None`` if unknown."""
    action = action_templates(world_def).get(action_name)
    if action is None:
        return None
    template = str(action.get("template") or "")
    return len(re.findall(r"\?\w+", template))


def validate_action_call(
    predicate: str,
    params: List[str],
    world_def: Optional[Dict] = None,
) -> Tuple[bool, str]:
    """Return ``(ok, reason)`` for a leaf action against the world definition."""
    templates = action_templates(world_def)
    if predicate not in templates:
        return False, f"unknown action {predicate!r}"
    arity = expected_arity(predicate, world_def)
    if arity is not None and len(params) != arity:
        return (
            False,
            f"action {predicate!r} expects {arity} params, got {len(params)}: {params}",
        )
    return True, "ok"
