#!/usr/bin/env python3
"""
Fault #5 only — diagnosis → STATE_INITIALIZATION_REPAIR → KIOS repair → PyBullet.

Does not batch other faults. Exports under
``captures/fault5_repair_pybullet_<stamp>/``.

Honest classification of STATE_INITIALIZATION_REPAIR:
  BTRACE counterfactual is State(hold(left_hand, clampgripper))=TRUE at init.
  KIOS ``repair_kios_plan_from_btrace`` only extracts a ``behavior_tree`` from
  the LLM response (no repaired-world channel). The assisted prompt also tells
  the model to address the cause *in the tree* (REPAIR_HINT_ONLY). So we must
  observe whether the returned tree is unchanged, gains a compensating
  change_tool / hold producer, or something else — and whether any world JSON
  appears in raw_repair_output.
"""

from __future__ import annotations

import copy
import json
import os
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
    HAND,
    HOLD_START_TOOL,
    START_TOOL,
    TOOL,
    build_clean_tree,
    make_clean_world,
)
from peg_slot_demo.faults import (  # noqa: E402
    GT_FAULT5,
    FAULT5_TOOL,
    build_fault5_world,
    run_fault5,
)
from peg_slot_demo.stage_fault1_repair_pybullet import (  # noqa: E402
    CONFIG_PATH,
    execute_repaired_on_pybullet,
    stitch_frames_to_mp4,
)

CAPTURES = _DEMO / "captures"
FAULT_ID = GT_FAULT5.fault_id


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


def _hold_targets(world: Mapping[str, Any]) -> List[Tuple[str, str]]:
    return [
        (str(r.get("source")), str(r.get("target")))
        for r in (world.get("relations") or [])
        if r.get("name") == "hold"
    ]


def diff_trees(before: Mapping[str, Any], after: Mapping[str, Any]) -> Dict[str, Any]:
    b_names = _collect_names(before)
    a_names = _collect_names(after)
    removed = [n for n in b_names if n not in a_names]
    added = [n for n in a_names if n not in b_names]
    change_tool_added = [n for n in added if "change_tool" in n]
    change_tool_removed = [n for n in removed if "change_tool" in n]
    return {
        "node_count_before": len(b_names),
        "node_count_after": len(a_names),
        "identical_name_multiset": sorted(b_names) == sorted(a_names),
        "removed_names": removed,
        "added_names": added,
        "change_tool_names_added": change_tool_added,
        "change_tool_names_removed": change_tool_removed,
        "mentions_parallelgripper": sum(1 for n in a_names if FAULT5_TOOL in n),
        "mentions_clampgripper": sum(1 for n in a_names if START_TOOL in n),
        "mentions_peggripper": sum(1 for n in a_names if TOOL in n),
    }


