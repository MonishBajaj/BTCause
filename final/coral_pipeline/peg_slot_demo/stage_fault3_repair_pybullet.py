#!/usr/bin/env python3
"""
Fault #3 only — diagnosis → REBIND_PARAMETER guidance → KIOS repaired BT → PyBullet.

Does not batch other faults. Exports every intermediate artifact under
``captures/fault3_repair_pybullet_<stamp>/``.

Primary path: send confirmed BTRACE guidance to live KIOS
``repair_kios_plan_from_btrace`` and execute whatever tree KIOS returns.
Report the actual tree diff (do not assume single-parameter in-place rebind).
"""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

_DEMO = Path(__file__).resolve().parent
_CORAL = _DEMO.parent
_REPO = _CORAL.parent
_KIOS = _REPO / "kios-main" / "kios_bt_planning"
_PY = f"python{sys.version_info.major}.{sys.version_info.minor}"
_KIOS_SITES = [
    _REPO / "kios-main" / ".venv" / "lib" / _PY / "site-packages",
    Path.home() / "Documents" / "kios-main" / ".venv" / "lib" / _PY / "site-packages",
]
for p in (_CORAL, _KIOS, _REPO):
    if p.is_dir() and str(p) not in sys.path:
        sys.path.insert(0, str(p))
for site in _KIOS_SITES:
    if site.is_dir() and str(site) not in sys.path:
        sys.path.append(str(site))
os.environ.setdefault("KIOS_DATA_DIR", str(_REPO / "kios-main" / "data"))

from peg_slot_demo.base_tree import (  # noqa: E402
    FAULT3_INSERT_NODE,
    INSERT_NODE,
    make_clean_world,
)
from peg_slot_demo.faults import (  # noqa: E402
    GT_FAULT3,
    build_fault3_tree,
    build_fault3_world,
    run_fault3,
)
from peg_slot_demo.stage_fault1_repair_pybullet import (  # noqa: E402
    CONFIG_PATH,
    execute_repaired_on_pybullet,
    stitch_frames_to_mp4,
)

CAPTURES = _DEMO / "captures"
FAULT_ID = GT_FAULT3.fault_id
WRONG_INSERT = FAULT3_INSERT_NODE  # action: insert(..., peg_red, slot_blue)
RIGHT_INSERT = INSERT_NODE["red"]  # action: insert(..., peg_red, slot_red)


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, default=str) + "\n", encoding="utf-8")


def _collect_names(tree: Mapping[str, Any]) -> List[str]:
    out: List[str] = []

    def walk(node: Mapping[str, Any]) -> None:
        name = str(node.get("name") or "")
        if name:
            out.append(name)
        for child in node.get("children") or []:
            if isinstance(child, Mapping):
                walk(child)

    walk(tree)
    return out


def diff_trees(
    before: Mapping[str, Any], after: Mapping[str, Any]
) -> Dict[str, Any]:
    """Name-level structural/parameter diff between faulty and repaired trees."""
    b_names = _collect_names(before)
    a_names = _collect_names(after)
    removed = [n for n in b_names if n not in a_names]
    added = [n for n in a_names if n not in b_names]
    # Parameter-flavored renames: same arity action/precondition with arg change
    renames: List[Dict[str, str]] = []
    for old in removed:
        for new in list(added):
            if old.split("(", 1)[0] == new.split("(", 1)[0] and old != new:
                renames.append({"from": old, "to": new})
                break
    return {
        "node_count_before": len(b_names),
        "node_count_after": len(a_names),
        "removed_names": removed,
        "added_names": added,
        "apparent_renames": renames,
        "wrong_insert_still_present": WRONG_INSERT in a_names,
        "right_insert_present": RIGHT_INSERT in a_names,
        "slot_blue_mentions_in_tree": sum(1 for n in a_names if "slot_blue" in n),
        "peg_red_slot_blue_mentions": sum(
            1 for n in a_names if "peg_red" in n and "slot_blue" in n
        ),
        "slot_red_insert_action_count": sum(
            1 for n in a_names if n == RIGHT_INSERT
        ),
        "structure_only_param_rebind_candidate": (
            len(removed) > 0
            and len(added) > 0
            and len(b_names) == len(a_names)
            and WRONG_INSERT in removed
            and RIGHT_INSERT in added
        ),
    }


