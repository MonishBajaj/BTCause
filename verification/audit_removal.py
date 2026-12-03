#!/usr/bin/env python3
"""Independent fault-removal audit. Does not import v3_answer_key.label_repair
or v3_addresses_fault.addresses_fault.
"""
from __future__ import annotations

import copy
import csv
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
CP = ROOT / "coral_pipeline"
CORPUS = CP / "btrace_outputs" / "closed_loop_120" / "scenarios"
RUN = CP / "btrace_outputs" / "deterministic_only_120" / "verification_12kind" / "scenarios"
sys.path.insert(0, str(CP))
sys.path.insert(0, str(CP / "btrace_outputs" / "v13_benchmark_120"))
sys.path.insert(0, str(ROOT / "kios-main" / "kios_bt_planning"))

INSERT_OPS = {"insert_inverter", "insert_action", "insert_condition", "insert_precondition"}
UNLISTED: List[Dict[str, str]] = []


def load(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def kind_of(name: Any) -> str:
    text = str(name or "")
    return text.split(":", 1)[0].strip() if ":" in text else text


def walk(tree: Any, path: Tuple[int, ...] = ()):
    if not isinstance(tree, dict):
        return
    yield path, tree
    for i, child in enumerate(tree.get("children") or []):
        yield from walk(child, path + (i,))


def find_name(tree: Dict[str, Any], name: str) -> List[Tuple[Tuple[int, ...], Dict[str, Any]]]:
    return [(p, n) for p, n in walk(tree) if str(n.get("name")) == str(name)]


def node_at(tree: Dict[str, Any], path: List[int]) -> Optional[Dict[str, Any]]:
    cur = tree
    for i in path:
        kids = [c for c in (cur.get("children") or []) if isinstance(c, dict)]
        if i >= len(kids):
            return None
        cur = kids[i]
    return cur


def parse_args(name: Any) -> Tuple[str, ...]:
    text = str(name or "")
    if "(" not in text or not text.endswith(")"):
        return tuple()
    inner = text[text.find("(") + 1 : -1]
    return tuple(p.strip() for p in inner.split(",") if p.strip())


def pred(name: Any) -> str:
    text = str(name or "")
    body = text.split(":", 1)[-1].strip()
    return body.split("(", 1)[0].strip()


def inverter_wraps(tree: Dict[str, Any], name: str) -> bool:
    if not name:
        return False
    for _p, node in walk(tree):
        if kind_of(node.get("name")) != "inverter":
            continue
        for child in node.get("children") or []:
            if isinstance(child, dict) and str(child.get("name")) == name:
                return True
    return False


def precedes(tree: Dict[str, Any], producer: str, consumer: str) -> bool:
    pp, cp = pred(producer), pred(consumer)
    for _p, node in walk(tree):
        kids = [c for c in (node.get("children") or []) if isinstance(c, dict)]
        pi = [i for i, c in enumerate(kids)
              if c.get("name") == producer or (pp and pred(c.get("name")) == pp)]
        ci = [i for i, c in enumerate(kids)
              if c.get("name") == consumer or (cp and pred(c.get("name")) == cp)]
        if pi and ci:
            return min(pi) < min(ci)
    return False


def inserted_name(op: str, mut: Dict[str, Any], params: Dict[str, Any]) -> str:
    if op == "insert_inverter":
        return str(params.get("inverter_name") or mut.get("target_node_name") or "")
    return str(params.get("inserted_name") or mut.get("target_node_name") or "")


def world_inverse_ok(mut: Dict[str, Any], planted: Dict[str, Any], edited: Dict[str, Any]) -> bool:
    """Planted change to I reversed in I'. Independent of v3_gate."""
    op = str(mut.get("operator") or "")
    params = mut.get("parameters") or {}
    if op == "wrong_initial_hold":
        # planter typically swaps who holds what; inverse = edited matches clean hold
        # Compare objects/relations: any key that mutation names must differ from planted.
        key = params.get("predicate") or params.get("key") or params.get("fact")
        if key:
            return planted.get(key) != edited.get(key) or _nested_diff(planted, edited, key)
        return planted != edited
    if op == "remove_initial_predicate":
        pred_key = params.get("predicate") or params.get("key")
        if not pred_key:
            return planted != edited
        return _has_fact(edited, pred_key) and not _has_fact(planted, pred_key)
    return planted != edited


def _has_fact(world: Any, key: str) -> bool:
    if isinstance(world, dict):
        if key in world and world[key]:
            return True
        text = json.dumps(world)
        return key in text
    return False


def _nested_diff(a: Any, b: Any, key: str) -> bool:
    return json.dumps(a, sort_keys=True) != json.dumps(b, sort_keys=True)


def mission_with_runtime(tree: Dict[str, Any], world: Dict[str, Any], mut: Dict[str, Any], loop_max: int) -> Optional[bool]:
    from btrace.integrations.kios.symbolic_runner import (
        BlockActionFault, NullEffectFault, run_kios_skeleton,
    )
    runtime = mut.get("runtime_faults") or {}
    kwargs: Dict[str, Any] = {"loop_max": int(loop_max), "exclude_node_types": ["target"]}
    if runtime.get("block_actions"):
        kwargs["block_actions"] = [BlockActionFault(a) for a in runtime["block_actions"]]
    if runtime.get("null_effect_actions"):
        kwargs["null_effect_actions"] = [NullEffectFault(a) for a in runtime["null_effect_actions"]]
    if "block_actions" not in kwargs and "null_effect_actions" not in kwargs:
        return None
    run = run_kios_skeleton(tree, copy.deepcopy(world), **kwargs)
    return str(run.result).lower() == "success"


def audit_one(sid: str) -> Dict[str, Any]:
    mut = load(CORPUS / sid / "mutation.json")
    faulted = load(CORPUS / sid / "faulted_tree.json")
    scen = load(CORPUS / sid / "scenario.json")
    planted_world = load(CORPUS / sid / "world_initial.json")
    loop_max = int(scen.get("loop_max") or 80)
    att = RUN / sid / "D1" / "attempt_1"
    tree_p = att / "proposal_tree.json"
    if not tree_p.is_file():
        return {"scenario_id": sid, "audit_removed": False, "audit_rule": "no_proposal",
                "unlisted": False, "detail": ""}
    repaired = load(tree_p)
    world_p = att / "proposal_world.json"
    edited_world = load(world_p) if world_p.is_file() else planted_world
    op = str(mut.get("operator") or "")
    params = mut.get("parameters") or {}
    runtime = mut.get("runtime_faults") or {}

    if op in INSERT_OPS:
        name = inserted_name(op, mut, params)
        present = bool(name and find_name(repaired, name))
        wrapped = inverter_wraps(repaired, name)
        ok = bool(name) and not present and not wrapped
        return {"scenario_id": sid, "audit_removed": ok, "audit_rule": "inserted_node",
                "unlisted": False, "detail": f"name={name} present={present} wrapped={wrapped}"}

    if op == "substitute_param":
        site = list(mut.get("target_bt_path") or [])
        node = node_at(repaired, site)
        fault_node = node_at(faulted, site)
        fault_value = params.get("replace")
        present = node is not None
        same_kind = present and fault_node is not None and kind_of(node.get("name")) == kind_of(fault_node.get("name"))
        cleared = present and fault_value not in parse_args(node.get("name"))
        return {"scenario_id": sid, "audit_removed": bool(present and same_kind and cleared),
                "audit_rule": "substituted_parameter", "unlisted": False,
                "detail": f"fault_value={fault_value} cleared={cleared}"}

    if op == "replace_action":
        planted = str(mut.get("target_node_name") or "")
        ok = not find_name(repaired, planted)
        return {"scenario_id": sid, "audit_removed": ok, "audit_rule": "replace_action",
                "unlisted": False, "detail": planted}

    if op == "delete_subtree":
        name = str(params.get("deleted_name") or "")
        ok = bool(name and find_name(repaired, name))
        return {"scenario_id": sid, "audit_removed": ok, "audit_rule": "delete_subtree",
                "unlisted": False, "detail": name}

    if op == "swap_children":
        child_i = str(params.get("child_i") or "")
        child_j = str(params.get("child_j") or "")
        if "change_tool" in child_i and "change_tool" not in child_j:
            producer, consumer = child_i, child_j
        elif "change_tool" in child_j and "change_tool" not in child_i:
            producer, consumer = child_j, child_i
        else:
            producer, consumer = child_i, child_j
        ok = precedes(repaired, producer, consumer)
        return {"scenario_id": sid, "audit_removed": ok, "audit_rule": "reorder",
                "unlisted": False, "detail": f"{producer} before {consumer}"}

    if op == "reparent_subtree":
        moved = str(params.get("moved_node") or "")
        from_parent = str(params.get("from_parent") or "")
        # producer (change_tool) must precede moved node under from_parent
        parent = None
        for _p, n in walk(repaired):
            if str(n.get("name")) == from_parent:
                parent = n
                break
        ok = False
        if parent is not None:
            names = [str(c.get("name")) for c in (parent.get("children") or []) if isinstance(c, dict)]
            ct = [i for i, nm in enumerate(names) if pred(nm) == "change_tool" or "change_tool" in nm]
            mv = [i for i, nm in enumerate(names) if nm == moved]
            ok = bool(ct and mv and min(ct) < min(mv))
        return {"scenario_id": sid, "audit_removed": ok, "audit_rule": "misplacement",
                "unlisted": False, "detail": f"moved={moved} parent={from_parent}"}

    if op in {"set_decorator_parameter", "set_memory"}:
        attr = "duration" if op == "set_decorator_parameter" else "memory"
        site = list(mut.get("target_bt_path") or [])
        node = node_at(repaired, site)
        fault_val = params.get("to_value")
        ok = node is not None and node.get(attr, None) != fault_val
        return {"scenario_id": sid, "audit_removed": bool(ok),
                "audit_rule": "decorator_or_memory", "unlisted": False, "detail": attr}

    if op == "change_control_flow_type":
        path = list(params.get("site_index") or mut.get("target_bt_path") or [])
        node = node_at(repaired, path)
        k = None if node is None else kind_of(node.get("name"))
        ok = node is not None and k == params.get("from_type")
        return {"scenario_id": sid, "audit_removed": bool(ok),
                "audit_rule": "control_flow_restored", "unlisted": False, "detail": str(k)}

    if op in {"wrong_initial_hold", "remove_initial_predicate"}:
        ok = world_inverse_ok(mut, planted_world, edited_world)
        return {"scenario_id": sid, "audit_removed": bool(ok),
                "audit_rule": "initial_state_reversed", "unlisted": False, "detail": op}

    if runtime.get("block_actions") or runtime.get("null_effect_actions"):
        ok = mission_with_runtime(repaired, edited_world, mut, loop_max)
        return {"scenario_id": sid, "audit_removed": bool(ok),
                "audit_rule": "runtime_still_injected_mission", "unlisted": False,
                "detail": "block/null"}

    if op == "remove_inverter":
        left = str(params.get("left_behind") or "")
        ok = False
        for _p, node in walk(repaired):
            if kind_of(node.get("name")) != "inverter":
                continue
            kids = [str(c.get("name")) for c in (node.get("children") or []) if isinstance(c, dict)]
            if left and left in kids:
                ok = True
        UNLISTED.append({"scenario_id": sid, "operator": op,
                         "project_rule": "some inverter has left_behind as a direct child"})
        return {"scenario_id": sid, "audit_removed": ok, "audit_rule": "remove_inverter_unlisted",
                "unlisted": True, "detail": left}

    if op == "set_action_stall":
        site = list(mut.get("target_bt_path") or [])
        node = node_at(repaired, site)
        fault_node = node_at(faulted, site)
        same = node is not None and fault_node is not None and node.get("name") == fault_node.get("name")
        ok = bool(same and node.get("stall") is not True)
        UNLISTED.append({"scenario_id": sid, "operator": op,
                         "project_rule": "same node name and stall is not True"})
        return {"scenario_id": sid, "audit_removed": ok, "audit_rule": "stall_unlisted",
                "unlisted": True, "detail": ""}

    if op == "identity" and runtime.get("remove_predicates"):
        UNLISTED.append({"scenario_id": sid, "operator": "remove_predicates",
                         "project_rule": "blackboard write of the removed key after at_tick (midrun_predicate_removal)"})
        return {"scenario_id": sid, "audit_removed": False, "audit_rule": "remove_predicates_unlisted",
                "unlisted": True, "detail": "no independent midrun blackboard rule applied"}

    UNLISTED.append({"scenario_id": sid, "operator": op or json.dumps(list(runtime)),
                     "project_rule": "label_repair returns no_rule (False) unless injector recovery applies"})
    return {"scenario_id": sid, "audit_removed": False, "audit_rule": "no_independent_rule",
            "unlisted": True, "detail": op}


def main() -> int:
    rows = []
    for d in sorted(RUN.iterdir()) if RUN.is_dir() else []:
        if not (d / "D1" / "summary.json").is_file():
            continue
        rows.append(audit_one(d.name))
    out = Path(__file__).with_name("audit_removal.json")
    out.write_text(json.dumps({"n": len(rows), "unlisted_ops": UNLISTED, "rows": rows}, indent=2))
    csv_p = Path(__file__).with_name("audit_removal.csv")
    with csv_p.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["scenario_id", "audit_removed", "audit_rule", "unlisted", "detail"])
        w.writeheader()
        w.writerows(rows)
    print(f"audited {len(rows)}  unlisted {len(UNLISTED)}  wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
