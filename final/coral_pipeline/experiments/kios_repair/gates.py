"""
Gates A–E for the repair-stress harness.

A parse       — every node has a KIOS-legal name / structure
B vocabulary  — every action exists in world_definition with matching arity
C buildable   — ``build_symbolic_tree`` succeeds (needs kios-main)
D runnable    — symbolic tick loop completes without raising
E goal        — KIOS result is success and the target predicate holds

A–C admit catalogue mutations.  D–E admit repaired proposals before the next
attempt trusts them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from btrace.integrations.kios.naming import (
    is_composite_type,
    parse_kios_name,
    parse_kios_node_type,
)
from btrace.integrations.kios.world_blackboard import world_to_blackboard
from experiments.kios_repair.tree_utils import walk
from experiments.kios_repair.world_definition import validate_action_call


@dataclass
class GateResult:
    gate: str
    ok: bool
    messages: List[str] = field(default_factory=list)

    def as_dict(self) -> Dict[str, Any]:
        return {"gate": self.gate, "ok": self.ok, "messages": list(self.messages)}


def gate_a_parse(skeleton: Dict[str, Any]) -> GateResult:
    messages: List[str] = []
    if not isinstance(skeleton, dict):
        return GateResult("A", False, ["skeleton is not a dict"])
    if "name" not in skeleton:
        return GateResult("A", False, ["root missing name"])

    for path, node in walk(skeleton):
        if not isinstance(node, dict):
            messages.append(f"{path}: node is not a dict")
            continue
        name = node.get("name")
        if not name or not isinstance(name, str):
            messages.append(f"{path}: missing/invalid name")
            continue
        if "summary" not in node:
            messages.append(f"{path}: missing summary ({name})")
        node_type = parse_kios_node_type(name)
        if node_type is None:
            messages.append(f"{path}: unparseable node type in {name!r}")
            continue
        children = node.get("children")
        if is_composite_type(node_type):
            if children is None:
                messages.append(f"{path}: composite {name!r} missing children")
            elif not isinstance(children, list):
                messages.append(f"{path}: composite {name!r} children not a list")
        else:
            parsed = parse_kios_name(name)
            if parsed is None:
                messages.append(f"{path}: leaf name not parseable: {name!r}")
            if children:
                messages.append(f"{path}: leaf {name!r} must not have children")

    return GateResult("A", not messages, messages)


def gate_b_vocabulary(
    skeleton: Dict[str, Any],
    *,
    world_def: Optional[Dict] = None,
) -> GateResult:
    messages: List[str] = []
    for path, node in walk(skeleton):
        name = str(node.get("name", ""))
        parsed = parse_kios_name(name)
        if parsed is None or parsed.node_type != "action":
            continue
        ok, reason = validate_action_call(parsed.predicate, parsed.params, world_def)
        if not ok:
            messages.append(f"{path}: {reason} (from {name!r})")
    return GateResult("B", not messages, messages)


def gate_c_buildable(
    skeleton: Dict[str, Any],
    world_state: Dict[str, Any],
) -> GateResult:
    """Try to build the symbolic tree.  Reports skip-style failure if KIOS missing."""
    try:
        from btrace.integrations.kios.symbolic_runner import build_symbolic_tree
        from kios_world.world_interface import WorldInterface
    except Exception as exc:  # pragma: no cover - environment dependent
        return GateResult(
            "C",
            False,
            [f"kios not importable for gate C: {type(exc).__name__}: {exc}"],
        )

    try:
        world = WorldInterface()
        world.load_world_from_json(dict(world_state))
        build_symbolic_tree(skeleton, world)
    except Exception as exc:
        return GateResult("C", False, [f"build failed: {type(exc).__name__}: {exc}"])
    return GateResult("C", True, [])


def gate_d_runnable(
    skeleton: Dict[str, Any],
    world_state: Dict[str, Any],
    *,
    loop_max: int = 40,
) -> GateResult:
    """Tick the tree once through the symbolic runner; must not raise."""
    try:
        from btrace.integrations.kios.symbolic_runner import run_kios_skeleton
        import py_trees

        py_trees.logging.level = py_trees.logging.Level.ERROR
        run = run_kios_skeleton(skeleton, world_state, loop_max=loop_max)
    except Exception as exc:
        return GateResult("D", False, [f"run raised: {type(exc).__name__}: {exc}"])
    return GateResult(
        "D",
        True,
        [f"completed with result={run.result!r} ticks={run.tick_count}"],
    )


def goal_predicate_key(target: str) -> Optional[str]:
    """``target: is_screwed_to(a, b)`` → ``is_screwed_to(a, b)``."""
    parsed = parse_kios_name(target)
    if parsed is None:
        return None
    return parsed.signature


def gate_e_goal(
    *,
    kios_result: str,
    final_world: Dict[str, Any],
    target: str,
) -> GateResult:
    """Require KIOS success and the target predicate present in the final world."""
    messages: List[str] = []
    if kios_result != "success":
        messages.append(f"kios result is {kios_result!r}, want success")
    key = goal_predicate_key(target)
    if key is None:
        messages.append(f"cannot parse target {target!r}")
    else:
        blackboard = world_to_blackboard(final_world)
        if key not in blackboard:
            messages.append(f"goal predicate {key!r} missing from final world")
    return GateResult("E", not messages, messages)


def run_gates_abc(
    skeleton: Dict[str, Any],
    world_state: Dict[str, Any],
    *,
    world_def: Optional[Dict] = None,
    require_c: bool = True,
) -> List[GateResult]:
    results = [
        gate_a_parse(skeleton),
        gate_b_vocabulary(skeleton, world_def=world_def),
    ]
    if require_c:
        results.append(gate_c_buildable(skeleton, world_state))
    return results


def run_gates_abcde_proposal(
    skeleton: Dict[str, Any],
    world_state: Dict[str, Any],
    *,
    target: str,
    world_def: Optional[Dict] = None,
    loop_max: int = 40,
) -> List[GateResult]:
    """Validate a repaired proposal before the loop adopts it.

    Runs A–C, then a symbolic run for D, then E against that run's outcome.
    """
    results = run_gates_abc(skeleton, world_state, world_def=world_def, require_c=True)
    if not all_gates_passed(results):
        return results

    try:
        from btrace.integrations.kios.symbolic_runner import run_kios_skeleton
        import py_trees

        py_trees.logging.level = py_trees.logging.Level.ERROR
        run = run_kios_skeleton(skeleton, world_state, loop_max=loop_max)
        results.append(
            GateResult("D", True, [f"completed with result={run.result!r}"])
        )
        results.append(
            gate_e_goal(
                kios_result=run.result,
                final_world=run.world_state,
                target=target,
            )
        )
    except Exception as exc:
        results.append(
            GateResult("D", False, [f"run raised: {type(exc).__name__}: {exc}"])
        )
    return results


def all_gates_passed(results: List[GateResult]) -> bool:
    return all(r.ok for r in results)