def build_diagnosis_package():
    from btrace.integrations.kios_repair.diagnosis_adapter import (
        build_causal_diagnosis_package,
        load_scenario_artifacts,
    )

    arts = load_scenario_artifacts(FAULT_ID, root=CAPTURES)
    return build_causal_diagnosis_package(arts), arts


def attempt_kios_llm_repair(
    pkg: Any,
    faulty_tree: Mapping[str, Any],
    world: Mapping[str, Any],
    run: Any,
) -> Dict[str, Any]:
    from integration.kios_registry_loop.execution_adapter import KIOSExecutionResult
    from integration.kios_registry_loop.repair_adapter import (
        collect_repair_provenance_metadata,
        is_repair_eligible,
        repair_kios_plan_from_btrace,
    )
    from btrace.integrations.kios_repair.assisted_prompt import compose_assisted_target
    from btrace.integrations.kios_repair.guidance import resolve_assisted_authority

    auth = resolve_assisted_authority(pkg)
    eligible = is_repair_eligible(pkg)
    try:
        assisted_target = compose_assisted_target(
            "is_inserted_to(peg_green, slot_green)", pkg, authority=auth
        )
    except Exception as exc:  # noqa: BLE001
        assisted_target = f"<compose failed: {exc}>"

    # Fault #3 often ends in timeout; still a mission failure for repair.
    mission = "FAILURE" if run.result != "success" else "SUCCESS"
    execution = KIOSExecutionResult(
        status="FAILURE" if mission == "FAILURE" else "SUCCESS",
        mission_outcome=mission,
        tree_status=run.result,
        failed_node=run.final_node,
        final_world_state=run.world_state,
        trace=run.tick_records,
        structure_map=run.structure_map,
        loop_count=run.tick_count,
        summary=run.summary,
    )
    generation = repair_kios_plan_from_btrace(
        target="is_inserted_to(peg_green, slot_green)",
        initial_world_state=dict(world),
        failed_tree=dict(faulty_tree),
        execution=execution,
        diagnosis=pkg,
    )
    llm_tree = generation.repaired_tree
    tree_diff = (
        diff_trees(faulty_tree, llm_tree) if isinstance(llm_tree, Mapping) else None
    )
    return {
        "eligible": eligible,
        "guidance_status": auth.guidance_status,
        "provenance": collect_repair_provenance_metadata(pkg),
        "confirmed_display": getattr(pkg.confirmed_root_cause, "display", None),
        "confirmed_intervention": getattr(
            pkg.confirmed_root_cause, "validated_intervention_kind", None
        ),
        "confirmed_repairability": getattr(
            pkg.confirmed_root_cause, "repairability", None
        ),
        "assisted_target_preview": assisted_target[:5000],
        "llm_repair_status": generation.status,
        "llm_repair_error": generation.error,
        "llm_repaired_tree_present": llm_tree is not None,
        "llm_repaired_tree": llm_tree,
        "llm_tree_diff_vs_faulty": tree_diff,
        "openai_key_present": bool(os.environ.get("OPENAI_API_KEY")),
    }