def classify_state_init_repair(
    *,
    faulty_tree: Mapping[str, Any],
    faulty_world: Mapping[str, Any],
    llm_tree: Optional[Mapping[str, Any]],
    raw: Optional[Mapping[str, Any]],
) -> Dict[str, Any]:
    """Classify whether repair looks like world-init vs compensating tree edit."""
    raw = raw or {}
    world_keys = [
        k
        for k in raw.keys()
        if "world" in str(k).lower() or str(k) in {"objects", "relations", "constraints"}
    ]
    extracted_worlds: Dict[str, Any] = {}
    for k in world_keys:
        val = raw.get(k)
        if isinstance(val, dict) and (
            "relations" in val or "objects" in val or "behavior_tree" not in val
        ):
            extracted_worlds[k] = {
                "hold_pairs": _hold_targets(val),
                "keys": sorted(val.keys()),
            }

    tree_diff = (
        diff_trees(faulty_tree, llm_tree) if isinstance(llm_tree, Mapping) else None
    )
    mode = "unknown"
    detail = ""
    if llm_tree is None:
        mode = "no_tree"
        detail = "LLM returned no behavior_tree"
    elif tree_diff and tree_diff["identical_name_multiset"] and not tree_diff["removed_names"]:
        mode = "tree_unchanged"
        detail = (
            "Returned tree name multiset matches faulty/clean tree — no compensating "
            "action inserted. STATE_INITIALIZATION_REPAIR was not realized as a world "
            "edit via this API (no repaired-world channel)."
        )
    elif tree_diff and (
        tree_diff["change_tool_names_added"]
        or any(FAULT5_TOOL in n for n in (tree_diff["added_names"] or []))
    ):
        mode = "compensating_tree_edit"
        detail = (
            "Tree changed in a way consistent with establishing hold via runtime "
            f"actions (added={tree_diff['added_names']}). Not a direct initial-world edit."
        )
    elif tree_diff and (tree_diff["added_names"] or tree_diff["removed_names"]):
        mode = "other_tree_edit"
        detail = (
            f"Tree changed (removed={tree_diff['removed_names']}, "
            f"added={tree_diff['added_names']}) but not an obvious parallelgripper "
            "change_tool compensation."
        )
    if extracted_worlds:
        detail += f" Raw response also contained world-like keys: {sorted(extracted_worlds)}."

    return {
        "classification": mode,
        "detail": detail,
        "tree_diff": tree_diff,
        "raw_top_level_keys": sorted(raw.keys()) if raw else [],
        "raw_world_like_fields": extracted_worlds,
        "faulty_hold_pairs": _hold_targets(faulty_world),
        "api_extracts_only_behavior_tree": True,
        "guidance_repairability": "REPAIR_HINT_ONLY",
        "btrace_counterfactual": f"State({HOLD_START_TOOL})=TRUE",
        "note_user_wording": (
            "Fault #5 fails at precondition hold(left_hand, clampgripper) on tick 1 "
            f"(world starts with {FAULT5_TOOL}), not hold(peggripper) — peggripper is "
            "the post-change_tool working tool."
        ),
    }


