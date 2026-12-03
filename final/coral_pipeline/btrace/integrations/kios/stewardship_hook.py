"""
Tick capture for a real ``BehaviorTreeStewardship`` run, without editing kios-main.

``sk_sim_run`` builds the tree, swaps actions for simulation nodes, and ticks it,
but returns only the final ``TreeResult``.  :func:`traced_sk_sim_run` performs the
same steps through the stewardship's own methods and registers a py_trees post-tick
handler, so KIOS keeps ownership of the tick loop and termination policy while
BTrace gets the per-tick series it needs.

Use this when the KIOS robot/scene backend is available.  When it is not, use
:mod:`btrace.integrations.kios.symbolic_runner`.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, Mapping, Optional, Tuple

from btrace.integrations.kios.structure_map import structure_map_from_kios_tree
from btrace.integrations.kios.tick_adapter import KiosTickAdapter, status_name


def attach_tick_capture(
    behaviour_tree: Any,
    adapter: KiosTickAdapter,
    world_interface: Any,
) -> None:
    """Record a ``TickRecord`` after every tick of ``behaviour_tree``."""

    def post_tick(tree: Any) -> None:
        adapter.record_tick(tree.root, world_interface.get_world_to_json())

    behaviour_tree.add_post_tick_handler(post_tick)


def traced_sk_sim_run(
    stewardship: Any,
    world_state: Mapping[str, Any],
    skeleton: Mapping[str, Any],
    *,
    adapter: Optional[KiosTickAdapter] = None,
    loop_max: int = 100,
    include_composites_in_structure_map: bool = True,
    exclude_node_types: Optional[Iterable[str]] = None,
) -> Tuple[Any, KiosTickAdapter, Dict[str, Any]]:
    """``sk_sim_run`` with BTrace tick capture.

    Returns ``(TreeResult, adapter, structure_map)``.  The world checkpoint is
    restored exactly as ``sk_sim_run`` does, but the trace is captured before the
    restore so ``blackboard_state`` reflects the runtime world.
    """
    stewardship.set_world_state(dict(world_state))
    stewardship.world_interface.record_check_point()

    _, behaviour_tree, _ = stewardship.behaviortree_factory.from_skeleton_to_behavior_tree(
        dict(skeleton)
    )
    root = behaviour_tree.root
    stewardship.replace_action_node_with_sim(behaviour_tree, root)
    stewardship.setup_behavior_tree(behaviour_tree)

    excluded = frozenset(exclude_node_types or ())
    structure_map = structure_map_from_kios_tree(
        behaviour_tree.root,
        include_composites=include_composites_in_structure_map,
        exclude_node_types=excluded,
    )
    tracer = adapter or KiosTickAdapter(exclude_node_types=excluded)
    tracer.configure_structure_map(structure_map)
    attach_tick_capture(behaviour_tree, tracer, stewardship.world_interface)

    tree_result = stewardship.tick_loop_until_success(behaviour_tree, loop_max=loop_max)

    if getattr(tree_result, "result", None) != "success":
        last_status = status_name(getattr(behaviour_tree.root, "status", None))
        final_node = getattr(tree_result, "final_node", None) or {}
        node_name = final_node.get("name")
        if last_status != "FAILURE" and node_name:
            tracer.record_terminal_failure(
                str(node_name),
                world_state=getattr(tree_result, "world_state", None),
            )

    stewardship.world_interface.restore_check_point()
    return tree_result, tracer, structure_map
