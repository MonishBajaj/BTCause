#!/usr/bin/env python3
"""
Stage 5 (patrol) — apply REMOVE_NODE on the faulty 3-checkpoint patrol tree.

Name-based removal over ``stage_patrol_faulty.faulty_child_specs`` (single
canonical child list — no hand-duplication). Same pattern as
``stage5_apply_repair.py``.

Input:  captures/hero_patrol_stage4_diagnosis.json
Output: repaired py_trees tree (+ captures/hero_patrol_stage5_repaired_tree.json)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, Tuple

import py_trees

_DEMO = Path(__file__).resolve().parent
if str(_DEMO) not in sys.path:
    sys.path.insert(0, str(_DEMO))

from patrol_task import ROUTE_CLEAR_CHECK_NAME  # noqa: E402
from stage_patrol_faulty import faulty_child_specs  # noqa: E402

CAPTURES_DIR = _DEMO / "captures"
DIAGNOSIS_PATH = CAPTURES_DIR / "hero_patrol_stage4_diagnosis.json"
REPAIRED_META_PATH = CAPTURES_DIR / "hero_patrol_stage5_repaired_tree.json"


def load_remove_hint(
    diagnosis_path: Path = DIAGNOSIS_PATH,
) -> Dict[str, Any]:
    if not diagnosis_path.is_file():
        raise FileNotFoundError(
            f"Missing patrol Stage-4 diagnosis at {diagnosis_path}. "
            "Run stage4_diagnose_patrol.py first."
        )
    diagnosis = json.loads(diagnosis_path.read_text(encoding="utf-8"))
    if "derived_remove_hint" not in diagnosis:
        raise KeyError(
            "Stage-4 JSON has no top-level key 'derived_remove_hint'. "
            f"Keys present: {sorted(diagnosis.keys())}"
        )
    hint = diagnosis["derived_remove_hint"]
    if hint is None:
        raise ValueError(
            "derived_remove_hint is null — Stage 4 did not resolve a "
            f"REMOVE_NODE case for {ROUTE_CLEAR_CHECK_NAME}; nothing to repair."
        )
    if not isinstance(hint, dict):
        raise TypeError(
            f"derived_remove_hint must be a dict on disk, got {type(hint).__name__}"
        )
    if hint.get("intervention_kind") != "REMOVE_NODE":
        raise NotImplementedError(
            "Stage 5 only implements REMOVE_NODE (orphan precondition fault). "
            f"Got: {hint.get('intervention_kind')!r}"
        )
    if not hint.get("subject"):
        raise ValueError("derived_remove_hint missing non-empty 'subject'")
    return hint


def apply_remove_node_repair(
    hint: Dict[str, Any],
    shared_state: dict,
    *,
    sequence_name: str = "patrol_3checkpoint_repaired",
) -> Any:
    """
    Build a tree from every faulty patrol child EXCEPT hint['subject'].

    Uses stage_patrol_faulty.faulty_child_specs (single source of truth).
    Removal is by exact name match — not hardcoded to route_clear_check.
    """
    subject = str(hint["subject"])
    specs = faulty_child_specs(shared_state)
    known = [name for name, _ in specs]
    if subject not in known:
        raise ValueError(
            f"Diagnosed subject {subject!r} does not match any known node "
            f"in the faulty patrol sequence: {known}"
        )

    remaining = [factory() for name, factory in specs if name != subject]
    root = py_trees.composites.Sequence(name=sequence_name, memory=True)
    root.add_children(remaining)
    return root


def write_repaired_metadata(
    root: Any,
    hint: Dict[str, Any],
    *,
    path: Path = REPAIRED_META_PATH,
) -> Dict[str, Any]:
    meta = {
        "sequence_name": root.name,
        "removed_subject": hint["subject"],
        "intervention_kind": hint["intervention_kind"],
        "child_names": [c.name for c in root.children],
        "derived_remove_hint": hint,
        "canonical_specs_module": "stage_patrol_faulty.faulty_child_specs",
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def main() -> Tuple[Any, dict]:
    hint = load_remove_hint()
    print(
        f"Applying real diagnosed repair: "
        f"{hint['intervention_kind']} on {hint['subject']!r}"
    )

    shared_state: Dict[str, Any] = {}
    repaired_tree = apply_remove_node_repair(hint, shared_state)
    meta = write_repaired_metadata(repaired_tree, hint)

    print(f"Repaired tree children, in order: {meta['child_names']}")
    print(f"Wrote {REPAIRED_META_PATH}")
    return repaired_tree, shared_state


if __name__ == "__main__":
    main()
