#!/usr/bin/env python3
"""
Fault #1 — fully automated post-fix re-run.

Fresh diagnosis → confirmed REMOVE_NODE guidance → live
``repair_kios_plan_from_btrace`` → execute whatever tree the automated channel
returns on ConfigurablePyBullet (3 peg/slot pairs).

No surgical / hand-authored REMOVE_NODE for the executed path. A surgical
reference tree is exported only for comparison.

Capture dir: ``captures/fault1_repair_pybullet_automated_<stamp>/``
(kept separate from the earlier manual-fix ``fault1_repair_pybullet_*``).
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

from peg_slot_demo.base_tree import (  # noqa: E402
    SEATING_CHECK_NODE,
    SEATING_CONFIRMED,
    make_clean_world,
)
from peg_slot_demo.diagnose import SCENARIOS, diagnose_scenario  # noqa: E402
from peg_slot_demo.faults import (  # noqa: E402
    GT_FAULT1,
    build_fault1_tree,
    run_fault1,
)
from peg_slot_demo.stage_fault1_repair_pybullet import (  # noqa: E402
    CONFIG_PATH,
    apply_remove_node_repair,
    execute_repaired_on_pybullet,
    stitch_frames_to_mp4,
)

CAPTURES = _DEMO / "captures"
FAULT_ID = GT_FAULT1.fault_id
CAPTURE_PREFIX = "fault1_repair_pybullet_automated"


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
    b_names = _collect_names(before)
    a_names = _collect_names(after)
    b_count = Counter(b_names)
    a_count = Counter(a_names)
    removed = sorted((b_count - a_count).elements())
    added = sorted((a_count - b_count).elements())
    seating_before = SEATING_CHECK_NODE in b_names
    seating_after = SEATING_CHECK_NODE in a_names
    seating_confirmed_mentions_after = sum(
        1 for n in a_names if SEATING_CONFIRMED in n
    )
    return {
        "node_count_before": len(b_names),
        "node_count_after": len(a_names),
        "removed_names": removed,
        "added_names": added,
        "identical_name_multiset": b_count == a_count,
        "seating_precondition_present_before": seating_before,
        "seating_precondition_present_after": seating_after,
        "seating_precondition_removed": seating_before and not seating_after,
        "seating_confirmed_mentions_after": seating_confirmed_mentions_after,
        "only_removed_seating_check": (
            seating_before
            and not seating_after
            and removed == [SEATING_CHECK_NODE]
            and added == []
            and len(b_names) - 1 == len(a_names)
        ),
        "structure_matches_surgical_remove_node_shape": None,  # filled later
    }


def compare_to_surgical(
    automated: Mapping[str, Any], surgical: Mapping[str, Any]
) -> Dict[str, Any]:
    a_names = _collect_names(automated)
    s_names = _collect_names(surgical)
    return {
        "identical_name_multiset": Counter(a_names) == Counter(s_names),
        "node_count_automated": len(a_names),
        "node_count_surgical": len(s_names),
        "names_only_in_automated": sorted(
            (Counter(a_names) - Counter(s_names)).elements()
        ),
        "names_only_in_surgical": sorted(
            (Counter(s_names) - Counter(a_names)).elements()
        ),
        "seating_in_automated": SEATING_CHECK_NODE in a_names,
        "seating_in_surgical": SEATING_CHECK_NODE in s_names,
        "json_equal": json.dumps(automated, sort_keys=True)
        == json.dumps(surgical, sort_keys=True),
    }


def _fault1_spec():
    for spec in SCENARIOS:
        if spec.id == FAULT_ID:
            return spec
    raise RuntimeError(f"ScenarioSpec missing for {FAULT_ID}")


def extract_diagnosis_confirmation(pkg: Any, arts: Mapping[str, Any]) -> Dict[str, Any]:
    """Confirm STATE_REQUIREMENT_FAILURE + zero producers + REMOVE_NODE live."""
    from btrace.integrations.kios_repair.repairability import (
        gap_predicate_producer_counts,
        orphan_state_predicates,
        summarize_gap_predicates,
    )

    confirmed = pkg.confirmed_root_cause
    step9 = arts.get("step9_causal_gaps") or {}
    gaps = list(step9.get("gaps") or []) if isinstance(step9, Mapping) else []
    seating_gaps = [
        g
        for g in gaps
        if isinstance(g, Mapping)
        and SEATING_CONFIRMED
        in str((g.get("state_predicate") or {}).get("key") or g.get("key") or "")
    ]
    producer_counts = gap_predicate_producer_counts(gaps)
    seating_producer_count = int(producer_counts.get(SEATING_CONFIRMED, 0))
    seating_summary = summarize_gap_predicates(gaps).get(SEATING_CONFIRMED) or {}
    orphan_preds = sorted(orphan_state_predicates(gaps))

    payload = (
        dict(getattr(confirmed, "validated_intervention_payload", None) or {})
        if confirmed
        else {}
    )
    payload_producers = list(payload.get("producer_candidates") or [])

    return {
        "final_status": pkg.final_status,
        "confirmed_display": getattr(confirmed, "display", None) if confirmed else None,
        "confirmed_hypothesis_type": (
            getattr(confirmed, "hypothesis_type", None) if confirmed else None
        ),
        "confirmed_subject": (
            getattr(confirmed, "subject", None)
            or getattr(confirmed, "implicated_state", None)
            if confirmed
            else None
        ),
        "confirmed_intervention": getattr(
            confirmed, "validated_intervention_kind", None
        )
        if confirmed
        else None,
        "confirmed_repairability": getattr(confirmed, "repairability", None)
        if confirmed
        else None,
        "confirmed_payload": payload,
        "seating_gap_count": len(seating_gaps),
        "seating_gap_producer_count": seating_producer_count,
        "seating_gap_summary": {
            "producers": seating_summary.get("producers"),
            "structural_unknown": seating_summary.get("structural_unknown"),
            "roles": sorted(seating_summary.get("roles") or []),
        },
        "payload_producer_candidates": payload_producers,
        "aggregated_producer_count": seating_producer_count,
        "orphan_state_predicates": orphan_preds,
        "gap_predicate_producer_counts": producer_counts,
        "seating_is_orphan_predicate": SEATING_CONFIRMED in orphan_preds,
        "expects_remove_node": True,
        "intervention_is_remove_node": (
            getattr(confirmed, "validated_intervention_kind", None) == "REMOVE_NODE"
            if confirmed
            else False
        ),
    }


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
        "fault": asdict(GT_FAULT1),
        "stamp": stamp,
        "out_dir": str(out),
        "capture_kind": "post_fix_fully_automated_rerun",
        "note": (
            "Executed path is live repair_kios_plan_from_btrace only — "
            "no surgical REMOVE_NODE substitution."
        ),
        "deviations": [],
    }

    # --- 0. Faulty run ---
    faulty_tree = build_fault1_tree()
    world = make_clean_world()
    run = run_fault1()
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
    report["faulty_run"] = {
        "result": run.result,
        "final_node": (run.final_node or {}).get("name")
        if isinstance(run.final_node, dict)
        else run.final_node,
        "ticks": run.tick_count,
        "seating_precondition_present": SEATING_CHECK_NODE
        in _collect_names(faulty_tree),
    }

    # --- 1. Fresh diagnosis (canonical scenario dir + copy into capture) ---
    diag_summary = diagnose_scenario(_fault1_spec(), out_root=CAPTURES)
    src_diag = CAPTURES / FAULT_ID
    if src_diag.is_dir():
        shutil.copytree(src_diag, out / "02_diagnosis", dirs_exist_ok=True)
    _write_json(out / "02b_fresh_diagnosis_summary.json", diag_summary)

    arts = load_scenario_artifacts(FAULT_ID, root=CAPTURES)
    pkg = build_causal_diagnosis_package(arts)
    diag_confirm = extract_diagnosis_confirmation(pkg, arts)
    # Enrich hypothesis type from step11 if DTO field differs.
    if not diag_confirm.get("confirmed_hypothesis_type"):
        hyps = (arts.get("step11_semantic_hypotheses") or {}).get("hypotheses") or []
        for h in hyps:
            if isinstance(h, Mapping) and SEATING_CONFIRMED in str(
                h.get("subject") or h.get("target") or ""
            ):
                diag_confirm["confirmed_hypothesis_type"] = h.get(
                    "hypothesis_type"
                ) or h.get("type")
                break
    # Also pull primary_root_cause_v2 type from step16.
    step16 = arts.get("step16_final_causal_diagnosis") or {}
    diag_confirm["step16_primary_root_cause_v2"] = step16.get("primary_root_cause_v2")
    diag_confirm["step16_primary_display"] = step16.get("primary_root_cause_v2_display")
    primary_obj = step16.get("primary_root_cause") or {}
    if isinstance(primary_obj, Mapping):
        diag_confirm["step16_primary_hypothesis_type"] = primary_obj.get(
            "hypothesis_type"
        ) or primary_obj.get("type")
        if not diag_confirm.get("confirmed_hypothesis_type"):
            diag_confirm["confirmed_hypothesis_type"] = diag_confirm[
                "step16_primary_hypothesis_type"
            ]

    _write_json(out / "02c_diagnosis_confirmation.json", diag_confirm)
    report["fresh_diagnosis"] = {
        "scenario_id": FAULT_ID,
        "diagnose_checks": diag_summary.get("checks"),
        "diagnose_checks_passed": diag_summary.get("checks_passed"),
        "diagnose_primary_display": diag_summary.get("primary_root_cause_v2_display"),
        "diagnose_primary_v2": diag_summary.get("primary_root_cause_v2"),
        "diagnose_hyp_types": [
            h.get("type") for h in (diag_summary.get("hypotheses") or [])
        ],
        **{
            k: diag_confirm[k]
            for k in (
                "confirmed_hypothesis_type",
                "confirmed_intervention",
                "confirmed_repairability",
                "seating_gap_producer_count",
                "aggregated_producer_count",
                "intervention_is_remove_node",
                "seating_is_orphan_predicate",
                "step16_primary_root_cause_v2",
            )
            if k in diag_confirm
        },
    }

    if diag_confirm.get("confirmed_hypothesis_type") != "STATE_REQUIREMENT_FAILURE":
        # Accept if step16 says it even if DTO field naming differs.
        alt = diag_confirm.get("step16_primary_hypothesis_type")
        if alt != "STATE_REQUIREMENT_FAILURE" and "STATE_REQUIREMENT" not in str(
            diag_confirm.get("confirmed_display") or ""
        ):
            report["deviations"].append(
                "Fresh diagnosis did not clearly report STATE_REQUIREMENT_FAILURE; "
                f"got hypothesis_type={diag_confirm.get('confirmed_hypothesis_type')!r}, "
                f"step16={alt!r}, display={diag_confirm.get('confirmed_display')!r}."
            )
    if (diag_confirm.get("seating_gap_producer_count") or 0) != 0 or (
        diag_confirm.get("aggregated_producer_count") or 0
    ) != 0:
        report["deviations"].append(
            "Expected zero producers for orphan seating_confirmed; got "
            f"seating_gap_producer_count={diag_confirm.get('seating_gap_producer_count')}, "
            f"seating_gap_summary={diag_confirm.get('seating_gap_summary')}, "
            f"payload_producers={diag_confirm.get('payload_producer_candidates')}."
        )
    if not diag_confirm.get("intervention_is_remove_node"):
        report["deviations"].append(
            "Expected confirmed intervention REMOVE_NODE after repairability fix; "
            f"got {diag_confirm.get('confirmed_intervention')!r}."
        )
    else:
        report["deviations"].append(
            "Fresh diagnosis confirms REMOVE_NODE for orphan "
            f"{SEATING_CONFIRMED} (producer_count="
            f"{diag_confirm.get('seating_gap_producer_count')})."
        )

    # --- 2. Live automated repair only ---
    llm_info = attempt_kios_llm_repair(pkg, faulty_tree, world, run)
    llm_tree = llm_info.pop("llm_repaired_tree", None)
    raw_out = llm_info.pop("raw_repair_output", None)
    _write_json(out / "03_kios_repair_guidance.json", llm_info)
    if llm_tree is not None:
        _write_json(out / "03b_llm_repaired_tree.json", llm_tree)
    if raw_out is not None:
        _write_json(out / "03c_raw_repair_output.json", raw_out)

    # Surgical reference (NOT executed) — prior manual fix shape.
    surgical_tree, surgical_meta = apply_remove_node_repair(
        faulty_tree, SEATING_CHECK_NODE
    )
    _write_json(out / "03d_surgical_remove_node_reference_tree.json", surgical_tree)
    _write_json(out / "03d_surgical_remove_node_reference_meta.json", surgical_meta)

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

    repaired_tree: Optional[Dict[str, Any]] = None
    repair_source = None
    vs_surgical: Optional[Dict[str, Any]] = None

    if llm_tree is not None:
        repaired_tree = copy.deepcopy(dict(llm_tree))
        repair_source = "kios_llm_repair_kios_plan_from_btrace"
        diff = llm_info.get("llm_tree_diff_vs_faulty") or {}
        vs_surgical = compare_to_surgical(repaired_tree, surgical_tree)
        diff["structure_matches_surgical_remove_node_shape"] = vs_surgical[
            "identical_name_multiset"
        ]
        report["deviations"].append(
            "Live KIOS LLM returned a repaired tree "
            f"(status={llm_info['llm_repair_status']}). Diff vs faulty: "
            f"removed={diff.get('removed_names')}, added={diff.get('added_names')}, "
            f"seating_removed={diff.get('seating_precondition_removed')}, "
            f"only_removed_seating_check={diff.get('only_removed_seating_check')}."
        )
        if vs_surgical["identical_name_multiset"]:
            report["deviations"].append(
                "Automated tree name-multiset matches surgical REMOVE_NODE reference "
                "(orphan seating precondition removed; otherwise intact)."
            )
        else:
            report["deviations"].append(
                "Automated tree DIFFERS from surgical REMOVE_NODE reference: "
                f"only_in_automated={vs_surgical['names_only_in_automated']}, "
                f"only_in_surgical={vs_surgical['names_only_in_surgical']}, "
                f"json_equal={vs_surgical['json_equal']}, "
                f"seating_still_in_automated={vs_surgical['seating_in_automated']}."
            )
        if not diff.get("seating_precondition_removed"):
            report["deviations"].append(
                "Automated repair did NOT remove "
                f"{SEATING_CHECK_NODE!r} — mismatch vs expected REMOVE_NODE."
            )
    else:
        report["deviations"].append(
            f"Live KIOS LLM repair unavailable (status={llm_info['llm_repair_status']}, "
            f"error={llm_info['llm_repair_error']!r}). "
            "NOT applying surgical REMOVE_NODE — automated path only, as requested."
        )
        repair_source = "none_automated_generation_failed"

    if repaired_tree is not None:
        _write_json(out / "04_repaired_tree.json", repaired_tree)
        tree_diff = diff_trees(faulty_tree, repaired_tree)
        if vs_surgical is not None:
            tree_diff["structure_matches_surgical_remove_node_shape"] = vs_surgical[
                "identical_name_multiset"
            ]
        _write_json(
            out / "04_repair_source.json",
            {
                "repair_source": repair_source,
                "diff_vs_faulty": tree_diff,
                "diff_vs_surgical_reference": vs_surgical,
            },
        )
        report["repair_source"] = repair_source
        report["repaired_tree_diff_vs_faulty"] = tree_diff
        report["diff_vs_surgical_reference"] = vs_surgical

        sym = run_kios_skeleton(
            repaired_tree,
            make_clean_world(),
            loop_max=100,
            exclude_node_types=["target"],
        )
        inserted_sym = [
            r
            for r in sym.world_state.get("relations", [])
            if r.get("name") == "is_inserted_to"
        ]
        all_three = {
            "peg_red->slot_red": any(
                r.get("source") == "peg_red" and r.get("target") == "slot_red"
                for r in inserted_sym
            ),
            "peg_blue->slot_blue": any(
                r.get("source") == "peg_blue" and r.get("target") == "slot_blue"
                for r in inserted_sym
            ),
            "peg_green->slot_green": any(
                r.get("source") == "peg_green" and r.get("target") == "slot_green"
                for r in inserted_sym
            ),
        }
        _write_json(
            out / "05_repaired_symbolic_run.json",
            {
                "result": sym.result,
                "ticks": sym.tick_count,
                "final_node": sym.final_node,
                "inserted": inserted_sym,
                "all_three_pairs": all_three,
            },
        )
        report["repaired_symbolic"] = {
            "result": sym.result,
            "ticks": sym.tick_count,
            "success": sym.result == "success",
            "all_three_pairs": all_three,
            "inserted": inserted_sym,
        }
        if sym.result != "success":
            report["deviations"].append(
                f"Automated repaired tree did not succeed symbolically: {sym.result}"
            )

        # --- 3. PyBullet on automated tree only ---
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
        _write_json(out / "07_pybullet_execution.json", pb)

        video = None
        if isinstance(pb, dict) and pb.get("frame_paths"):
            video = stitch_frames_to_mp4(pb["frame_paths"], out / "08_pybullet_run.mp4")
        report["pybullet"] = {
            "executed_path": "automated_llm_tree_only",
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
            "n_frames": len(pb.get("frame_paths") or []) if isinstance(pb, dict) else 0,
            "video": video,
            "success_symbolic_world": pb.get("success_symbolic_world")
            if isinstance(pb, dict)
            else None,
        }
        if isinstance(pb, dict) and not pb.get("error"):
            goals = pb.get("goal_pairs_satisfied") or {}
            if not all(goals.values()):
                report["deviations"].append(
                    f"PyBullet did not satisfy all three is_inserted_to goals: {goals}"
                )
            else:
                report["deviations"].append(
                    "PyBullet SUCCESS: all three is_inserted_to goals met on the "
                    "automated LLM tree (no surgical substitution)."
                )
    else:
        report["repair_source"] = repair_source
        report["repaired_symbolic"] = {
            "result": None,
            "success": False,
            "skipped": True,
            "reason": "no automated repaired tree",
        }
        # Still capture PyBullet video of the unrepaired faulty tree so the
        # harness exports 08_pybullet_run.mp4 even when LLM repair fails.
        config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        shutil.copy(CONFIG_PATH, out / "06_pybullet_config.json")
        frames_dir = out / "07_frames"
        try:
            pb = execute_repaired_on_pybullet(
                faulty_tree,
                world,
                config,
                frames_dir=frames_dir,
                timeout_sec=120.0,
            )
        except Exception as exc:  # noqa: BLE001
            pb = {"error": f"{type(exc).__name__}: {exc}"}
            report["deviations"].append(
                f"Faulty-tree PyBullet video capture failed: {exc}"
            )
        if isinstance(pb, dict):
            pb["executed_path"] = "faulty_tree_no_automated_repair"
        _write_json(out / "07_pybullet_execution.json", pb)
        video = None
        if isinstance(pb, dict) and pb.get("frame_paths"):
            video = stitch_frames_to_mp4(pb["frame_paths"], out / "08_pybullet_run.mp4")
        report["pybullet"] = {
            "executed_path": "faulty_tree_no_automated_repair",
            "skipped": False,
            "reason": (
                "no automated repaired tree — refused surgical fallback; "
                "video is unrepaired faulty run"
            ),
            "error": pb.get("error") if isinstance(pb, dict) else None,
            "kios_result": (pb.get("kios_tree_result") or {}).get("result")
            if isinstance(pb, dict)
            else None,
            "goal_pairs_satisfied": pb.get("goal_pairs_satisfied")
            if isinstance(pb, dict)
            else None,
            "n_frames": len(pb.get("frame_paths") or []) if isinstance(pb, dict) else 0,
            "video": video,
        }
        _write_json(
            out / "04_repair_source.json",
            {
                "repair_source": repair_source,
                "diff_vs_faulty": None,
                "diff_vs_surgical_reference": None,
                "note": (
                    "Automated generation failed; surgical reference not executed. "
                    "PyBullet video is the unrepaired faulty tree."
                ),
                "video": video,
            },
        )
        if video:
            report["deviations"].append(
                f"Captured unrepaired faulty-tree video at {out / '08_pybullet_run.mp4'}."
            )
        else:
            report["deviations"].append(
                "WARNING: 08_pybullet_run.mp4 was not produced after repair failure."
            )

    _write_json(out / "09_run_report.json", report)
    print(json.dumps(report, indent=2, default=str))
    if not report.get("repaired_symbolic", {}).get("success"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
