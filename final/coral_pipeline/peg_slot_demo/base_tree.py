"""
Peg/slot base scaffold — clean 3-peg / 3-slot KIOS symbolic tree.

No fault injected. Uses the confirmed-generic KIOS ``insert`` /
``pick_up`` / ``change_tool`` actions from ``kios-main/data/world_definition.json``
with instance-grounded peg/slot object names (``peg_red``… / ``slot_red``…).

Tree shape follows KIOS conventions (not a py_trees memory Sequence):
1. Leading ``selector: change_tool(...)`` equips peggripper (unique producer
   for ``hold(left_hand, peggripper)`` — same role as lamp change_tool).
2. Each color is a ``selector: insert_peg_<color>`` whose lasting
   ``target: is_inserted_to(peg, slot)`` keeps completed colors SUCCESS
   when the parent ``memory=False`` Sequence reticks — same pattern as
   gearset / lamp skeletons.

Run:
    KIOS_DATA_DIR=kios-main/data \\
    PYTHONPATH=coral_pipeline:kios-main/kios_bt_planning \\
      kios-main/.venv/bin/python -m peg_slot_demo.base_tree
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

_DEMO = Path(__file__).resolve().parent
_CORAL = _DEMO.parent
_REPO = _CORAL.parent
_KIOS = _REPO / "kios-main" / "kios_bt_planning"
for p in (_CORAL, _KIOS):
    if p.is_dir() and str(p) not in sys.path:
        sys.path.insert(0, str(p))
os.environ.setdefault("KIOS_DATA_DIR", str(_REPO / "kios-main" / "data"))

HAND = "left_hand"
TOOL = "peggripper"  # working gripper after equip
START_TOOL = "clampgripper"  # equipped at t=0; change_tool → TOOL
FAULT5_TOOL = "parallelgripper"  # wrong initial hold for Fault #5
# Back-compat alias used by older Fault #5 notes / imports.
WRONG_TOOL = START_TOOL
COLORS: Tuple[str, ...] = ("red", "blue", "green")

# Human / contract aliases ↔ grounded KIOS action signatures.
INSERT_ACTION = {
    c: f"insert({HAND}, {TOOL}, peg_{c}, slot_{c})" for c in COLORS
}
PICK_ACTION = {
    c: f"pick_up({HAND}, {TOOL}, peg_{c})" for c in COLORS
}
INSERT_NODE = {c: f"action: {INSERT_ACTION[c]}" for c in COLORS}

# Fault #3: grounded insert for peg_red targets the wrong slot (same schema).
FAULT3_WRONG_SLOT = "slot_blue"
FAULT3_INSERT_ACTION = f"insert({HAND}, {TOOL}, peg_red, {FAULT3_WRONG_SLOT})"
FAULT3_INSERT_NODE = f"action: {FAULT3_INSERT_ACTION}"
GOAL_INSERTED_RED = "is_inserted_to(peg_red, slot_red)"

CHANGE_TOOL_ACTION = f"change_tool({HAND}, {START_TOOL}, {TOOL})"
CHANGE_TOOL_SELECTOR = f"selector: {CHANGE_TOOL_ACTION}"
CHANGE_TOOL_SEQUENCE = f"sequence: {CHANGE_TOOL_ACTION}"
CHANGE_TOOL_NODE = f"action: {CHANGE_TOOL_ACTION}"
HOLD_PEGGRIPPER = f"hold({HAND}, {TOOL})"
HOLD_START_TOOL = f"hold({HAND}, {START_TOOL})"

# Orphan predicate for Fault #1 — never written by any action effect.
SEATING_CONFIRMED = "seating_confirmed(peg_green)"
SEATING_CHECK_NODE = f"precondition: {SEATING_CONFIRMED}"


def make_clean_world(
    *,
    hold_tool: str = START_TOOL,
    colors: Sequence[str] = COLORS,
    extra_tools: Sequence[str] = (FAULT5_TOOL,),
) -> Dict[str, Any]:
    """Initial world: start tool on hand; peggripper empty for later equip."""
    tool_names = {TOOL, START_TOOL, *extra_tools}
    objects: List[Dict[str, Any]] = [
        {"name": HAND, "properties": []},
        *[{"name": t, "properties": ["is_empty"]} for t in sorted(tool_names)],
    ]
    constraints: List[Dict[str, str]] = []
    for c in colors:
        objects.append({"name": f"peg_{c}", "properties": []})
        objects.append({"name": f"slot_{c}", "properties": []})
        constraints.append(
            {"source": TOOL, "name": "can_manipulate", "target": f"peg_{c}"}
        )
        constraints.append(
            {
                "source": f"peg_{c}",
                "name": "can_insert_to",
                "target": f"slot_{c}",
            }
        )
    return {
        "objects": objects,
        "constraints": constraints,
        "relations": [{"source": HAND, "name": "hold", "target": hold_tool}],
    }


def equip_peggripper_selector() -> Dict[str, Any]:
    """Unique producer for ``hold(left_hand, peggripper)`` (lamp change_tool pattern)."""
    return {
        "summary": (
            f"equip {TOOL} (change from {START_TOOL}) — unique producer "
            f"for {HOLD_PEGGRIPPER}"
        ),
        "name": CHANGE_TOOL_SELECTOR,
        "children": [
            {
                "summary": f"target: hand holds {TOOL}",
                "name": f"target: {HOLD_PEGGRIPPER}",
            },
            {
                "summary": f"sequence to change tool to {TOOL}",
                "name": CHANGE_TOOL_SEQUENCE,
                "children": [
                    {
                        "summary": f"hand must hold {START_TOOL}",
                        "name": f"precondition: {HOLD_START_TOOL}",
                    },
                    {
                        "summary": f"{START_TOOL} must be empty",
                        "name": f"precondition: is_empty({START_TOOL})",
                    },
                    {
                        "summary": f"change_tool → {TOOL}",
                        "name": CHANGE_TOOL_NODE,
                    },
                ],
            },
        ],
    }


def _pick_selector(color: str) -> Dict[str, Any]:
    peg = f"peg_{color}"
    return {
        "summary": f"pick up {peg}",
        "name": f"selector: pick_up({HAND}, {TOOL}, {peg})",
        "children": [
            {
                "summary": f"target: tool holds {peg}",
                "name": f"target: hold({TOOL}, {peg})",
            },
            {
                "summary": f"sequence to pick {peg}",
                "name": f"sequence: pick_up({HAND}, {TOOL}, {peg})",
                "children": [
                    {
                        "summary": "tool must be empty",
                        "name": f"precondition: is_empty({TOOL})",
                    },
                    {
                        "summary": "hand must hold peggripper",
                        "name": f"precondition: {HOLD_PEGGRIPPER}",
                    },
                    {
                        "summary": f"pick_up {peg}",
                        "name": f"action: pick_up({HAND}, {TOOL}, {peg})",
                    },
                ],
            },
        ],
    }


def _insert_sequence_children(color: str) -> List[Dict[str, Any]]:
    peg, slot = f"peg_{color}", f"slot_{color}"
    return [
        {
            "summary": "hand must hold peggripper",
            "name": f"precondition: {HOLD_PEGGRIPPER}",
        },
        {
            "summary": f"tool must hold {peg}",
            "name": f"precondition: hold({TOOL}, {peg})",
        },
        {
            "summary": f"can insert {peg} into {slot}",
            "name": f"precondition: can_insert_to({peg}, {slot})",
        },
        {
            "summary": f"insert_peg_{color}",
            "name": f"action: insert({HAND}, {TOOL}, {peg}, {slot})",
        },
    ]


def _insert_selector(color: str) -> Dict[str, Any]:
    peg, slot = f"peg_{color}", f"slot_{color}"
    return {
        "summary": f"insert {peg} into {slot}",
        "name": f"selector: insert({HAND}, {TOOL}, {peg}, {slot})",
        "children": [
            {
                "summary": f"target inserted {peg}",
                "name": f"target: is_inserted_to({peg}, {slot})",
            },
            {
                "summary": f"sequence to insert {peg}",
                "name": f"sequence: insert({HAND}, {TOOL}, {peg}, {slot})",
                "children": _insert_sequence_children(color),
            },
        ],
    }


def color_block(color: str) -> Dict[str, Any]:
    """One lasting selector for a color pair (alias name ``insert_peg_<color>``)."""
    peg, slot = f"peg_{color}", f"slot_{color}"
    return {
        "summary": f"ensure insert_peg_{color}",
        "name": f"selector: insert_peg_{color}",
        "children": [
            {
                "summary": f"done when {peg} in {slot}",
                "name": f"target: is_inserted_to({peg}, {slot})",
            },
            {
                "summary": f"achieve insert_peg_{color}",
                "name": f"sequence: insert_peg_{color}",
                "children": [_pick_selector(color), _insert_selector(color)],
            },
        ],
    }


def build_clean_tree(
    colors: Sequence[str] = COLORS,
) -> Dict[str, Any]:
    """Clean KIOS skeleton: equip peggripper → red → blue → green."""
    return {
        "summary": "3-peg / 3-slot clean mission",
        "name": "sequence: peg_slot_mission",
        "children": [equip_peggripper_selector(), *[color_block(c) for c in colors]],
    }


def run_clean(
    *,
    exclude_targets: bool = True,
    loop_max: int = 100,
) -> Any:
    from btrace.integrations.kios.symbolic_runner import run_kios_skeleton

    kwargs: Dict[str, Any] = {"loop_max": loop_max}
    if exclude_targets:
        kwargs["exclude_node_types"] = ["target"]
    return run_kios_skeleton(
        build_clean_tree(),
        make_clean_world(),
        **kwargs,
    )


def main() -> None:
    import py_trees

    py_trees.logging.level = py_trees.logging.Level.ERROR
    run = run_clean()
    print(f"Clean peg/slot mission → {run.result} (ticks={run.tick_count})")
    inserted = [
        r
        for r in run.world_state.get("relations", [])
        if r.get("name") == "is_inserted_to"
    ]
    print(f"is_inserted_to relations: {inserted}")
    if run.result != "success":
        print(f"final_node: {run.final_node}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
