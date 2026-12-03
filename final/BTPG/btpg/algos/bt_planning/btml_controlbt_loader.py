"""BTML -> ControlBT conversion utilities for symbolic execution.

This module reconstructs planner-native ``ControlBT`` / ``Leaf`` trees from a
BTML file so they can be executed with ``BTPlannerInterface.execute_bt`` in a
later process (without re-planning).
"""

from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace
from typing import Dict, Iterable, Optional

from btpg.algos.base.behaviour_tree import ControlBT, Leaf
from btpg.algos.bt_planning.bt_planner_interface import (
    BTPlannerInterface,
    collect_action_nodes,
)
from btpg.algos.base.planning_action import PlanningAction
from btpg.behavior_tree.behavior_trees import BehaviorTree


def _build_action_name_index(behavior_lib) -> Dict[str, PlanningAction]:
    """Build name -> PlanningAction using the planner's existing action factory."""
    actions: Iterable[PlanningAction] = collect_action_nodes(behavior_lib)
    out: Dict[str, PlanningAction] = {}
    for act in actions:
        out[act.name] = act
    return out


def _convert_py_node(node, action_index: Dict[str, PlanningAction]):
    """Recursively convert a py_trees node into ControlBT / Leaf."""
    cls_name = node.__class__.__name__.lower()
    node_type = str(getattr(node, "type", "")).lower()
    children = list(getattr(node, "children", []) or [])

    if "sequence" in cls_name:
        out = ControlBT(">")
        out.add_child([_convert_py_node(child, action_index) for child in children])
        return out

    if "selector" in cls_name:
        out = ControlBT("?")
        out.add_child([_convert_py_node(child, action_index) for child in children])
        return out

    if "condition" in cls_name or node_type == "condition":
        # Planner-native condition leaves carry a set of literals.
        return Leaf("cond", {str(node.name)})

    if "action" in cls_name or node_type == "action":
        action_name = str(node.name)
        action = action_index.get(action_name)
        if action is None:
            raise KeyError(
                f"BTML action {action_name!r} not found in behavior_lib action space."
            )
        return Leaf("act", action)

    raise ValueError(
        f"Unsupported BTML node class for symbolic ControlBT conversion: {node.__class__.__name__}"
    )


def btml_to_controlbt(btml_path: str, behavior_lib) -> ControlBT:
    """Load BTML and convert it to planner-native ``ControlBT``.

    Notes:
    - BTML is read through ``BehaviorTree(btml_path, behavior_lib)``.
    - Returned tree matches the planner convention: a top-level ``ControlBT('cond')``
      wrapper containing a single child (the BTML root selector/sequence subtree).
    """
    bt = BehaviorTree(btml_path, behavior_lib)
    action_index = _build_action_name_index(behavior_lib)
    reconstructed_root = _convert_py_node(bt.root, action_index)

    wrapper = ControlBT("cond")
    wrapper.add_child([reconstructed_root])
    return wrapper


@dataclass
class PlannerExecutionContext:
    """Execute-ready context for ``BTPlannerInterface.execute_bt``."""

    planner: BTPlannerInterface
    control_bt: ControlBT
    btml_path: str
    action_count: int


def build_execution_context_from_btml(
    *,
    btml_path: str,
    behavior_lib,
    cur_cond_set,
    key_objects: Optional[list[str]] = None,
    selected_algorithm: str = "hbtp",
    mode: str = "small-objs",
) -> PlannerExecutionContext:
    """Create an ``execute_bt``-ready planner context from BTML.

    The returned planner has a synthetic ``planner.algo`` holder exposing only
    ``.bt``, which is what ``execute_bt`` reads at runtime.
    """
    planner = BTPlannerInterface(
        behavior_lib,
        cur_cond_set=cur_cond_set,
        priority_act_ls=[],
        key_predicates=[],
        key_objects=key_objects or [],
        selected_algorithm=selected_algorithm,
        mode=mode,
        output_just_best=True,
        use_priority_act=[],
    )
    control_bt = btml_to_controlbt(btml_path, behavior_lib)
    planner.algo = SimpleNamespace(bt=control_bt)
    planner.has_processed = True
    return PlannerExecutionContext(
        planner=planner,
        control_bt=control_bt,
        btml_path=btml_path,
        action_count=len(planner.actions),
    )
