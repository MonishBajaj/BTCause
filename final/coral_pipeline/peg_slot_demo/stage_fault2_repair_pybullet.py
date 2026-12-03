#!/usr/bin/env python3
"""
Fault #2 — INSERT_BEHAVIOR repair chain (live KIOS only).

Fresh diagnosis → confirmed MISSING_BEHAVIOR_CANDIDATE / INSERT_BEHAVIOR
guidance → ``repair_kios_plan_from_btrace`` → execute whatever tree the
automated channel returns on ConfigurablePyBullet (3 peg/slot pairs).

No surgical / hand-authored INSERT for the executed path. The clean-tree
``change_tool`` subtree is exported only as a comparison reference so we can
report honestly whether KIOS restored that producer or invented a different
structure that still establishes ``hold(left_hand, peggripper)``.

Capture dir: ``captures/fault2_repair_pybullet_<stamp>/``
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import sys
from collections import Counter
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

# Load OpenAI key the same way prior fault1/3/5 captures did.
for env_path in (
    _REPO / "kios-main" / ".env",
    Path.home() / "Documents" / "kios-main" / ".env",
):
    if not env_path.is_file():
        continue
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val

from peg_slot_demo.base_tree import (  # noqa: E402
    CHANGE_TOOL_ACTION,
    CHANGE_TOOL_NODE,
    CHANGE_TOOL_SELECTOR,
    CHANGE_TOOL_SEQUENCE,
    COLORS,
    HOLD_PEGGRIPPER,
    HOLD_START_TOOL,
    build_clean_tree,
    equip_peggripper_selector,
    make_clean_world,
)
from peg_slot_demo.diagnose import SCENARIOS, diagnose_scenario  # noqa: E402
from peg_slot_demo.faults import (  # noqa: E402
    GT_FAULT2,
    build_fault2_tree,
    run_fault2,
)
from peg_slot_demo.stage_fault1_repair_pybullet import (  # noqa: E402
    CONFIG_PATH,
    execute_repaired_on_pybullet,
    stitch_frames_to_mp4,
)

CAPTURES = _DEMO / "captures"
FAULT_ID = GT_FAULT2.fault_id
CAPTURE_PREFIX = "fault2_repair_pybullet"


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


def _find_named_subtree(
    tree: Mapping[str, Any], name: str
) -> Optional[Dict[str, Any]]:
    if str(tree.get("name") or "") == name:
        return dict(tree)
    for child in tree.get("children") or []:
        if isinstance(child, Mapping):
            hit = _find_named_subtree(child, name)
            if hit is not None:
                return hit
    return None


def _child_index_of(tree: Mapping[str, Any], child_name: str) -> Optional[int]:
    kids = tree.get("children") or []
    for i, child in enumerate(kids):
        if isinstance(child, Mapping) and str(child.get("name") or "") == child_name:
            return i
    return None


def diff_trees(
    before: Mapping[str, Any], after: Mapping[str, Any]
) -> Dict[str, Any]:
    b_names = _collect_names(before)
    a_names = _collect_names(after)
    b_count = Counter(b_names)
    a_count = Counter(a_names)
    removed = sorted((b_count - a_count).elements())
    added = sorted((a_count - b_count).elements())
    change_tool_added = [n for n in added if "change_tool" in n]
    change_tool_removed = [n for n in removed if "change_tool" in n]
    hold_peg_added = [n for n in added if HOLD_PEGGRIPPER in n]
    return {
        "node_count_before": len(b_names),
        "node_count_after": len(a_names),
        "removed_names": removed,
        "added_names": added,
        "identical_name_multiset": b_count == a_count,
        "change_tool_names_added": change_tool_added,
        "change_tool_names_removed": change_tool_removed,
        "hold_peggripper_names_added": hold_peg_added,
        "change_tool_selector_present_before": CHANGE_TOOL_SELECTOR in b_names,
        "change_tool_selector_present_after": CHANGE_TOOL_SELECTOR in a_names,
        "change_tool_action_present_after": CHANGE_TOOL_NODE in a_names,
        "change_tool_sequence_present_after": CHANGE_TOOL_SEQUENCE in a_names,
        "any_change_tool_mention_after": any("change_tool" in n for n in a_names),
        "hold_start_tool_precondition_after": any(
            HOLD_START_TOOL in n and n.startswith("precondition:") for n in a_names
        ),
    }


def compare_to_clean_change_tool(
    repaired: Mapping[str, Any], clean: Mapping[str, Any]
) -> Dict[str, Any]:
    """Did KIOS restore the original equip_peggripper / change_tool package?"""
    clean_ct = equip_peggripper_selector()
    repaired_ct = _find_named_subtree(repaired, CHANGE_TOOL_SELECTOR)
    clean_names = _collect_names(clean_ct)
    repaired_ct_names = _collect_names(repaired_ct) if repaired_ct else []
    clean_root_children = [
        str(c.get("name") or "")
        for c in (clean.get("children") or [])
        if isinstance(c, Mapping)
    ]
    repaired_root_children = [
        str(c.get("name") or "")
        for c in (repaired.get("children") or [])
        if isinstance(c, Mapping)
    ]
    return {
        "clean_change_tool_selector": CHANGE_TOOL_SELECTOR,
        "clean_change_tool_subtree_names": clean_names,
        "repaired_has_exact_selector_name": repaired_ct is not None,
        "repaired_change_tool_subtree_names": repaired_ct_names,
        "subtree_name_multiset_matches_clean": (
            Counter(clean_names) == Counter(repaired_ct_names)
            if repaired_ct is not None
            else False
        ),
        "subtree_json_equal_to_clean_package": (
            json.dumps(repaired_ct, sort_keys=True)
            == json.dumps(clean_ct, sort_keys=True)
            if repaired_ct is not None
            else False
        ),
        "clean_root_child_index_of_change_tool": _child_index_of(
            clean, CHANGE_TOOL_SELECTOR
        ),
        "repaired_root_child_index_of_change_tool": _child_index_of(
            repaired, CHANGE_TOOL_SELECTOR
        ),
        "change_tool_is_leading_root_child_in_clean": (
            clean_root_children[:1] == [CHANGE_TOOL_SELECTOR]
        ),
        "change_tool_is_leading_root_child_in_repaired": (
            repaired_root_children[:1] == [CHANGE_TOOL_SELECTOR]
        ),
        "clean_root_children": clean_root_children,
        "repaired_root_children": repaired_root_children,
        "alternate_hold_peggripper_producers": [
            n
            for n in _collect_names(repaired)
            if HOLD_PEGGRIPPER in n
            and n.startswith("action:")
            and "change_tool" not in n
        ],
        "load_tool_or_other_equip_actions": [
            n
            for n in _collect_names(repaired)
            if n.startswith("action:")
            and any(
                tok in n
                for tok in ("load_tool", "unload_tool", "change_tool", "tool_change")
            )
        ],
    }


def inserted_relations(world_state: Mapping[str, Any]) -> List[Dict[str, Any]]:
    return [
        r
        for r in (world_state or {}).get("relations", [])
        if r.get("name") == "is_inserted_to"
    ]


def all_three_inserted(world_state: Mapping[str, Any]) -> Dict[str, bool]:
    inserted = {
        (r.get("source"), r.get("target")) for r in inserted_relations(world_state)
    }
    return {
        color: (f"peg_{color}", f"slot_{color}") in inserted for color in COLORS
    }


def peg_slot_geometry(snapshot: Mapping[str, Any]) -> Dict[str, Any]:
    objs = (snapshot or {}).get("objects") or {}
    out: Dict[str, Any] = {}
    for color in COLORS:
        peg = (objs.get(f"peg_{color}") or {}).get("position")
        slot = (objs.get(f"slot_{color}") or {}).get("position")
        row: Dict[str, Any] = {"peg": peg, "slot": slot}
        if peg and slot:
            row["dist_m"] = round(
                sum((float(peg[i]) - float(slot[i])) ** 2 for i in range(3)) ** 0.5,
                4,
            )
            row["co_located_lt_5cm"] = row["dist_m"] <= 0.05
        out[color] = row
    return out


def _fault2_spec():
    for spec in SCENARIOS:
        if spec.id == FAULT_ID:
            return spec
    raise RuntimeError(f"ScenarioSpec missing for {FAULT_ID}")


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
        "confirmed_hypothesis_type": getattr(
            pkg.confirmed_root_cause, "hypothesis_type", None
        ),
        "assisted_target_preview": assisted_target[:5000],
        "llm_repair_status": generation.status,
        "llm_repair_error": generation.error,
        "llm_repaired_tree_present": llm_tree is not None,
        "llm_repaired_tree": llm_tree,
        "llm_tree_diff_vs_faulty": tree_diff,
        "raw_repair_output": generation.raw_repair_output,
        "openai_key_present": bool(os.environ.get("OPENAI_API_KEY")),
    }


def main() -> None:
    import py_trees
    from btrace.integrations.kios.symbolic_runner import run_kios_skeleton
    from btrace.integrations.kios_repair.diagnosis_adapter import (
        build_causal_diagnosis_package,
        load_scenario_artifacts,
    )

    py_trees.logging.level = py_trees.logging.Level.ERROR

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M%SZ")
    out = CAPTURES / f"{CAPTURE_PREFIX}_{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    latest = CAPTURES / f"{CAPTURE_PREFIX}_latest"
    if latest.is_symlink() or latest.exists():
        if latest.is_symlink() or latest.is_file():
            latest.unlink()
        elif latest.is_dir():
            shutil.rmtree(latest)
    latest.symlink_to(out.name)

    report: Dict[str, Any] = {
        "fault": asdict(GT_FAULT2),
        "stamp": stamp,
        "out_dir": str(out),
        "capture_kind": "insert_behavior_live_kios_repair",
        "note": (
            "Executed path is live repair_kios_plan_from_btrace only — "
            "no surgical INSERT_BEHAVIOR / change_tool restore."
        ),
        "deviations": [],
    }

    # --- 0. Faulty run ---
    faulty_tree = build_fault2_tree()
    clean_tree = build_clean_tree()
    world = make_clean_world()
    run = run_fault2()
    _write_json(out / "00_faulty_tree.json", faulty_tree)
    _write_json(out / "00_initial_world.json", world)
    _write_json(out / "00_clean_tree_reference.json", clean_tree)
    _write_json(
        out / "00_clean_change_tool_subtree_reference.json", equip_peggripper_selector()
    )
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
    report["faulty_run"] = {
        "result": run.result,
        "final_node": (run.final_node or {}).get("name")
        if isinstance(run.final_node, dict)
        else run.final_node,
        "ticks": run.tick_count,
        "change_tool_selector_present": CHANGE_TOOL_SELECTOR
        in _collect_names(faulty_tree),
        "is_inserted_to": inserted_relations(run.world_state or {}),
        "all_three_inserted": all_three_inserted(run.world_state or {}),
    }

    # --- 1. Fresh diagnosis ---
    diag_summary = diagnose_scenario(_fault2_spec(), out_root=CAPTURES)
    src_diag = CAPTURES / FAULT_ID
    if src_diag.is_dir():
        shutil.copytree(src_diag, out / "02_diagnosis", dirs_exist_ok=True)
    _write_json(out / "02b_fresh_diagnosis_summary.json", diag_summary)

    arts = load_scenario_artifacts(FAULT_ID, root=CAPTURES)
    pkg = build_causal_diagnosis_package(arts)
    confirmed = pkg.confirmed_root_cause
    step16 = arts.get("step16_final_causal_diagnosis") or {}
    diag_confirm = {
        "final_status": pkg.final_status,
        "confirmed_display": getattr(confirmed, "display", None) if confirmed else None,
        "confirmed_hypothesis_type": (
            getattr(confirmed, "hypothesis_type", None) if confirmed else None
        ),
        "confirmed_intervention": (
            getattr(confirmed, "validated_intervention_kind", None)
            if confirmed
            else None
        ),
        "confirmed_repairability": (
            getattr(confirmed, "repairability", None) if confirmed else None
        ),
        "step16_primary_root_cause_v2": step16.get("primary_root_cause_v2"),
        "step16_primary_display": step16.get("primary_root_cause_v2_display"),
        "step16_validation_class": step16.get("validation_class"),
        "expects_insert_behavior": True,
    }
    _write_json(out / "02c_diagnosis_confirmation.json", diag_confirm)
    report["fresh_diagnosis"] = {
        "scenario_id": FAULT_ID,
        "diagnose_checks_passed": diag_summary.get("checks_passed"),
        "diagnose_primary_v2": diag_summary.get("primary_root_cause_v2"),
        "diagnose_primary_display": diag_summary.get("primary_root_cause_v2_display"),
        "diagnose_validation_class": diag_summary.get("validation_class"),
        **diag_confirm,
    }

    if diag_confirm.get("confirmed_hypothesis_type") != "MISSING_BEHAVIOR_CANDIDATE":
        report["deviations"].append(
            "Expected confirmed hypothesis MISSING_BEHAVIOR_CANDIDATE; got "
            f"{diag_confirm.get('confirmed_hypothesis_type')!r} "
            f"(display={diag_confirm.get('confirmed_display')!r})."
        )
    if diag_confirm.get("confirmed_intervention") != "INSERT_BEHAVIOR":
        report["deviations"].append(
            "Expected confirmed intervention INSERT_BEHAVIOR; got "
            f"{diag_confirm.get('confirmed_intervention')!r}."
        )
    if "change_tool" not in str(diag_confirm.get("confirmed_display") or ""):
        report["deviations"].append(
            "Confirmed display does not name change_tool: "
            f"{diag_confirm.get('confirmed_display')!r}."
        )
    else:
        report["deviations"].append(
            "Fresh diagnosis confirms INSERT_BEHAVIOR for "
            f"{diag_confirm.get('confirmed_display')!r} "
            f"(validation={diag_confirm.get('step16_validation_class')})."
        )

    # --- 2. Live KIOS repair only ---
    llm_info = attempt_kios_llm_repair(pkg, faulty_tree, world, run)
    llm_tree = llm_info.pop("llm_repaired_tree", None)
    raw_out = llm_info.pop("raw_repair_output", None)
    _write_json(out / "03_kios_repair_guidance.json", llm_info)
    if llm_tree is not None:
        _write_json(out / "03b_llm_repaired_tree.json", llm_tree)
    if raw_out is not None:
        _write_json(out / "03c_raw_repair_output.json", raw_out)

    report["kios_guidance"] = {
        "eligible": llm_info["eligible"],
        "confirmed_display": llm_info["confirmed_display"],
        "confirmed_intervention": llm_info["confirmed_intervention"],
        "confirmed_repairability": llm_info["confirmed_repairability"],
        "confirmed_hypothesis_type": llm_info.get("confirmed_hypothesis_type"),
        "llm_repair_status": llm_info["llm_repair_status"],
        "llm_repair_error": llm_info["llm_repair_error"],
        "openai_key_present": llm_info["openai_key_present"],
        "llm_tree_diff_vs_faulty": llm_info.get("llm_tree_diff_vs_faulty"),
    }

    repaired_tree: Optional[Dict[str, Any]] = None
    repair_source = None
    vs_clean_ct: Optional[Dict[str, Any]] = None

    if llm_tree is not None:
        repaired_tree = copy.deepcopy(dict(llm_tree))
        repair_source = "kios_llm_repair_kios_plan_from_btrace"
        diff = llm_info.get("llm_tree_diff_vs_faulty") or {}
        vs_clean_ct = compare_to_clean_change_tool(repaired_tree, clean_tree)
        report["deviations"].append(
            "Live KIOS LLM returned a repaired tree "
            f"(status={llm_info['llm_repair_status']}). Diff vs faulty: "
            f"removed={diff.get('removed_names')}, added={diff.get('added_names')}, "
            f"change_tool_names_added={diff.get('change_tool_names_added')}, "
            f"change_tool_action_present_after="
            f"{diff.get('change_tool_action_present_after')}."
        )
        if vs_clean_ct["subtree_json_equal_to_clean_package"]:
            report["deviations"].append(
                "Repaired tree restores the exact clean change_tool / "
                "equip_peggripper selector package (JSON-equal subtree)."
            )
        elif vs_clean_ct["subtree_name_multiset_matches_clean"]:
            report["deviations"].append(
                "Repaired tree restores clean change_tool name multiset but "
                "subtree JSON differs (ordering/metadata)."
            )
        elif vs_clean_ct["repaired_has_exact_selector_name"]:
            report["deviations"].append(
                "Repaired tree has selector name matching clean change_tool, "
                "but child structure differs from the original package: "
                f"repaired_names={vs_clean_ct['repaired_change_tool_subtree_names']}, "
                f"clean_names={vs_clean_ct['clean_change_tool_subtree_names']}."
            )
        elif diff.get("any_change_tool_mention_after"):
            report["deviations"].append(
                "Repaired tree mentions change_tool but NOT as the original "
                f"{CHANGE_TOOL_SELECTOR!r} package. Added change_tool names: "
                f"{diff.get('change_tool_names_added')}."
            )
        else:
            report["deviations"].append(
                "Repaired tree does NOT restore a change_tool step. "
                "Alternate equip/hold producers in tree: "
                f"{vs_clean_ct.get('alternate_hold_peggripper_producers')}, "
                f"load/other={vs_clean_ct.get('load_tool_or_other_equip_actions')}. "
                "INSERT_BEHAVIOR produced a structurally different fix than "
                "re-inserting the deleted change_tool producer."
            )
        if (
            vs_clean_ct.get("clean_root_child_index_of_change_tool")
            != vs_clean_ct.get("repaired_root_child_index_of_change_tool")
            and vs_clean_ct.get("repaired_has_exact_selector_name")
        ):
            report["deviations"].append(
                "change_tool selector position among root children differs from "
                f"clean (clean_idx={vs_clean_ct.get('clean_root_child_index_of_change_tool')}, "
                f"repaired_idx={vs_clean_ct.get('repaired_root_child_index_of_change_tool')})."
            )
    else:
        report["deviations"].append(
            f"Live KIOS LLM repair unavailable (status={llm_info['llm_repair_status']}, "
            f"error={llm_info['llm_repair_error']!r}). "
            "NOT applying surgical change_tool restore — automated path only."
        )
        repair_source = "none_automated_generation_failed"

    if repaired_tree is not None:
        tree_diff = diff_trees(faulty_tree, repaired_tree)
        _write_json(out / "04_repaired_tree.json", repaired_tree)
        _write_json(
            out / "04_repair_source.json",
            {
                "repair_source": repair_source,
                "diff_vs_faulty": tree_diff,
                "compare_to_clean_change_tool": vs_clean_ct,
            },
        )
        report["repair_source"] = repair_source
        report["repaired_tree_diff_vs_faulty"] = tree_diff
        report["compare_to_clean_change_tool"] = vs_clean_ct

        sym = run_kios_skeleton(
            repaired_tree,
            make_clean_world(),
            loop_max=100,
            exclude_node_types=["target"],
        )
        inserted_sym = inserted_relations(sym.world_state or {})
        three = all_three_inserted(sym.world_state or {})
        _write_json(
            out / "05_repaired_symbolic_run.json",
            {
                "result": sym.result,
                "ticks": sym.tick_count,
                "final_node": sym.final_node,
                "inserted": inserted_sym,
                "all_three_inserted": three,
                "final_hold_relations": [
                    r
                    for r in (sym.world_state or {}).get("relations", [])
                    if r.get("name") == "hold"
                ],
            },
        )
        report["repaired_symbolic"] = {
            "result": sym.result,
            "ticks": sym.tick_count,
            "success": sym.result == "success",
            "all_three_inserted": three,
            "all_three_ok": all(three.values()),
            "inserted": inserted_sym,
        }
        if sym.result != "success":
            report["deviations"].append(
                f"Repaired tree did not succeed symbolically: {sym.result}"
            )
        if not all(three.values()):
            report["deviations"].append(
                f"Symbolic repaired run missing some is_inserted_to goals: {three}"
            )

        # --- 3. PyBullet ---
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
            geom = peg_slot_geometry(pb.get("pybullet_snapshot") or {})
            pb["peg_slot_geometry"] = geom
            world_ins = pb.get("world_is_inserted_to") or []
            three_pb = {
                color: any(
                    r.get("source") == f"peg_{color}"
                    and r.get("target") == f"slot_{color}"
                    for r in world_ins
                )
                for color in COLORS
            }
            pb["all_three_inserted_world"] = three_pb
        else:
            geom = {}
            three_pb = {}

        _write_json(out / "07_pybullet_execution.json", pb)
        video = None
        if isinstance(pb, dict) and pb.get("frame_paths"):
            video = stitch_frames_to_mp4(
                pb["frame_paths"], out / "08_pybullet_run.mp4"
            )

        report["pybullet"] = {
            "error": pb.get("error") if isinstance(pb, dict) else None,
            "kios_result": (pb.get("kios_tree_result") or {}).get("result")
            if isinstance(pb, dict)
            else None,
            "last_status": pb.get("last_status") if isinstance(pb, dict) else None,
            "insert_events": pb.get("insert_events") if isinstance(pb, dict) else None,
            "goal_pairs_satisfied": pb.get("goal_pairs_satisfied")
            if isinstance(pb, dict)
            else None,
            "world_is_inserted_to": pb.get("world_is_inserted_to")
            if isinstance(pb, dict)
            else None,
            "all_three_inserted_world": three_pb,
            "peg_slot_geometry": geom,
            "bodies_in_scene": pb.get("bodies_in_scene")
            if isinstance(pb, dict)
            else None,
            "n_frames": len(pb.get("frame_paths") or [])
            if isinstance(pb, dict)
            else 0,
            "video": video,
            "success_symbolic_world": pb.get("success_symbolic_world")
            if isinstance(pb, dict)
            else None,
        }

        if isinstance(pb, dict) and not pb.get("error"):
            if not all(three_pb.values()):
                report["deviations"].append(
                    "PyBullet world missing some is_inserted_to(color, slot_color) "
                    f"relations: {three_pb}; got {pb.get('world_is_inserted_to')}."
                )
            for color, row in geom.items():
                dist = row.get("dist_m")
                if dist is None:
                    report["deviations"].append(
                        f"PyBullet geometry missing positions for peg_{color}/slot_{color}."
                    )
                elif dist > 0.05:
                    report["deviations"].append(
                        f"peg_{color} not co-located with slot_{color} after run "
                        f"(dist={dist}m)."
                    )
                else:
                    report["deviations"].append(
                        f"Geometry check: peg_{color}↔slot_{color}={dist}m (≤5cm)."
                    )
            kios_res = (pb.get("kios_tree_result") or {}).get("result")
            if kios_res != "success":
                report["deviations"].append(
                    f"PyBullet KIOS tree result was {kios_res!r}, not success."
                )
    else:
        report["repair_source"] = repair_source
        report["repaired_symbolic"] = {"success": False, "skipped": True}
        report["pybullet"] = {"skipped": True, "reason": "no_live_repaired_tree"}

    _write_json(out / "09_run_report.json", report)
    print(json.dumps(report, indent=2, default=str))
    if repaired_tree is None:
        raise SystemExit(2)
    if not report.get("repaired_symbolic", {}).get("success"):
        raise SystemExit(1)
    if not (report.get("pybullet") or {}).get("all_three_inserted_world") or not all(
        (report["pybullet"].get("all_three_inserted_world") or {}).values()
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
