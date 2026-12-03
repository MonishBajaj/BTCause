"""
Fault variants on the peg/slot base tree.

Fault #1 — STRUCTURAL / unnecessary precondition (heading_check pattern):
    Insert ``precondition: seating_confirmed(peg_green)`` immediately before
    the green insert action. Red + blue insertions have completed; nothing in
    the tree (or world_definition effects) ever establishes seating_confirmed.

Fault #2 — DEPENDENCY / missing producer (delete_change_tool pattern):
    Delete the unique leading ``selector: change_tool(... clamp → peg)`` that
    establishes ``hold(left_hand, peggripper)``. Downstream pick/insert
    preconditions then fail; the requirement graph must trace the gap back
    to the deleted ``change_tool`` producer (not a generic missing state).

Fault #3 — PARAMETER_GROUNDING / wrong insert binding (semantic wrong-slot):
    Corrupt the grounded red insert action params to ``slot_blue`` (not the
    alias contract provides string). Lasting targets still require
    ``is_inserted_to(peg_red, slot_red)``. ActionNodeSim commits the wrong
    effect then stays RUNNING → mission **timeout** (same catalogue shape as
    ``wrong_action_place_for_screw``). Diagnosis keeps ``target:`` nodes in
    the trace so the unmet goal is visible as PARAMETER_GROUNDING_MISMATCH
    (not BEHAVIOR_SUBSTITUTION — same schema ``insert``, wrong ``part2``).

Fault #4 — RUNTIME_BEHAVIOR / EXECUTION_FAILURE (block_screw pattern):
    ``BlockActionFault`` on the grounded blue insert signature. Tree and
    world unchanged; upstream pick/insert requirements for blue are
    genuinely satisfied when the action is forced to FAILURE.

Fault #5 — INITIAL_STATE / wrong initial hold (wrong_initial_hold pattern):
    Tree unchanged; world starts with ``hold(left_hand, parallelgripper)``
    instead of clampgripper so the equip sequence's first precondition
    fails from tick 1.
"""

from __future__ import annotations

import copy
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

_DEMO = Path(__file__).resolve().parent
_CORAL = _DEMO.parent
_REPO = _CORAL.parent
_KIOS = _REPO / "kios-main" / "kios_bt_planning"
for p in (_CORAL, _KIOS):
    if p.is_dir() and str(p) not in sys.path:
        sys.path.insert(0, str(p))
os.environ.setdefault("KIOS_DATA_DIR", str(_REPO / "kios-main" / "data"))

from peg_slot_demo.base_tree import (  # noqa: E402
    CHANGE_TOOL_ACTION,
    CHANGE_TOOL_SELECTOR,
    FAULT3_INSERT_ACTION,
    FAULT3_INSERT_NODE,
    FAULT3_WRONG_SLOT,
    FAULT5_TOOL,
    GOAL_INSERTED_RED,
    HAND,
    HOLD_PEGGRIPPER,
    HOLD_START_TOOL,
    INSERT_ACTION,
    INSERT_NODE,
    SEATING_CHECK_NODE,
    SEATING_CONFIRMED,
    START_TOOL,
    TOOL,
    WRONG_TOOL,
    build_clean_tree,
    make_clean_world,
)


@dataclass(frozen=True)
class FaultGroundTruth:
    fault_id: str
    taxonomy_family: str
    fault_type: str
    mechanism: str
    subject: str
    expected_final_node_substr: str
    tree_changed: bool
    world_changed: bool
    notes: str


GT_FAULT1 = FaultGroundTruth(
    fault_id="fault1_structural_seating_check",
    taxonomy_family="STRUCTURAL",
    fault_type="UNNECESSARY_PRECONDITION",  # REMOVE_NODE / heading_check analogue
    mechanism="insert_precondition(seating_confirmed) before insert_peg_green",
    subject=SEATING_CHECK_NODE,
    expected_final_node_substr="seating_confirmed(peg_green)",
    tree_changed=True,
    world_changed=False,
    notes=(
        "Same causal pattern as hero_swarm heading_check / lamp "
        "insert_blocking_precondition: orphan require, no producer."
    ),
)