def apply_surgical_rebind(
    tree: Mapping[str, Any],
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Ground-truth REBIND: rewrite Fault #3 slot_blue bindings back to slot_red.

    Used only as a labeled fallback if live KIOS LLM repair is missing/unusable —
    never silently substituted for the LLM tree without a deviation note.
    """
    repaired = copy.deepcopy(dict(tree))
    changes: List[Dict[str, str]] = []

    def walk(node: Dict[str, Any]) -> None:
        name = str(node.get("name") or "")
        if "slot_blue" in name and ("peg_red" in name or "insert" in name):
            new_name = name.replace("slot_blue", "slot_red")
            if new_name != name:
                changes.append({"from": name, "to": new_name})
                node["name"] = new_name
                if "summary" in node and isinstance(node["summary"], str):
                    node["summary"] = node["summary"].replace("slot_blue", "slot_red")
        for child in node.get("children") or []:
            if isinstance(child, dict):
                walk(child)

    walk(repaired)
    return repaired, {"method": "surgical_string_rebind_slot_blue_to_slot_red", "changes": changes}


def _red_insert_positions(snapshot: Mapping[str, Any]) -> Dict[str, Any]:
    objs = (snapshot or {}).get("objects") or {}
    peg = (objs.get("peg_red") or {}).get("position")
    slot_red = (objs.get("slot_red") or {}).get("position")
    slot_blue = (objs.get("slot_blue") or {}).get("position")
    out: Dict[str, Any] = {
        "peg_red": peg,
        "slot_red": slot_red,
        "slot_blue": slot_blue,
    }
    if peg and slot_red:
        out["dist_peg_red_to_slot_red_m"] = round(
            sum((float(peg[i]) - float(slot_red[i])) ** 2 for i in range(3)) ** 0.5, 4
        )
    if peg and slot_blue:
        out["dist_peg_red_to_slot_blue_m"] = round(
            sum((float(peg[i]) - float(slot_blue[i])) ** 2 for i in range(3)) ** 0.5, 4
        )
    return out


def main() -> None:
    import py_trees
    from btrace.integrations.kios.symbolic_runner import run_kios_skeleton

    py_trees.logging.level = py_trees.logging.Level.ERROR

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M%SZ")
    out = CAPTURES / f"fault3_repair_pybullet_{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    latest = CAPTURES / "fault3_repair_pybullet_latest"
    if latest.is_symlink() or latest.exists():
        if latest.is_symlink() or latest.is_file():
            latest.unlink()
        elif latest.is_dir():
            shutil.rmtree(latest)
    latest.symlink_to(out.name)

    report: Dict[str, Any] = {
        "fault": asdict(GT_FAULT3),
        "stamp": stamp,
        "out_dir": str(out),
        "deviations": [],
    }

    # --- 0. Faulty run + export ---
    faulty_tree = build_fault3_tree()
    world = build_fault3_world()
    run = run_fault3()
    _write_json(out / "00_faulty_tree.json", faulty_tree)
    _write_json(out / "00_initial_world.json", world)
    _write_json(
        out / "01_faulty_tick_records.json",
        {
            "result": run.result,
            "summary": run.summary,
            "final_node": run.final_node,
            "tick_count": run.tick_count,
            "tick_records": run.tick_records,
            "world_state": run.world_state,
        },
    )
    src_diag = CAPTURES / FAULT_ID
    if src_diag.is_dir():
        shutil.copytree(src_diag, out / "02_diagnosis", dirs_exist_ok=True)
    inserted_faulty = [
        r
        for r in (run.world_state or {}).get("relations", [])
        if r.get("name") == "is_inserted_to"
    ]
    report["faulty_run"] = {
        "result": run.result,
        "final_node": (run.final_node or {}).get("name")
        if isinstance(run.final_node, dict)
        else run.final_node,
        "ticks": run.tick_count,
        "is_inserted_to": inserted_faulty,
        "peg_red_in_slot_blue": any(
            r.get("source") == "peg_red" and r.get("target") == "slot_blue"
            for r in inserted_faulty
        ),
        "peg_red_in_slot_red": any(
            r.get("source") == "peg_red" and r.get("target") == "slot_red"
            for r in inserted_faulty
        ),
    }

    # --- 1. Guidance + live KIOS LLM repair ---
    pkg, _arts = build_diagnosis_package()
    llm_info = attempt_kios_llm_repair(pkg, faulty_tree, world, run)
    llm_tree = llm_info.pop("llm_repaired_tree", None)
    _write_json(out / "03_kios_repair_guidance.json", llm_info)
    if llm_tree is not None:
        _write_json(out / "03b_llm_repaired_tree.json", llm_tree)

    report["kios_guidance"] = {
        "eligible": llm_info["eligible"],
        "confirmed_display": llm_info["confirmed_display"],
        "confirmed_intervention": llm_info["confirmed_intervention"],
        "confirmed_repairability": llm_info["confirmed_repairability"],
        "llm_repair_status": llm_info["llm_repair_status"],
        "llm_repair_error": llm_info["llm_repair_error"],
        "openai_key_present": llm_info["openai_key_present"],
        "llm_tree_diff_vs_faulty": llm_info.get("llm_tree_diff_vs_faulty"),
    }

    if llm_info["confirmed_intervention"] != "REBIND_PARAMETER":
        report["deviations"].append(
            "Expected confirmed intervention REBIND_PARAMETER, got "
            f"{llm_info['confirmed_intervention']!r}."
        )

    repaired_tree: Optional[Dict[str, Any]] = None
    repair_source = None
    if llm_tree is not None:
        repaired_tree = copy.deepcopy(dict(llm_tree))
        repair_source = "kios_llm_repair_kios_plan_from_btrace"
        diff = llm_info.get("llm_tree_diff_vs_faulty") or {}
        report["deviations"].append(
            "Live KIOS LLM returned a repaired tree "
            f"(status={llm_info['llm_repair_status']}). Diff summary: "
            f"removed={diff.get('removed_names')}, added={diff.get('added_names')}, "
            f"structure_only_param_rebind_candidate="
            f"{diff.get('structure_only_param_rebind_candidate')}, "
            f"wrong_insert_still_present={diff.get('wrong_insert_still_present')}, "
            f"right_insert_present={diff.get('right_insert_present')}."
        )
        if diff.get("wrong_insert_still_present"):
            report["deviations"].append(
                "LLM repaired tree still contains "
                f"{WRONG_INSERT!r} — REBIND_PARAMETER did not fully correct "
                "the grounded red insert in place."
            )
        if not diff.get("right_insert_present"):
            report["deviations"].append(
                f"LLM repaired tree lacks {RIGHT_INSERT!r}."
            )
        if diff.get("peg_red_slot_blue_mentions", 0) > 0:
            report["deviations"].append(
                "LLM repaired tree still has peg_red bound to slot_blue in "
                f"{diff.get('peg_red_slot_blue_mentions')} node name(s)."
            )
        elif diff.get("slot_blue_mentions_in_tree", 0) > 0:
            # Legitimate blue color block still mentions slot_blue — not a fault residue.
            pass
    else:
        report["deviations"].append(
            f"Live KIOS LLM repair unavailable (status={llm_info['llm_repair_status']}, "
            f"error={llm_info['llm_repair_error']!r}). Applying labeled surgical "
            "slot_blue→slot_red rebind fallback so PyBullet still has a tree to run."
        )
        repaired_tree, surg_meta = apply_surgical_rebind(faulty_tree)
        repair_source = "surgical_rebind_fallback"
        _write_json(out / "03c_surgical_rebind_meta.json", surg_meta)

    assert repaired_tree is not None
    _write_json(out / "04_repaired_tree.json", repaired_tree)
    _write_json(
        out / "04_repair_source.json",
        {
            "repair_source": repair_source,
            "diff_vs_faulty": diff_trees(faulty_tree, repaired_tree),
        },
    )
    report["repair_source"] = repair_source
    report["repaired_tree_diff_vs_faulty"] = diff_trees(faulty_tree, repaired_tree)

    # Symbolic re-run on clean world (correct can_insert_to(peg_red, slot_red)).
    # Keep targets visible like Fault #3 diagnosis path so unmet goals stay honest.
    sym = run_kios_skeleton(
        repaired_tree,
        make_clean_world(),
        loop_max=100,
        exclude_node_types=[],  # keep targets
    )
    inserted_sym = [
        r
        for r in sym.world_state.get("relations", [])
        if r.get("name") == "is_inserted_to"
    ]
    _write_json(
        out / "05_repaired_symbolic_run.json",
        {
            "result": sym.result,
            "ticks": sym.tick_count,
            "final_node": sym.final_node,
            "inserted": inserted_sym,
            "peg_red_in_slot_red": any(
                r.get("source") == "peg_red" and r.get("target") == "slot_red"
                for r in inserted_sym
            ),
            "peg_red_in_slot_blue": any(
                r.get("source") == "peg_red" and r.get("target") == "slot_blue"
                for r in inserted_sym
            ),
        },
    )
    report["repaired_symbolic"] = {
        "result": sym.result,
        "ticks": sym.tick_count,
        "success": sym.result == "success",
        "peg_red_in_slot_red": any(
            r.get("source") == "peg_red" and r.get("target") == "slot_red"
            for r in inserted_sym
        ),
        "peg_red_in_slot_blue": any(
            r.get("source") == "peg_red" and r.get("target") == "slot_blue"
            for r in inserted_sym
        ),
        "inserted": inserted_sym,
    }
    if sym.result != "success":
        report["deviations"].append(
            f"Repaired tree did not succeed symbolically: {sym.result}"
        )
    if report["repaired_symbolic"]["peg_red_in_slot_blue"]:
        report["deviations"].append(
            "Symbolic repaired run still has is_inserted_to(peg_red, slot_blue)."
        )
    if not report["repaired_symbolic"]["peg_red_in_slot_red"]:
        report["deviations"].append(
            "Symbolic repaired run missing is_inserted_to(peg_red, slot_red)."
        )

    # --- 3. PyBullet (all 3 pairs) ---
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    shutil.copy(CONFIG_PATH, out / "06_pybullet_config.json")
    frames_dir = out / "07_frames"
    try:
        pb = execute_repaired_on_pybullet(
            repaired_tree,
            make_clean_world(),
            config,
            frames_dir=frames_dir,
            timeout_sec=120.0,
        )
    except Exception as exc:  # noqa: BLE001
        pb = {"error": f"{type(exc).__name__}: {exc}"}
        report["deviations"].append(f"PyBullet execution failed: {exc}")

    if isinstance(pb, dict) and not pb.get("error"):
        pb["red_pair_geometry"] = _red_insert_positions(pb.get("pybullet_snapshot") or {})
        world_ins = pb.get("world_is_inserted_to") or []
        pb["peg_red_world_targets"] = [
            r.get("target") for r in world_ins if r.get("source") == "peg_red"
        ]
        insert_ev = pb.get("insert_events") or []
        pb["peg_red_insert_events"] = [
            e for e in insert_ev if e.get("object") == "peg_red" or e.get("insertable") == "peg_red"
        ]
    _write_json(out / "07_pybullet_execution.json", pb)

    video = None
    if isinstance(pb, dict) and pb.get("frame_paths"):
        video = stitch_frames_to_mp4(pb["frame_paths"], out / "08_pybullet_run.mp4")

    red_geom = (pb.get("red_pair_geometry") if isinstance(pb, dict) else None) or {}
    report["pybullet"] = {
        "error": pb.get("error") if isinstance(pb, dict) else None,
        "kios_result": (pb.get("kios_tree_result") or {}).get("result")
        if isinstance(pb, dict)
        else None,
        "last_status": pb.get("last_status") if isinstance(pb, dict) else None,
        "insert_events": pb.get("insert_events") if isinstance(pb, dict) else None,
        "peg_red_insert_events": pb.get("peg_red_insert_events")
        if isinstance(pb, dict)
        else None,
        "peg_red_world_targets": pb.get("peg_red_world_targets")
        if isinstance(pb, dict)
        else None,
        "goal_pairs_satisfied": pb.get("goal_pairs_satisfied")
        if isinstance(pb, dict)
        else None,
        "world_is_inserted_to": pb.get("world_is_inserted_to")
        if isinstance(pb, dict)
        else None,
        "red_pair_geometry": red_geom,
        "bodies_in_scene": pb.get("bodies_in_scene") if isinstance(pb, dict) else None,
        "n_frames": len(pb.get("frame_paths") or []) if isinstance(pb, dict) else 0,
        "video": video,
        "success_symbolic_world": pb.get("success_symbolic_world")
        if isinstance(pb, dict)
        else None,
    }

    if isinstance(pb, dict) and not pb.get("error"):
        targets = pb.get("peg_red_world_targets") or []
        if "slot_red" not in targets:
            report["deviations"].append(
                f"PyBullet world missing is_inserted_to(peg_red, slot_red); "
                f"got peg_red→{targets}."
            )
        if "slot_blue" in targets:
            report["deviations"].append(
                "PyBullet world still has is_inserted_to(peg_red, slot_blue)."
            )
        d_red = red_geom.get("dist_peg_red_to_slot_red_m")
        d_blue = red_geom.get("dist_peg_red_to_slot_blue_m")
        if d_red is not None and d_blue is not None:
            if d_red > 0.05:
                report["deviations"].append(
                    f"peg_red not co-located with slot_red after run "
                    f"(dist={d_red}m; dist_to_slot_blue={d_blue}m)."
                )
            elif d_blue is not None and d_blue < d_red:
                report["deviations"].append(
                    f"peg_red closer to slot_blue ({d_blue}m) than slot_red ({d_red}m)."
                )
            else:
                report["deviations"].append(
                    f"Geometry check: peg_red↔slot_red={d_red}m, "
                    f"peg_red↔slot_blue={d_blue}m (red should be nearer)."
                )

    _write_json(out / "09_run_report.json", report)
    print(json.dumps(report, indent=2, default=str))
    if not report["repaired_symbolic"].get("success"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
