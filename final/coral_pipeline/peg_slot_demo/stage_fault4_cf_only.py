#!/usr/bin/env python3
"""
Fault #4 — COUNTERFACTUAL_ONLY regression capture (no deployable repair).

Diagnose BlockActionFault on insert_peg_blue → confirmed
BEHAVIOR_EXECUTION_FAILURE / REMOVE_EXECUTION_FAULT / COUNTERFACTUAL_ONLY.
Does **not** call ``repair_kios_plan_from_btrace``.

PyBullet still runs the **faulty** tree with a BlockActionFault analogue so
the harness exports ``08_pybullet_run.mp4`` of the failing mission (same
artifact slot as other faults). That is documentation of the unrepaired
failure — not a repaired-tree execution.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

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
    INSERT_ACTION,
    build_clean_tree,
    make_clean_world,
)
from peg_slot_demo.diagnose import SCENARIOS, diagnose_scenario  # noqa: E402
from peg_slot_demo.faults import GT_FAULT4, run_fault4  # noqa: E402
from peg_slot_demo.stage_fault1_repair_pybullet import (  # noqa: E402
    CONFIG_PATH,
    execute_repaired_on_pybullet,
    stitch_frames_to_mp4,
)

CAPTURES = _DEMO / "captures"
FAULT_ID = GT_FAULT4.fault_id
CAPTURE_PREFIX = "fault4_cf_only"


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, default=str) + "\n", encoding="utf-8")


def _fault4_spec():
    for spec in SCENARIOS:
        if spec.id == FAULT_ID:
            return spec
    raise RuntimeError(f"ScenarioSpec missing for {FAULT_ID}")


def main() -> None:
    import py_trees
    from btrace.integrations.kios_repair.diagnosis_adapter import (
        build_causal_diagnosis_package,
        load_scenario_artifacts,
    )
    from btrace.integrations.kios_repair.guidance import resolve_assisted_authority
    from integration.kios_registry_loop.repair_adapter import is_repair_eligible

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
        "fault": asdict(GT_FAULT4),
        "stamp": stamp,
        "out_dir": str(out),
        "capture_kind": "counterfactual_only_no_deployable_repair",
        "note": (
            "REMOVE_EXECUTION_FAULT is COUNTERFACTUAL_ONLY (strip BlockActionFault "
            "in replay). Live KIOS tree repair is not attempted. PyBullet records "
            "the unrepaired failing mission (block on blue insert) for video."
        ),
        "deviations": [],
        "repair_attempted": False,
        "pybullet_repaired_attempted": False,
    }

    faulty_tree = build_clean_tree()  # Fault #4 does not mutate the tree JSON
    world = make_clean_world()
    run = run_fault4()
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
            "fault_kwargs_note": "BlockActionFault applied at runtime, not in tree JSON",
        },
    )
    report["faulty_run"] = {
        "result": run.result,
        "final_node": (run.final_node or {}).get("name")
        if isinstance(run.final_node, dict)
        else run.final_node,
        "ticks": run.tick_count,
    }

    diag_summary = diagnose_scenario(_fault4_spec(), out_root=CAPTURES)
    src_diag = CAPTURES / FAULT_ID
    if src_diag.is_dir():
        shutil.copytree(src_diag, out / "02_diagnosis", dirs_exist_ok=True)
    _write_json(out / "02b_fresh_diagnosis_summary.json", diag_summary)

    arts = load_scenario_artifacts(FAULT_ID, root=CAPTURES)
    pkg = build_causal_diagnosis_package(arts)
    confirmed = pkg.confirmed_root_cause
    auth = resolve_assisted_authority(pkg)
    eligible = is_repair_eligible(pkg)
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
        "guidance_status": auth.guidance_status,
        "is_repair_eligible_channel": eligible,
        "expects_counterfactual_only": True,
        "repair_attempted_by_this_stage": False,
    }
    _write_json(out / "02c_diagnosis_confirmation.json", diag_confirm)
    report["fresh_diagnosis"] = {
        "diagnose_checks_passed": diag_summary.get("checks_passed"),
        "diagnose_primary_v2": diag_summary.get("primary_root_cause_v2"),
        "diagnose_primary_display": diag_summary.get("primary_root_cause_v2_display"),
        **diag_confirm,
    }

    guidance = {
        "eligible_channel_would_allow_prompt": eligible,
        "confirmed_display": diag_confirm["confirmed_display"],
        "confirmed_intervention": diag_confirm["confirmed_intervention"],
        "confirmed_repairability": diag_confirm["confirmed_repairability"],
        "confirmed_hypothesis_type": diag_confirm["confirmed_hypothesis_type"],
        "repair_attempted": False,
        "reason_repair_skipped": (
            "Intervention is COUNTERFACTUAL_ONLY (REMOVE_EXECUTION_FAULT). "
            "Not a deployable KIOS tree edit; regression harness refuses live repair."
        ),
        "llm_repair_status": "NOT_ATTEMPTED_CF_ONLY",
        "llm_repair_error": None,
        "openai_key_present": bool(os.environ.get("OPENAI_API_KEY")),
    }
    _write_json(out / "03_kios_repair_guidance.json", guidance)
    _write_json(
        out / "04_repair_source.json",
        {
            "repair_source": "none_counterfactual_only",
            "repair_attempted": False,
            "pybullet_repaired_attempted": False,
            "pybullet_faulty_run_video": True,
            "note": (
                "No repaired tree. PyBullet executes the clean tree with "
                f"BlockActionFault analogue on {INSERT_ACTION['blue']!r} for video."
            ),
        },
    )
    report["kios_guidance"] = guidance
    report["repair_source"] = "none_counterfactual_only"
    report["repaired_symbolic"] = {
        "skipped": True,
        "reason": "counterfactual_only_no_deployable_tree_edit",
    }

    if diag_confirm.get("confirmed_hypothesis_type") != "BEHAVIOR_EXECUTION_FAILURE":
        report["deviations"].append(
            "Expected BEHAVIOR_EXECUTION_FAILURE; got "
            f"{diag_confirm.get('confirmed_hypothesis_type')!r}."
        )
    if diag_confirm.get("confirmed_intervention") != "REMOVE_EXECUTION_FAULT":
        report["deviations"].append(
            "Expected REMOVE_EXECUTION_FAULT; got "
            f"{diag_confirm.get('confirmed_intervention')!r}."
        )
    if diag_confirm.get("confirmed_repairability") != "COUNTERFACTUAL_ONLY":
        report["deviations"].append(
            "EXPECTED DRIFT FLAG: repairability is no longer COUNTERFACTUAL_ONLY; "
            f"got {diag_confirm.get('confirmed_repairability')!r}."
        )
    else:
        report["deviations"].append(
            "Confirmed COUNTERFACTUAL_ONLY / REMOVE_EXECUTION_FAULT; "
            "live repair intentionally not attempted. PyBullet records faulty run."
        )

    # PyBullet of unrepaired failing mission (video artifact parity with #1–#5).
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    shutil.copy(CONFIG_PATH, out / "06_pybullet_config.json")
    frames_dir = out / "07_frames"
    block_sig = INSERT_ACTION["blue"]
    try:
        pb = execute_repaired_on_pybullet(
            faulty_tree,
            world,
            config,
            frames_dir=frames_dir,
            timeout_sec=120.0,
            block_actions=[block_sig],
        )
    except Exception as exc:  # noqa: BLE001
        pb = {"error": f"{type(exc).__name__}: {exc}"}
        report["deviations"].append(f"PyBullet faulty-run capture failed: {exc}")

    if isinstance(pb, dict):
        pb["executed_path"] = "faulty_tree_with_block_action_fault"
        pb["pybullet_repaired_attempted"] = False
    _write_json(out / "07_pybullet_execution.json", pb)

    video = None
    if isinstance(pb, dict) and pb.get("frame_paths"):
        video = stitch_frames_to_mp4(pb["frame_paths"], out / "08_pybullet_run.mp4")

    report["pybullet"] = {
        "skipped": False,
        "executed_path": "faulty_tree_with_block_action_fault",
        "pybullet_repaired_attempted": False,
        "faulty_run_video_only": True,
        "block_actions": [block_sig],
        "error": pb.get("error") if isinstance(pb, dict) else None,
        "kios_result": (pb.get("kios_tree_result") or {}).get("result")
        if isinstance(pb, dict)
        else None,
        "last_status": pb.get("last_status") if isinstance(pb, dict) else None,
        "goal_pairs_satisfied": pb.get("goal_pairs_satisfied")
        if isinstance(pb, dict)
        else None,
        "world_is_inserted_to": pb.get("world_is_inserted_to")
        if isinstance(pb, dict)
        else None,
        "bodies_in_scene": pb.get("bodies_in_scene") if isinstance(pb, dict) else None,
        "success_symbolic_world": pb.get("success_symbolic_world")
        if isinstance(pb, dict)
        else None,
        "n_frames": len(pb.get("frame_paths") or []) if isinstance(pb, dict) else 0,
        "video": video,
        "block_actions_installed": pb.get("block_actions_installed")
        if isinstance(pb, dict)
        else None,
    }
    if video:
        report["deviations"].append(
            "PyBullet video captured for unrepaired BlockActionFault failure "
            f"({out / '08_pybullet_run.mp4'})."
        )
    else:
        report["deviations"].append(
            "WARNING: PyBullet ran but 08_pybullet_run.mp4 was not produced."
        )

    _write_json(out / "09_run_report.json", report)
    print(json.dumps(report, indent=2, default=str))
    if diag_confirm.get("confirmed_repairability") != "COUNTERFACTUAL_ONLY":
        raise SystemExit(1)
    if not video:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
