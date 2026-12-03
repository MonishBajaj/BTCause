"""
Stage 5 — apply Stage 4's real REMOVE_NODE guidance to build a
genuinely repaired tree.

This is the small applicator bridge: name-based removal over Stage 2's
canonical child list (``faulty_child_specs``). It does NOT special-case
"if subject is heading_check, return Stage 1's tree" — that would be a
hardcoded answer. It removes whatever ``hint["subject"]`` names.

Verified against Stage 4 on-disk JSON:
  - Top-level key ``derived_remove_hint`` (not nested under
    final_causal_diagnosis)
  - Shape unchanged through ``json.dumps(payload)``:
      {"intervention_kind": "REMOVE_NODE", "subject": "heading_check", "note": "..."}
    or JSON ``null`` when diagnosis did not implicate heading_check

Input:  captures/hero_stage4_diagnosis.json
Output: repaired py_trees tree (+ captures/hero_stage5_repaired_tree.json metadata)
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import py_trees

_DEMO = Path(__file__).resolve().parent
if str(_DEMO) not in sys.path:
    sys.path.insert(0, str(_DEMO))

from stage2_faulty_sequence import faulty_child_specs  # noqa: E402

CAPTURES_DIR = _DEMO / "captures"
DIAGNOSIS_PATH = CAPTURES_DIR / "hero_stage4_diagnosis.json"
REPAIRED_META_PATH = CAPTURES_DIR / "hero_stage5_repaired_tree.json"


def load_remove_hint(
    diagnosis_path: Path = DIAGNOSIS_PATH,
) -> Dict[str, Any]:
    """
    Read ``derived_remove_hint`` exactly as Stage 4 wrote it to disk.

    Stage 4 saves the full run_diagnosis() payload via json.dumps — the hint
    is a top-level key whose value is either a plain dict or null.
    """
    if not diagnosis_path.is_file():
        raise FileNotFoundError(
            f"Missing Stage-4 diagnosis at {diagnosis_path}. "
            "Run stage4_diagnose_from_capture.py first."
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
            "REMOVE_NODE case for heading_check; nothing to repair."
        )
    if not isinstance(hint, dict):
        raise TypeError(
            f"derived_remove_hint must be a dict on disk, got {type(hint).__name__}"
        )
    if hint.get("intervention_kind") != "REMOVE_NODE":
        raise NotImplementedError(
            "Stage 5 only implements REMOVE_NODE (Stage 0 fault design). "
            f"Got: {hint.get('intervention_kind')!r}"
        )
    if not hint.get("subject"):
        raise ValueError("derived_remove_hint missing non-empty 'subject'")
    return hint


def apply_remove_node_repair(
    hint: Dict[str, Any],
    shared_state: dict,
    *,
    sequence_name: str = "hero_demo_sequence_repaired",
) -> Any:
    """
    Build a tree from every Stage-2 faulty child EXCEPT hint['subject'].

    Uses stage2.faulty_child_specs (single source of truth, including effect
    keys). Removal is by exact name match — not hardcoded to heading_check.
    """
    subject = str(hint["subject"])
    specs = faulty_child_specs(shared_state)
    known = [name for name, _ in specs]
    if subject not in known:
        raise ValueError(
            f"Diagnosed subject {subject!r} does not match any known node "
            f"in the faulty sequence: {known}"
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