def apply_surgical_state_init(world: Mapping[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Ground-truth STATE_INITIALIZATION_REPAIR on the world (not the tree)."""
    repaired = copy.deepcopy(dict(world))
    before = _hold_targets(repaired)
    new_rels = []
    replaced = False
    for r in repaired.get("relations") or []:
        if r.get("name") == "hold" and r.get("source") == HAND:
            new_rels.append({"source": HAND, "name": "hold", "target": START_TOOL})
            replaced = True
        else:
            new_rels.append(r)
    if not replaced:
        new_rels.append({"source": HAND, "name": "hold", "target": START_TOOL})
    repaired["relations"] = new_rels
    return repaired, {
        "method": "surgical_hold_rebind",
        "before_hold_pairs": before,
        "after_hold_pairs": _hold_targets(repaired),
        "predicate": HOLD_START_TOOL,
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

    execution = KIOSExecutionResult(
        status="FAILURE",
        mission_outcome="FAILURE",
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
    raw = generation.raw_repair_output
    classification = classify_state_init_repair(
        faulty_tree=faulty_tree,
        faulty_world=world,
        llm_tree=llm_tree,
        raw=raw if isinstance(raw, Mapping) else None,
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
        "raw_repair_output": raw,
        "state_init_classification": classification,
        "openai_key_present": bool(os.environ.get("OPENAI_API_KEY")),
    }


def main() -> None:
    import py_trees
    from btrace.integrations.kios.symbolic_runner import run_kios_skeleton

    py_trees.logging.level = py_trees.logging.Level.ERROR

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M%SZ")
    out = CAPTURES / f"fault5_repair_pybullet_{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    latest = CAPTURES / "fault5_repair_pybullet_latest"
    if latest.exists() or latest.is_symlink():
        if latest.is_symlink() or latest.is_file():
            latest.unlink()
        elif latest.is_dir():
            shutil.rmtree(latest)
    latest.symlink_to(out.name)

    report: Dict[str, Any] = {
        "fault": asdict(GT_FAULT5),
        "stamp": stamp,
        "out_dir": str(out),
        "deviations": [],
    }

    # --- 0. Faulty run ---
    faulty_tree = build_clean_tree()  # Fault #5 does not change the tree
    world = build_fault5_world()
    run = run_fault5()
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
    report["faulty_run"] = {
        "result": run.result,
        "final_node": (run.final_node or {}).get("name")
        if isinstance(run.final_node, dict)
        else run.final_node,
        "ticks": run.tick_count,
        "initial_hold_pairs": _hold_targets(world),
    }

    # --- 1. Guidance + live KIOS repair ---
    pkg, _ = build_diagnosis_package()
    llm_info = attempt_kios_llm_repair(pkg, faulty_tree, world, run)
    llm_tree = llm_info.pop("llm_repaired_tree", None)
    raw_out = llm_info.pop("raw_repair_output", None)
    classification = llm_info.get("state_init_classification") or {}
    _write_json(out / "03_kios_repair_guidance.json", llm_info)
    if raw_out is not None:
        _write_json(out / "03c_raw_repair_output.json", raw_out)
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
        "state_init_classification": classification,
    }

    if llm_info["confirmed_intervention"] != "STATE_INITIALIZATION_REPAIR":
        report["deviations"].append(
            "Expected STATE_INITIALIZATION_REPAIR, got "
            f"{llm_info['confirmed_intervention']!r}."
        )

    report["deviations"].append(
        "API/channel fact: repair_kios_plan_from_btrace only extracts "
        "behavior_tree from the LLM response — there is no first-class "
        "repaired initial_world_state output. Assisted prompt labels "
        "STATE_INITIALIZATION_REPAIR as REPAIR_HINT_ONLY and instructs the "
        "model to address the cause in the tree."
    )
    report["deviations"].append(
        f"Observed classification={classification.get('classification')}: "
        f"{classification.get('detail')}"
    )

    # Decide what to execute as primary "repaired" artifacts.
    # Always keep LLM output; if it does not repair, also run BTRACE-faithful
    # surgical world init (clean tree + hold→clampgripper) as a labeled secondary.
    llm_tree_safe = copy.deepcopy(dict(llm_tree)) if llm_tree else None
    repaired_tree = copy.deepcopy(llm_tree_safe) if llm_tree_safe else copy.deepcopy(faulty_tree)
    repaired_world = copy.deepcopy(world)
    repair_source = "kios_llm_tree_only"
    world_source = "faulty_world_unchanged"

    mode = classification.get("classification")
    if mode in {"compensating_tree_edit", "other_tree_edit"}:
        repair_source = f"kios_llm_{mode}"
        world_source = "faulty_world_unchanged"
        report["deviations"].append(
            "Primary execution uses the LLM tree against the original Fault #5 world "
            f"(hold {FAULT5_TOOL}) — testing tree-only compensation."
        )
    elif mode == "tree_unchanged":
        repaired_world, world_meta = apply_surgical_state_init(world)
        world_source = "surgical_state_initialization"
        repair_source = "kios_llm_tree_unchanged_plus_surgical_world"
        _write_json(out / "03d_surgical_world_init_meta.json", world_meta)
        report["deviations"].append(
            "LLM returned an unchanged tree. Applying surgical world init "
            f"(hold→{START_TOOL}) for primary execution."
        )
    elif llm_tree is None:
        repaired_tree = copy.deepcopy(faulty_tree)
        repaired_world, world_meta = apply_surgical_state_init(world)
        world_source = "surgical_state_initialization"
        repair_source = "surgical_world_only_llm_unavailable"
        _write_json(out / "03d_surgical_world_init_meta.json", world_meta)
        report["deviations"].append(
            f"LLM unavailable ({llm_info['llm_repair_status']}); surgical world init only."
        )

    for key, info in (classification.get("raw_world_like_fields") or {}).items():
        holds = info.get("hold_pairs") or []
        if (HAND, START_TOOL) in [(a, b) for a, b in holds]:
            candidate = (raw_out or {}).get(key)
            if isinstance(candidate, dict) and "relations" in candidate:
                repaired_world = copy.deepcopy(candidate)
                world_source = f"llm_raw_field:{key}"
                report["deviations"].append(
                    f"Using world from raw_repair_output[{key!r}] (hold={holds})."
                )
                break

    _write_json(out / "04_repaired_tree.json", repaired_tree)
    _write_json(out / "04_repaired_world.json", repaired_world)
    _write_json(
        out / "04_repair_source.json",
        {
            "repair_source": repair_source,
            "world_source": world_source,
            "tree_diff_vs_faulty": diff_trees(faulty_tree, repaired_tree),
            "hold_pairs_repaired_world": _hold_targets(repaired_world),
            "classification": classification,
        },
    )
    report["repair_source"] = repair_source
    report["world_source"] = world_source
    report["repaired_hold_pairs"] = _hold_targets(repaired_world)
    report["repaired_tree_diff_vs_faulty"] = diff_trees(faulty_tree, repaired_tree)

    # --- 2. Symbolic (primary = LLM path) ---
    sym = run_kios_skeleton(
        repaired_tree,
        repaired_world,
        loop_max=100,
        exclude_node_types=["target"],
    )
    inserted = [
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
            "inserted": inserted,
            "hold_pairs_final": _hold_targets(sym.world_state),
            "path": "primary_llm_or_selected",
        },
    )
    report["repaired_symbolic"] = {
        "result": sym.result,
        "ticks": sym.tick_count,
        "success": sym.result == "success",
        "inserted": inserted,
        "all_three_pairs": {
            "peg_red->slot_red": any(
                r.get("source") == "peg_red" and r.get("target") == "slot_red"
                for r in inserted
            ),
            "peg_blue->slot_blue": any(
                r.get("source") == "peg_blue" and r.get("target") == "slot_blue"
                for r in inserted
            ),
            "peg_green->slot_green": any(
                r.get("source") == "peg_green" and r.get("target") == "slot_green"
                for r in inserted
            ),
        },
    }
    if sym.result != "success":
        report["deviations"].append(
            f"Primary (LLM-selected) symbolic run failed: {sym.result}."
        )

    # Control: LLM tree on faulty world (always)
    control = run_kios_skeleton(
        copy.deepcopy(llm_tree_safe) if llm_tree_safe else faulty_tree,
        copy.deepcopy(world),
        loop_max=100,
        exclude_node_types=["target"],
    )
    _write_json(
        out / "05b_control_llm_tree_on_faulty_world.json",
        {
            "result": control.result,
            "ticks": control.tick_count,
            "final_node": control.final_node,
            "success": control.result == "success",
        },
    )
    report["control_llm_tree_on_faulty_world"] = {
        "result": control.result,
        "success": control.result == "success",
        "ticks": control.tick_count,
    }

    # BTRACE-faithful STATE_INIT: original clean tree + surgical world hold fix.
    faithful_world, world_meta = apply_surgical_state_init(world)
    _write_json(out / "03d_surgical_world_init_meta.json", world_meta)
    _write_json(out / "04b_btrace_faithful_tree.json", faulty_tree)  # clean tree
    _write_json(out / "04b_btrace_faithful_world.json", faithful_world)
    faithful_sym = run_kios_skeleton(
        faulty_tree,
        faithful_world,
        loop_max=100,
        exclude_node_types=["target"],
    )
    faithful_inserted = [
        r
        for r in faithful_sym.world_state.get("relations", [])
        if r.get("name") == "is_inserted_to"
    ]
    _write_json(
        out / "05c_btrace_faithful_symbolic_run.json",
        {
            "result": faithful_sym.result,
            "ticks": faithful_sym.tick_count,
            "final_node": faithful_sym.final_node,
            "inserted": faithful_inserted,
            "hold_pairs_initial": _hold_targets(faithful_world),
            "note": (
                "Clean/original tree + State(hold(left_hand, clampgripper))=TRUE "
                "via surgical world edit — the BTRACE counterfactual for "
                "STATE_INITIALIZATION_REPAIR, not the LLM tree."
            ),
        },
    )
    report["btrace_faithful_state_init"] = {
        "result": faithful_sym.result,
        "success": faithful_sym.result == "success",
        "ticks": faithful_sym.tick_count,
        "inserted": faithful_inserted,
        "hold_pairs": _hold_targets(faithful_world),
        "all_three_pairs": {
            "peg_red->slot_red": any(
                r.get("source") == "peg_red" and r.get("target") == "slot_red"
                for r in faithful_inserted
            ),
            "peg_blue->slot_blue": any(
                r.get("source") == "peg_blue" and r.get("target") == "slot_blue"
                for r in faithful_inserted
            ),
            "peg_green->slot_green": any(
                r.get("source") == "peg_green" and r.get("target") == "slot_green"
                for r in faithful_inserted
            ),
        },
    }
    report["deviations"].append(
        "Also ran BTRACE-faithful STATE_INITIALIZATION_REPAIR: original tree + "
        f"surgical hold→{START_TOOL}. Symbolic="
        f"{faithful_sym.result}."
    )

    def _pybullet_config_for_world(world_state: Mapping[str, Any]) -> Dict[str, Any]:
        cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        holds = _hold_targets(world_state)
        hand_hold = next((t for s, t in holds if s == HAND), None)
        if hand_hold:
            cfg = copy.deepcopy(cfg)
            cfg["initial_tool"] = hand_hold
        tool_names = {t["name"] for t in cfg.get("tools") or []}
        if hand_hold == FAULT5_TOOL and FAULT5_TOOL not in tool_names:
            peg_tool = next(t for t in cfg["tools"] if t["name"] == TOOL)
            parallel = copy.deepcopy(peg_tool)
            parallel["name"] = FAULT5_TOOL
            parallel["geometry"] = dict(parallel.get("geometry") or {})
            parallel["geometry"]["color"] = [0.35, 0.55, 0.75, 1.0]
            cfg = copy.deepcopy(cfg)
            cfg["tools"].append(parallel)
            cfg["initial_tool"] = FAULT5_TOOL
        return cfg

    def _run_pb(
        tree: Mapping[str, Any],
        world_state: Mapping[str, Any],
        *,
        frames_subdir: str,
        video_name: str,
        label: str,
    ) -> Dict[str, Any]:
        import subprocess
        import time

        # Prior crashed PyBullet runs can leave 12000 occupied.
        subprocess.run(
            ["fuser", "-k", "12000/tcp"],
            check=False,
            capture_output=True,
        )
        time.sleep(2.0)
        cfg = _pybullet_config_for_world(world_state)
        frames_dir = out / frames_subdir
        try:
            result = execute_repaired_on_pybullet(
                tree,
                world_state,
                cfg,
                frames_dir=frames_dir,
                timeout_sec=120.0,
            )
        except Exception as exc:  # noqa: BLE001
            result = {"error": f"{type(exc).__name__}: {exc}", "frame_paths": []}
            report["deviations"].append(f"PyBullet ({label}) failed: {exc}")
        if isinstance(result, dict):
            result["executed_path"] = label
            result["config_initial_tool"] = cfg.get("initial_tool")
            if result.get("error"):
                report["deviations"].append(
                    f"PyBullet ({label}) reported error: {result.get('error')}"
                )
        video_path = None
        if isinstance(result, dict) and result.get("frame_paths"):
            video_path = stitch_frames_to_mp4(
                result["frame_paths"], out / video_name
            )
        subprocess.run(
            ["fuser", "-k", "12000/tcp"],
            check=False,
            capture_output=True,
        )
        time.sleep(1.0)
        return {
            "label": label,
            "result": result,
            "video": video_path,
            "config": cfg,
        }

    # Primary video = automated path on faulty world (even when it fails).
    # Surgical success is secondary (08b) so failed runs are still on film.
    shutil.copy(CONFIG_PATH, out / "06_pybullet_config_base.json")
    auto_tree = (
        copy.deepcopy(llm_tree_safe) if llm_tree_safe else copy.deepcopy(faulty_tree)
    )
    auto_world = copy.deepcopy(world)  # faulty hold unchanged
    auto_pb = _run_pb(
        auto_tree,
        auto_world,
        frames_subdir="07_frames_automated",
        video_name="08_pybullet_run.mp4",
        label="automated_llm_tree_on_faulty_world",
    )
    # Malformed LLM trees can crash PyBullet before any frames (e.g. bad put_down
    # args). Fall back to the original faulty tree so we still get a video of
    # the known failure locus.
    if not auto_pb.get("video"):
        report["deviations"].append(
            "Automated LLM tree produced no PyBullet frames; falling back to "
            "original faulty tree on faulty world for 08_pybullet_run.mp4."
        )
        auto_pb = _run_pb(
            faulty_tree,
            auto_world,
            frames_subdir="07_frames_automated_fallback",
            video_name="08_pybullet_run.mp4",
            label="faulty_tree_on_faulty_world_video_fallback",
        )
    _write_json(out / "06_pybullet_config.json", auto_pb["config"])
    _write_json(out / "07_pybullet_execution.json", auto_pb["result"])
    report["deviations"].append(
        "Primary 08_pybullet_run.mp4 is the automated/faulty path on the faulty "
        "world (expected to fail) — not the surgical fallback."
    )

    surgical_pb = None
    if faithful_sym.result == "success":
        surgical_pb = _run_pb(
            faulty_tree,
            faithful_world,
            frames_subdir="07_frames_surgical",
            video_name="08b_pybullet_surgical_run.mp4",
            label="btrace_faithful_state_init_surgical",
        )
        _write_json(out / "07b_pybullet_surgical_execution.json", surgical_pb["result"])
        report["deviations"].append(
            "Also captured 08b_pybullet_surgical_run.mp4 for BTRACE-faithful "
            "STATE_INITIALIZATION (surgical world init)."
        )

    pb = auto_pb["result"] if isinstance(auto_pb["result"], dict) else {}
    report["pybullet"] = {
        "executed_path": auto_pb.get("label")
        or "automated_llm_tree_on_faulty_world",
        "error": pb.get("error"),
        "kios_result": (pb.get("kios_tree_result") or {}).get("result"),
        "last_status": pb.get("last_status"),
        "insert_events": pb.get("insert_events"),
        "goal_pairs_satisfied": pb.get("goal_pairs_satisfied"),
        "world_is_inserted_to": pb.get("world_is_inserted_to"),
        "bodies_in_scene": pb.get("bodies_in_scene"),
        "success_symbolic_world": pb.get("success_symbolic_world"),
        "n_frames": len(pb.get("frame_paths") or []),
        "video": auto_pb.get("video"),
        "config_initial_tool": (auto_pb.get("config") or {}).get("initial_tool"),
        "note": (
            "08_pybullet_run.mp4 = automated/faulty path (may fail). "
            "08b_pybullet_surgical_run.mp4 = surgical STATE_INIT when available."
        ),
    }
    if surgical_pb is not None:
        spb = surgical_pb["result"] if isinstance(surgical_pb["result"], dict) else {}
        report["pybullet_surgical"] = {
            "executed_path": "btrace_faithful_state_init_surgical",
            "error": spb.get("error"),
            "kios_result": (spb.get("kios_tree_result") or {}).get("result"),
            "goal_pairs_satisfied": spb.get("goal_pairs_satisfied"),
            "success_symbolic_world": spb.get("success_symbolic_world"),
            "n_frames": len(spb.get("frame_paths") or []),
            "video": surgical_pb.get("video"),
        }
    if isinstance(pb, dict) and not pb.get("error"):
        gps = pb.get("goal_pairs_satisfied") or {}
        if not all(gps.values()):
            report["deviations"].append(
                f"Automated PyBullet goal pairs incomplete (expected for #5): {gps}"
            )
    if not auto_pb.get("video"):
        report["deviations"].append(
            "WARNING: automated 08_pybullet_run.mp4 was not produced."
        )

    _write_json(out / "09_run_report.json", report)
    print(json.dumps(report, indent=2, default=str))
    # Exit 0 if either LLM path or BTRACE-faithful path succeeded — report carries truth.
    if not (
        report["repaired_symbolic"].get("success")
        or report["btrace_faithful_state_init"].get("success")
    ):
        raise SystemExit(1)
    if not auto_pb.get("video"):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