GT_FAULT2 = FaultGroundTruth(
    fault_id="fault2_delete_change_tool",
    taxonomy_family="DEPENDENCY",
    fault_type="MISSING_PRODUCER",
    mechanism=f"delete_subtree({CHANGE_TOOL_SELECTOR!r})",
    subject=CHANGE_TOOL_SELECTOR,
    expected_final_node_substr=HOLD_PEGGRIPPER,
    tree_changed=True,
    world_changed=False,
    notes=(
        "Same operator as lamp delete_change_tool_branch: remove the unique "
        "change_tool producer that equips peggripper. Downstream "
        f"{HOLD_PEGGRIPPER} never becomes true; req-graph must link back to "
        "change_tool (Present(change_tool)=FALSE / MISSING_BEHAVIOR)."
    ),
)

GT_FAULT3 = FaultGroundTruth(
    fault_id="fault3_wrong_slot_insert_red",
    taxonomy_family="PARAMETER_GROUNDING",
    fault_type="PARAMETER_GROUNDING_MISMATCH",
    mechanism=(
        f"substitute_param insert peg_red part2: slot_red → {FAULT3_WRONG_SLOT} "
        f"(grounded action only; lasting targets still require {GOAL_INSERTED_RED})"
    ),
    subject=FAULT3_INSERT_NODE,
    expected_final_node_substr=FAULT3_WRONG_SLOT,  # tip varies; world/tree carry slot_blue
    tree_changed=True,
    world_changed=True,  # adds can_insert_to(peg_red, slot_blue) so the skill can run
    notes=(
        "Corrupt grounded action params, not alias provides. ActionNodeSim commits "
        f"is_inserted_to(peg_red, {FAULT3_WRONG_SLOT}) then stays RUNNING while "
        f"target {GOAL_INSERTED_RED} never holds → **timeout** (catalogue "
        "wrong_action_place_for_screw shape). Clean root FAILURE would require "
        "forcing action→SUCCESS then an extra postcondition — not done. "
        "Pipeline hyp is PARAMETER_GROUNDING_MISMATCH / "
        "Parameter(insert,part2)=slot_blue — not BEHAVIOR_SUBSTITUTION "
        "(schema remains insert)."
    ),
)

GT_FAULT4 = FaultGroundTruth(
    fault_id="fault4_block_insert_peg_blue",
    taxonomy_family="RUNTIME_BEHAVIOR",
    fault_type="EXECUTION_FAILURE",
    mechanism=f"BlockActionFault({INSERT_ACTION['blue']!r})",
    subject=INSERT_NODE["blue"],
    expected_final_node_substr=INSERT_ACTION["blue"],
    tree_changed=False,
    world_changed=False,
    notes=(
        "Same planting path as tier2 block_screw / block_change_tool. "
        "Human alias insert_peg_blue ↔ grounded KIOS action signature "
        "(BlockActionFault matches signature, not the alias string)."
    ),
)

GT_FAULT5 = FaultGroundTruth(
    fault_id="fault5_wrong_initial_tool",
    taxonomy_family="INITIAL_STATE",
    fault_type="INITIAL_STATE_FAILURE",
    mechanism=f"wrong_initial_hold({HAND}: {START_TOOL} → {FAULT5_TOOL})",
    subject=f"precondition: {HOLD_START_TOOL}",
    expected_final_node_substr=HOLD_START_TOOL,
    tree_changed=False,
    world_changed=True,
    notes=(
        "Same operator as catalogue wrong_initial_hold / HO20. "
        f"Equip sequence needs {HOLD_START_TOOL}; world starts with "
        f"{FAULT5_TOOL} so the first precondition fails from tick 1. "
        f"(Legacy WRONG_TOOL={WRONG_TOOL!r} is now the clean start tool.)"
    ),
)


def _find_insert_sequence_live(skeleton: Dict[str, Any], color: str) -> Dict[str, Any]:
    peg, slot = f"peg_{color}", f"slot_{color}"
    want = f"sequence: insert({HAND}, {TOOL}, {peg}, {slot})"

    def walk(node: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if str(node.get("name", "")) == want:
            return node
        for child in node.get("children") or []:
            hit = walk(child)
            if hit is not None:
                return hit
        return None

    found = walk(skeleton)
    if found is None:
        raise KeyError(want)
    return found


def _delete_subtree_by_name(
    skeleton: Dict[str, Any], *, match_name: str
) -> Dict[str, Any]:
    """Remove the first node whose name equals ``match_name`` (parent keeps ≥1 child)."""
    tree = copy.deepcopy(skeleton)

    def walk(node: Dict[str, Any]) -> bool:
        children = node.get("children") or []
        for i, child in enumerate(children):
            if str(child.get("name", "")) == match_name:
                if len(children) < 2:
                    raise ValueError(
                        f"parent {node.get('name')!r} would have zero children"
                    )
                children.pop(i)
                return True
            if walk(child):
                return True
        return False

    if not walk(tree):
        raise KeyError(match_name)
    return tree


def build_fault1_tree() -> Dict[str, Any]:
    """Structural: orphan seating_confirmed gate before green insert action."""
    tree = copy.deepcopy(build_clean_tree())
    seq = _find_insert_sequence_live(tree, "green")
    children: List[Dict[str, Any]] = seq.setdefault("children", [])
    # Insert immediately before the insert action (last child).
    children.insert(
        len(children) - 1,
        {
            "summary": (
                "redundant seating check — conceptually implied by prior "
                "red/blue insertions, but never established as a fact"
            ),
            "name": SEATING_CHECK_NODE,
            "type_name": "precondition",
        },
    )
    return tree


def build_fault2_tree() -> Dict[str, Any]:
    """Dependency: delete the unique change_tool equip producer."""
    return _delete_subtree_by_name(
        build_clean_tree(), match_name=CHANGE_TOOL_SELECTOR
    )


def build_fault3_tree() -> Dict[str, Any]:
    """Parameter grounding: rebind red insert action (+ its can_insert_to) to slot_blue.

    Lasting ``target: is_inserted_to(peg_red, slot_red)`` nodes are left intact so
    the mission goal stays the correct slot while the skill writes the wrong one.
    """
    tree = copy.deepcopy(build_clean_tree())
    right_action = INSERT_NODE["red"]
    right_can = "precondition: can_insert_to(peg_red, slot_red)"
    wrong_can = f"precondition: can_insert_to(peg_red, {FAULT3_WRONG_SLOT})"

    def walk(node: Dict[str, Any]) -> None:
        name = str(node.get("name", ""))
        if name == right_action:
            node["name"] = FAULT3_INSERT_NODE
            node["summary"] = (
                f"Fault #3: insert peg_red into {FAULT3_WRONG_SLOT} "
                "(grounded params corrupted)"
            )
        elif name == right_can:
            # Only the red insert sequence has this exact precondition.
            node["name"] = wrong_can
        for child in node.get("children") or []:
            walk(child)

    walk(tree)
    return tree


def build_fault3_world() -> Dict[str, Any]:
    """Allow the corrupted skill's can_insert_to precondition to pass."""
    world = make_clean_world()
    world["constraints"].append(
        {"source": "peg_red", "name": "can_insert_to", "target": FAULT3_WRONG_SLOT}
    )
    return world


def build_fault5_world() -> Dict[str, Any]:
    """Initial state: wrong tool already equipped (not the equip source tool)."""
    return make_clean_world(hold_tool=FAULT5_TOOL)


def _run(
    skeleton: Mapping[str, Any],
    world: Mapping[str, Any],
    *,
    fault_kwargs: Optional[Dict[str, Any]] = None,
    exclude_node_types: Optional[List[str]] = None,
) -> Any:
    from btrace.integrations.kios.symbolic_runner import run_kios_skeleton

    # Default: drop target: from structure/events (other faults). Fault #3 keeps
    # targets so unmet is_inserted_to(peg_red, slot_red) is gap-visible.
    exclude = (
        list(exclude_node_types)
        if exclude_node_types is not None
        else ["target"]
    )
    kwargs: Dict[str, Any] = {
        "loop_max": 100,
        "exclude_node_types": exclude,
    }
    if fault_kwargs:
        kwargs.update(fault_kwargs)
    return run_kios_skeleton(skeleton, world, **kwargs)


def run_fault1() -> Any:
    return _run(build_fault1_tree(), make_clean_world())


def run_fault2() -> Any:
    return _run(build_fault2_tree(), make_clean_world())


def run_fault3() -> Any:
    # Keep lasting targets in the capture so diagnosis sees the unmet slot_red goal.
    return _run(
        build_fault3_tree(),
        build_fault3_world(),
        exclude_node_types=[],
    )


def run_fault4() -> Any:
    from btrace.integrations.kios.symbolic_runner import BlockActionFault

    return _run(
        build_clean_tree(),
        make_clean_world(),
        fault_kwargs={
            "block_actions": [BlockActionFault(INSERT_ACTION["blue"])],
        },
    )


def run_fault5() -> Any:
    return _run(build_clean_tree(), build_fault5_world())


def verify_all() -> Dict[str, Any]:
    """Run base + planted faults; assert failure loci match ground truth."""
    import py_trees
    from btrace.integrations.kios.symbolic_runner import run_kios_skeleton

    py_trees.logging.level = py_trees.logging.Level.ERROR

    base = run_kios_skeleton(
        build_clean_tree(),
        make_clean_world(),
        loop_max=100,
        exclude_node_types=["target"],
    )
    f1 = run_fault1()
    f2 = run_fault2()
    f3 = run_fault3()
    f4 = run_fault4()
    f5 = run_fault5()

    def _final_name(run: Any) -> str:
        return str((run.final_node or {}).get("name") or "")

    def _has_change_tool(skel: Mapping[str, Any]) -> bool:
        def walk(n: Mapping[str, Any]) -> bool:
            if CHANGE_TOOL_SELECTOR in str(n.get("name", "")):
                return True
            return any(walk(c) for c in (n.get("children") or []))

        return walk(skel)

    def _inserted(run: Any) -> set:
        return {
            (r.get("source"), r.get("target"))
            for r in run.world_state.get("relations", [])
            if r.get("name") == "is_inserted_to"
        }

    checks = {
        "base_success": base.result == "success",
        "base_has_change_tool": _has_change_tool(build_clean_tree()),
        "fault1_failure": f1.result == "failure",
        "fault1_at_seating_check": GT_FAULT1.expected_final_node_substr
        in _final_name(f1),
        "fault2_failure": f2.result == "failure",
        "fault2_at_hold_peggripper": GT_FAULT2.expected_final_node_substr
        in _final_name(f2),
        "fault2_tree_lacks_change_tool": not _has_change_tool(build_fault2_tree()),
        "fault3_timeout": f3.result == "timeout",
        "fault3_tree_has_wrong_action": FAULT3_INSERT_NODE in str(build_fault3_tree()),
        "fault3_tree_keeps_slot_red_goal": GOAL_INSERTED_RED in str(build_fault3_tree()),
        "fault3_committed_wrong_slot": ("peg_red", FAULT3_WRONG_SLOT) in _inserted(f3),
        "fault3_missing_correct_slot": ("peg_red", "slot_red") not in _inserted(f3),
        "fault4_failure": f4.result == "failure",
        "fault4_at_insert_blue": GT_FAULT4.expected_final_node_substr
        in _final_name(f4),
        "fault5_failure": f5.result == "failure",
        "fault5_at_hold_start_tool": GT_FAULT5.expected_final_node_substr
        in _final_name(f5),
        "fault5_tick1": f5.tick_count == 1,
    }
    return {
        "checks": checks,
        "all_passed": all(checks.values()),
        "runs": {
            "base": {"result": base.result, "ticks": base.tick_count},
            "fault1": {
                "result": f1.result,
                "ticks": f1.tick_count,
                "final_node": _final_name(f1),
                "ground_truth": asdict(GT_FAULT1),
            },
            "fault2": {
                "result": f2.result,
                "ticks": f2.tick_count,
                "final_node": _final_name(f2),
                "ground_truth": asdict(GT_FAULT2),
            },
            "fault3": {
                "result": f3.result,
                "ticks": f3.tick_count,
                "final_node": _final_name(f3),
                "inserted": sorted(_inserted(f3)),
                "ground_truth": asdict(GT_FAULT3),
            },
            "fault4": {
                "result": f4.result,
                "ticks": f4.tick_count,
                "final_node": _final_name(f4),
                "ground_truth": asdict(GT_FAULT4),
            },
            "fault5": {
                "result": f5.result,
                "ticks": f5.tick_count,
                "final_node": _final_name(f5),
                "ground_truth": asdict(GT_FAULT5),
            },
        },
    }


def main() -> None:
    import json

    report = verify_all()
    print(json.dumps(report, indent=2))
    if not report["all_passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
