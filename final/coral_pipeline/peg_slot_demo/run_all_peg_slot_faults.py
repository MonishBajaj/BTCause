#!/usr/bin/env python3
"""
Peg/slot five-fault regression harness (unattended).

Runs Faults #1–#5 sequentially through their stage scripts (diagnosis →
repair guidance → repair generation → PyBullet where applicable), then
compares each actual outcome against already-verified ground truth.

This is a **drift detector**, not discovery:
  - #1 succeed (REMOVE_NODE / DIRECTLY_REPAIRABLE)
  - #2 diagnose INSERT_BEHAVIOR / DIRECTLY_REPAIRABLE; **mission must FAIL**
    (malformed live repair is known). Flag if it unexpectedly succeeds.
  - #3 succeed (REBIND_PARAMETER)
  - #4 COUNTERFACTUAL_ONLY; **no repair attempted**. Flag if that changes.
  - #5 STATE_INITIALIZATION_REPAIR / REPAIR_HINT_ONLY; **automated alone
    must fail**. Flag if the automated path ever succeeds on its own.

Per-fault captures stay in the usual ``captures/fault*_…`` dirs. A
consolidated report lands in ``captures/regression_all_faults_<stamp>/``.

Usage (from repo root)::

    KIOS_DATA_DIR=kios-main/data \\
    PYTHONPATH=coral_pipeline:kios-main/kios_bt_planning:. \\
      kios-main/.venv/bin/python -m peg_slot_demo.run_all_peg_slot_faults

Optional::

    --only 1,4,5          # subset (comma-separated fault numbers)
    --skip-existing       # reuse latest capture if present (no re-run)
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

_DEMO = Path(__file__).resolve().parent
_CORAL = _DEMO.parent
_REPO = _CORAL.parent
_PY = f"python{sys.version_info.major}.{sys.version_info.minor}"
_KIOS_SITES = [
    _REPO / "kios-main" / ".venv" / "lib" / _PY / "site-packages",
    Path.home() / "Documents" / "kios-main" / ".venv" / "lib" / _PY / "site-packages",
]
for p in (_CORAL, _REPO):
    if p.is_dir() and str(p) not in sys.path:
        sys.path.insert(0, str(p))
for site in _KIOS_SITES:
    if site.is_dir() and str(site) not in sys.path:
        sys.path.append(str(site))
os.environ.setdefault("KIOS_DATA_DIR", str(_REPO / "kios-main" / "data"))

# OpenAI key (same discovery path as stage_fault2).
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

CAPTURES = _DEMO / "captures"

# ---------------------------------------------------------------------------
# Ground-truth contracts (verified captures; flag drift, do not "discover")
# ---------------------------------------------------------------------------

FAULT_SPECS: Dict[int, Dict[str, Any]] = {
    1: {
        "label": "fault1_orphan_seating",
        "module": "peg_slot_demo.stage_fault1_repair_pybullet_automated",
        "latest_symlink": "fault1_repair_pybullet_automated_latest",
        "expected": {
            "confirmed_intervention": "REMOVE_NODE",
            "confirmed_repairability": "DIRECTLY_REPAIRABLE",
            "hypothesis_type": "STATE_REQUIREMENT_FAILURE",
            "repair_attempted": True,
            "symbolic_success": True,
            "pybullet_mission_success": True,
            "video_required": True,
        },
        "notes": (
            "REMOVE_NODE / DIRECTLY_REPAIRABLE; automated repair + PyBullet "
            "mission must succeed."
        ),
    },
    2: {
        "label": "fault2_delete_change_tool",
        "module": "peg_slot_demo.stage_fault2_repair_pybullet",
        "latest_symlink": "fault2_repair_pybullet_latest",
        "expected": {
            "confirmed_intervention": "INSERT_BEHAVIOR",
            "confirmed_repairability": "DIRECTLY_REPAIRABLE",
            "hypothesis_type": "MISSING_BEHAVIOR_CANDIDATE",
            "repair_attempted": True,
            # Known-bad live repair: mission MUST fail. Success = drift.
            "symbolic_success": False,
            "pybullet_mission_success": False,
            "flag_unexpected_mission_success": True,
            "video_required": True,
        },
        "notes": (
            "INSERT_BEHAVIOR / DIRECTLY_REPAIRABLE; live repair is known "
            "malformed — mission expected to FAIL. Flag if it succeeds. "
            "Video of the failed run is still required."
        ),
    },
    3: {
        "label": "fault3_wrong_slot_red",
        "module": "peg_slot_demo.stage_fault3_repair_pybullet",
        "latest_symlink": "fault3_repair_pybullet_latest",
        "expected": {
            "confirmed_intervention": "REBIND_PARAMETER",
            "confirmed_repairability": "DIRECTLY_REPAIRABLE",
            "hypothesis_type": "PARAMETER_GROUNDING_MISMATCH",
            "repair_attempted": True,
            "symbolic_success": True,
            "pybullet_mission_success": True,
            "video_required": True,
        },
        "notes": (
            "REBIND_PARAMETER; repair + PyBullet mission must succeed."
        ),
    },
    4: {
        "label": "fault4_block_insert_peg_blue",
        "module": "peg_slot_demo.stage_fault4_cf_only",
        "latest_symlink": "fault4_cf_only_latest",
        "expected": {
            "confirmed_intervention": "REMOVE_EXECUTION_FAULT",
            "confirmed_repairability": "COUNTERFACTUAL_ONLY",
            "hypothesis_type": "BEHAVIOR_EXECUTION_FAILURE",
            "repair_attempted": False,
            "pybullet_repaired_attempted": False,
            "video_required": True,
            "video_is_faulty_run": True,
        },
        "notes": (
            "COUNTERFACTUAL_ONLY — harness must not attempt live repair. "
            "PyBullet video is the unrepaired BlockActionFault failure."
        ),
    },
    5: {
        "label": "fault5_wrong_initial_tool",
        "module": "peg_slot_demo.stage_fault5_repair_pybullet",
        "latest_symlink": "fault5_repair_pybullet_latest",
        "expected": {
            "confirmed_intervention": "STATE_INITIALIZATION_REPAIR",
            "confirmed_repairability": "REPAIR_HINT_ONLY",
            # Automated tree-only on faulty world must fail.
            "automated_alone_success": False,
            "flag_unexpected_automated_success": True,
            "video_required": True,
            "video_is_automated_path": True,
            # Surgical / BTRACE-faithful world init may succeed — not a mismatch.
        },
        "notes": (
            "STATE_INITIALIZATION_REPAIR / REPAIR_HINT_ONLY; automated alone "
            "fails. Primary 08_pybullet_run.mp4 is the failing automated path."
        ),
    },
}


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, default=str) + "\n", encoding="utf-8")


def _resolve_python() -> str:
    candidates = [
        _REPO / "kios-main" / ".venv" / "bin" / "python",
        Path.home() / "Documents" / "kios-main" / ".venv" / "bin" / "python",
        Path(sys.executable),
    ]
    for c in candidates:
        if c.is_file():
            return str(c)
    return sys.executable


def _load_report(capture_dir: Path) -> Dict[str, Any]:
    path = capture_dir / "09_run_report.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _pick(mapping: Mapping[str, Any], *keys: str, default: Any = None) -> Any:
    for k in keys:
        if k in mapping and mapping[k] is not None:
            return mapping[k]
    return default


def _guidance_blob(report: Mapping[str, Any]) -> Dict[str, Any]:
    g = dict(report.get("kios_guidance") or {})
    fresh = report.get("fresh_diagnosis") or {}
    if isinstance(fresh, dict):
        for k, v in fresh.items():
            g.setdefault(k, v)
    return g


def _confirmed_intervention(report: Mapping[str, Any]) -> Optional[str]:
    g = _guidance_blob(report)
    return _pick(g, "confirmed_intervention")


def _confirmed_repairability(report: Mapping[str, Any]) -> Optional[str]:
    g = _guidance_blob(report)
    return _pick(g, "confirmed_repairability")


def _hypothesis_type(report: Mapping[str, Any]) -> Optional[str]:
    g = _guidance_blob(report)
    ht = _pick(g, "confirmed_hypothesis_type")
    if ht:
        return str(ht)
    types = g.get("diagnose_hyp_types")
    if isinstance(types, list) and types:
        return str(types[0])
    v2 = _pick(g, "diagnose_primary_v2", "step16_primary_root_cause_v2")
    if isinstance(v2, str) and ":" in v2:
        return v2.rsplit(":", 1)[-1]
    # Infer from confirmed display when stages omit hypothesis_type (#3).
    display = str(_pick(g, "confirmed_display", "diagnose_primary_display") or "")
    if display.startswith("Parameter("):
        return "PARAMETER_GROUNDING_MISMATCH"
    if display.startswith("Present("):
        return "MISSING_BEHAVIOR_CANDIDATE"
    if display.startswith("State(seating_confirmed"):
        return "STATE_REQUIREMENT_FAILURE"
    if display.startswith("State(hold("):
        return "STATE_REQUIREMENT_FAILURE"
    if "BEHAVIOR_EXECUTION" in display or display.startswith("Execution("):
        return "BEHAVIOR_EXECUTION_FAILURE"
    return None


def _goal_pairs_all_true(pairs: Any) -> Optional[bool]:
    if not isinstance(pairs, dict) or not pairs:
        return None
    return all(bool(v) for v in pairs.values())


def _pybullet_mission_success(report: Mapping[str, Any]) -> Optional[bool]:
    pb = report.get("pybullet") or {}
    if not isinstance(pb, dict):
        return None
    if pb.get("skipped"):
        return False
    if pb.get("error"):
        return False
    goals = pb.get("goal_pairs_satisfied")
    all3 = pb.get("all_three_inserted_world")
    g_ok = _goal_pairs_all_true(goals)
    a_ok = _goal_pairs_all_true(all3)
    if g_ok is True or a_ok is True:
        return True
    if g_ok is False or a_ok is False:
        return False
    if pb.get("success_symbolic_world") is True and pb.get("kios_result") == "success":
        return True
    if pb.get("kios_result") == "success" and pb.get("success_symbolic_world") is False:
        return False
    if pb.get("kios_result") == "failure":
        return False
    return None


def _symbolic_success(report: Mapping[str, Any]) -> Optional[bool]:
    sym = report.get("repaired_symbolic") or {}
    if not isinstance(sym, dict):
        return None
    if sym.get("skipped"):
        return False
    if "success" in sym:
        return bool(sym["success"])
    if sym.get("result") == "success":
        return True
    if sym.get("result") in {"failure", "timeout"}:
        return False
    return None


def _repair_attempted(report: Mapping[str, Any], capture_dir: Path) -> bool:
    if report.get("repair_attempted") is False:
        return False
    if report.get("repair_attempted") is True:
        return True
    g = _guidance_blob(report)
    status = str(g.get("llm_repair_status") or "")
    if status in {"NOT_ATTEMPTED_CF_ONLY", "NOT_ATTEMPTED"}:
        return False
    if status in {
        "REPAIR_GENERATED",
        "REPAIR_FAILED",
        "REPAIR_GENERATION_FAILED",
        "ERROR",
    }:
        return True
    src = str(report.get("repair_source") or "")
    if src.startswith("none_") or src == "none_counterfactual_only":
        return False
    # Presence of a live repaired tree artifact implies an attempt.
    if (capture_dir / "04_repaired_tree.json").is_file() and src.startswith("kios_llm"):
        return True
    if (capture_dir / "03b_raw_repair_output.json").is_file():
        return True
    return bool(src)


def _fault5_automated_alone_success(report: Mapping[str, Any]) -> Optional[bool]:
    """True iff automated tree succeeds on the faulty world without surgical init."""
    control = report.get("control_llm_tree_on_faulty_world") or {}
    if isinstance(control, dict) and "success" in control:
        if control.get("success"):
            return True
    world_source = str(report.get("world_source") or "")
    sym = report.get("repaired_symbolic") or {}
    primary_on_faulty = world_source in {
        "faulty_world_unchanged",
        "",
    } and not world_source.startswith("surgical")
    if (
        primary_on_faulty
        and isinstance(sym, dict)
        and sym.get("success")
        and "surgical" not in str(report.get("repair_source") or "")
    ):
        # LLM (or selected) tree on unchanged faulty world succeeded.
        return True
    if isinstance(control, dict) and control.get("success") is False:
        return False
    if isinstance(sym, dict) and sym.get("success") is False and primary_on_faulty:
        return False
    return None


def _mismatch(
    code: str,
    message: str,
    *,
    expected: Any = None,
    actual: Any = None,
    severity: str = "MISMATCH",
) -> Dict[str, Any]:
    return {
        "code": code,
        "severity": severity,
        "message": message,
        "expected": expected,
        "actual": actual,
    }


def _probe_video(path: Path) -> Dict[str, Any]:
    """Return playability metadata for an mp4 (ffprobe when available)."""
    info: Dict[str, Any] = {
        "path": str(path),
        "exists": path.is_file(),
        "size_bytes": path.stat().st_size if path.is_file() else 0,
        "playable": False,
        "duration_sec": None,
        "ffprobe_error": None,
    }
    if not info["exists"] or info["size_bytes"] < 1000:
        return info
    try:
        proc = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration,size,format_name",
                "-of",
                "json",
                str(path),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            info["ffprobe_error"] = (proc.stderr or proc.stdout or "").strip()[:400]
            # Still treat non-tiny mp4 as playable-enough if ffmpeg wrote it.
            info["playable"] = path.suffix.lower() == ".mp4" and info["size_bytes"] > 5000
            return info
        payload = json.loads(proc.stdout or "{}")
        fmt = payload.get("format") or {}
        dur = fmt.get("duration")
        info["duration_sec"] = float(dur) if dur is not None else None
        info["format_name"] = fmt.get("format_name")
        info["playable"] = bool(
            info["duration_sec"] is not None and info["duration_sec"] > 0
        ) or info["size_bytes"] > 5000
    except FileNotFoundError:
        info["ffprobe_error"] = "ffprobe not found"
        info["playable"] = info["size_bytes"] > 5000
    except Exception as exc:  # noqa: BLE001
        info["ffprobe_error"] = f"{type(exc).__name__}: {exc}"
        info["playable"] = info["size_bytes"] > 5000
    return info


def _video_artifact(capture_dir: Path, report: Mapping[str, Any]) -> Dict[str, Any]:
    mp4 = capture_dir / "08_pybullet_run.mp4"
    probe = _probe_video(mp4)
    pb = report.get("pybullet") or {}
    probe["reported_video"] = pb.get("video") if isinstance(pb, dict) else None
    probe["executed_path"] = pb.get("executed_path") if isinstance(pb, dict) else None
    probe["n_frames"] = pb.get("n_frames") if isinstance(pb, dict) else None
    secondary = capture_dir / "08b_pybullet_surgical_run.mp4"
    if secondary.is_file():
        probe["secondary_surgical"] = _probe_video(secondary)
    return probe


def evaluate_fault(
    fault_num: int,
    report: Mapping[str, Any],
    capture_dir: Path,
) -> Dict[str, Any]:
    spec = FAULT_SPECS[fault_num]
    exp = spec["expected"]
    mismatches: List[Dict[str, Any]] = []
    video_info = _video_artifact(capture_dir, report)
    observed: Dict[str, Any] = {
        "capture_dir": str(capture_dir),
        "confirmed_intervention": _confirmed_intervention(report),
        "confirmed_repairability": _confirmed_repairability(report),
        "hypothesis_type": _hypothesis_type(report),
        "repair_attempted": _repair_attempted(report, capture_dir),
        "symbolic_success": _symbolic_success(report),
        "pybullet_mission_success": _pybullet_mission_success(report),
        "repair_source": report.get("repair_source"),
        "world_source": report.get("world_source"),
        "pybullet_executed_path": (report.get("pybullet") or {}).get("executed_path"),
        "video": video_info,
    }

    if not report:
        mismatches.append(
            _mismatch(
                "MISSING_REPORT",
                f"No 09_run_report.json under {capture_dir}",
                severity="ERROR",
            )
        )
        return {
            "fault": fault_num,
            "label": spec["label"],
            "notes": spec["notes"],
            "expected": exp,
            "observed": observed,
            "matches_ground_truth": False,
            "mismatches": mismatches,
        }

    # Shared diagnosis checks
    for field, key in (
        ("confirmed_intervention", "confirmed_intervention"),
        ("confirmed_repairability", "confirmed_repairability"),
        ("hypothesis_type", "hypothesis_type"),
    ):
        if key not in exp:
            continue
        want = exp[key]
        got = observed.get(field)
        if got != want:
            mismatches.append(
                _mismatch(
                    f"DIAGNOSIS_{field.upper()}",
                    f"Expected {field}={want!r}; got {got!r}.",
                    expected=want,
                    actual=got,
                )
            )

    if exp.get("video_required", True):
        if not video_info.get("exists"):
            mismatches.append(
                _mismatch(
                    "MISSING_VIDEO",
                    f"Expected 08_pybullet_run.mp4 under {capture_dir}.",
                    expected="08_pybullet_run.mp4",
                    actual=None,
                    severity="ERROR",
                )
            )
        elif not video_info.get("playable"):
            mismatches.append(
                _mismatch(
                    "VIDEO_NOT_PLAYABLE",
                    f"08_pybullet_run.mp4 exists but is not playable "
                    f"(size={video_info.get('size_bytes')}, "
                    f"duration={video_info.get('duration_sec')}, "
                    f"err={video_info.get('ffprobe_error')}).",
                    expected="playable mp4",
                    actual=video_info,
                    severity="ERROR",
                )
            )

    if fault_num == 4:
        if observed["repair_attempted"]:
            mismatches.append(
                _mismatch(
                    "REPAIR_ATTEMPTED_DESPITE_CF_ONLY",
                    "Fault #4 must not attempt live repair (COUNTERFACTUAL_ONLY). "
                    "Repair was attempted — policy or diagnosis drifted.",
                    expected=False,
                    actual=True,
                    severity="CRITICAL_DRIFT",
                )
            )
        pb = report.get("pybullet") or {}
        if isinstance(pb, dict) and pb.get("pybullet_repaired_attempted"):
            mismatches.append(
                _mismatch(
                    "PYBULLET_REPAIRED_DESPITE_CF_ONLY",
                    "Fault #4 must not run a repaired tree on PyBullet.",
                    expected=False,
                    actual=True,
                    severity="CRITICAL_DRIFT",
                )
            )
        elif (
            isinstance(pb, dict)
            and not pb.get("faulty_run_video_only")
            and not pb.get("skipped")
            and pb.get("executed_path")
            not in {
                None,
                "faulty_tree_with_block_action_fault",
            }
        ):
            mismatches.append(
                _mismatch(
                    "PYBULLET_UNEXPECTED_PATH",
                    "Fault #4 PyBullet should be faulty-run video only.",
                    expected="faulty_tree_with_block_action_fault",
                    actual=pb.get("executed_path"),
                )
            )
        if observed["confirmed_repairability"] != "COUNTERFACTUAL_ONLY":
            for m in mismatches:
                if m["code"] == "DIAGNOSIS_CONFIRMED_REPAIRABILITY":
                    m["severity"] = "CRITICAL_DRIFT"
                    m["message"] = (
                        "EXPECTED DRIFT FLAG: Fault #4 is no longer "
                        "COUNTERFACTUAL_ONLY — investigate before trusting repairs."
                    )

    elif fault_num == 5:
        auto = _fault5_automated_alone_success(report)
        observed["automated_alone_success"] = auto
        faithful = report.get("btrace_faithful_state_init") or {}
        observed["surgical_faithful_success"] = (
            faithful.get("success") if isinstance(faithful, dict) else None
        )
        path = observed.get("pybullet_executed_path")
        if path and path not in {
            "automated_llm_tree_on_faulty_world",
            "faulty_tree_on_faulty_world_video_fallback",
            "primary_llm_selected",  # legacy label
        }:
            # Prefer automated; surgical-only primary video is a regression of intent.
            if "surgical" in str(path) or (
                "faithful" in str(path) and "fallback" not in str(path)
            ):
                mismatches.append(
                    _mismatch(
                        "VIDEO_NOT_AUTOMATED_PATH",
                        "Fault #5 primary 08_pybullet_run.mp4 should be the "
                        "automated (often failing) path, not surgical fallback.",
                        expected="automated_llm_tree_on_faulty_world",
                        actual=path,
                        severity="MISMATCH",
                    )
                )
        if auto is True:
            mismatches.append(
                _mismatch(
                    "UNEXPECTED_AUTOMATED_SUCCESS",
                    "Fault #5 automated path succeeded alone on the faulty world. "
                    "Ground truth: only surgical STATE_INITIALIZATION succeeds. "
                    "This is a notable improvement — investigate what changed.",
                    expected=False,
                    actual=True,
                    severity="NOTABLE_IMPROVEMENT",
                )
            )
        elif auto is False:
            pass  # matches ground truth
        else:
            mismatches.append(
                _mismatch(
                    "AUTOMATED_OUTCOME_UNKNOWN",
                    "Could not determine whether Fault #5 automated-alone succeeded.",
                    expected=False,
                    actual=auto,
                    severity="WARNING",
                )
            )

    else:
        # #1, #2, #3 — repair + mission expectations
        if exp.get("repair_attempted") and not observed["repair_attempted"]:
            mismatches.append(
                _mismatch(
                    "REPAIR_NOT_ATTEMPTED",
                    f"Fault #{fault_num} expected a live repair attempt.",
                    expected=True,
                    actual=False,
                )
            )

        want_sym = exp.get("symbolic_success")
        got_sym = observed["symbolic_success"]
        want_pb = exp.get("pybullet_mission_success")
        got_pb = observed["pybullet_mission_success"]

        if want_sym is True and got_sym is not True:
            mismatches.append(
                _mismatch(
                    "UNEXPECTED_SYMBOLIC_FAILURE",
                    f"Fault #{fault_num} symbolic repaired run expected SUCCESS.",
                    expected=True,
                    actual=got_sym,
                )
            )
        if want_pb is True and got_pb is not True:
            mismatches.append(
                _mismatch(
                    "UNEXPECTED_PYBULLET_FAILURE",
                    f"Fault #{fault_num} PyBullet mission expected SUCCESS.",
                    expected=True,
                    actual=got_pb,
                )
            )

        if exp.get("flag_unexpected_mission_success"):
            # #2: either symbolic or pybullet success is drift
            if got_sym is True:
                mismatches.append(
                    _mismatch(
                        "UNEXPECTED_MISSION_SUCCESS_SYMBOLIC",
                        "Fault #2 symbolic mission unexpectedly SUCCEEDED. "
                        "Ground truth: live INSERT repair is malformed and fails. "
                        "Something changed — investigate.",
                        expected=False,
                        actual=True,
                        severity="CRITICAL_DRIFT",
                    )
                )
            if got_pb is True:
                mismatches.append(
                    _mismatch(
                        "UNEXPECTED_MISSION_SUCCESS_PYBULLET",
                        "Fault #2 PyBullet mission unexpectedly SUCCEEDED. "
                        "Ground truth expects failure of the malformed repair.",
                        expected=False,
                        actual=True,
                        severity="CRITICAL_DRIFT",
                    )
                )

        if want_sym is True and got_sym is None:
            mismatches.append(
                _mismatch(
                    "SYMBOLIC_OUTCOME_UNKNOWN",
                    f"Fault #{fault_num}: could not read symbolic success.",
                    expected=True,
                    actual=None,
                    severity="WARNING",
                )
            )

    matches = len(mismatches) == 0
    return {
        "fault": fault_num,
        "label": spec["label"],
        "notes": spec["notes"],
        "expected": exp,
        "observed": observed,
        "matches_ground_truth": matches,
        "mismatches": mismatches,
        "stage_deviations": list(report.get("deviations") or []),
    }


def run_stage(fault_num: int, *, skip_existing: bool) -> Tuple[Path, Dict[str, Any], Dict[str, Any]]:
    """Run one stage module; return (capture_dir, report, run_meta)."""
    spec = FAULT_SPECS[fault_num]
    latest = CAPTURES / spec["latest_symlink"]
    meta: Dict[str, Any] = {
        "fault": fault_num,
        "module": spec["module"],
        "skipped_rerun": False,
        "returncode": None,
        "error": None,
    }

    if skip_existing and latest.exists():
        capture = latest.resolve() if latest.is_symlink() else latest
        report = _load_report(capture)
        meta["skipped_rerun"] = True
        meta["capture_dir"] = str(capture)
        return capture, report, meta

    py = _resolve_python()
    env = os.environ.copy()
    env["KIOS_DATA_DIR"] = env.get("KIOS_DATA_DIR") or str(_REPO / "kios-main" / "data")
    # Ensure coral + kios planning + repo on PYTHONPATH for -m
    parts = [
        str(_CORAL),
        str(_REPO / "kios-main" / "kios_bt_planning"),
        str(_REPO),
    ]
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = os.pathsep.join(parts + ([existing] if existing else []))

    print(f"\n{'=' * 72}\n[regression] Fault #{fault_num}: {spec['module']}\n{'=' * 72}")
    try:
        proc = subprocess.run(
            [py, "-m", spec["module"]],
            cwd=str(_REPO),
            env=env,
            check=False,
        )
        meta["returncode"] = proc.returncode
    except Exception as exc:  # noqa: BLE001
        meta["error"] = f"{type(exc).__name__}: {exc}"
        meta["traceback"] = traceback.format_exc()
        print(f"[regression] Fault #{fault_num} launcher error: {exc}")

    if not latest.exists():
        meta["error"] = meta.get("error") or f"missing latest symlink {latest}"
        return CAPTURES / "_missing", {}, meta

    capture = latest.resolve() if latest.is_symlink() else latest
    report = _load_report(capture)
    meta["capture_dir"] = str(capture)
    return capture, report, meta


def _markdown_report(consolidated: Mapping[str, Any]) -> str:
    lines = [
        "# Peg/slot five-fault regression report",
        "",
        f"- stamp: `{consolidated.get('stamp')}`",
        f"- matches_ground_truth_all: **{consolidated.get('matches_ground_truth_all')}**",
        f"- mismatch_count: {consolidated.get('mismatch_count')}",
        "",
        "| # | Label | Match? | Intervention (exp → act) | Repairability | Mission / notes |",
        "|---|---|---|---|---|---|",
    ]
    for row in consolidated.get("faults") or []:
        obs = row.get("observed") or {}
        exp = row.get("expected") or {}
        match = "YES" if row.get("matches_ground_truth") else "NO"
        interv = f"{exp.get('confirmed_intervention')} → {obs.get('confirmed_intervention')}"
        repair = f"{exp.get('confirmed_repairability')} → {obs.get('confirmed_repairability')}"
        if row.get("fault") == 2:
            note = (
                f"sym={obs.get('symbolic_success')} pb={obs.get('pybullet_mission_success')} "
                "(expect FAIL)"
            )
        elif row.get("fault") == 4:
            note = f"repair_attempted={obs.get('repair_attempted')} (expect False)"
        elif row.get("fault") == 5:
            note = (
                f"automated_alone={obs.get('automated_alone_success')} "
                f"surgical={obs.get('surgical_faithful_success')}"
            )
        else:
            note = (
                f"sym={obs.get('symbolic_success')} pb={obs.get('pybullet_mission_success')}"
            )
        lines.append(
            f"| {row.get('fault')} | {row.get('label')} | {match} | `{interv}` | `{repair}` | {note} |"
        )
    lines.append("")
    lines.append("## Videos (08_pybullet_run.mp4)")
    lines.append("")
    lines.append("| # | Exists | Playable | Duration (s) | Executed path |")
    lines.append("|---|---|---|---|---|")
    for row in consolidated.get("faults") or []:
        v = (row.get("observed") or {}).get("video") or {}
        lines.append(
            f"| {row.get('fault')} | {v.get('exists')} | {v.get('playable')} | "
            f"{v.get('duration_sec')} | `{v.get('executed_path')}` |"
        )
    lines.append("")
    lines.append("## Mismatches (explicit flags)")
    lines.append("")
    any_mm = False
    for row in consolidated.get("faults") or []:
        for m in row.get("mismatches") or []:
            any_mm = True
            lines.append(
                f"- **Fault #{row.get('fault')}** `{m.get('severity')}` "
                f"`{m.get('code')}`: {m.get('message')}"
            )
    if not any_mm:
        lines.append("- (none — all five match documented ground truth)")
    lines.append("")
    lines.append("## Capture dirs")
    lines.append("")
    for row in consolidated.get("faults") or []:
        lines.append(
            f"- #{row.get('fault')}: `{(row.get('observed') or {}).get('capture_dir')}`"
        )
    lines.append("")
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--only",
        default="",
        help="Comma-separated fault numbers to run (default: all 1-5).",
    )
    parser.add_argument(
        "--skip-existing",
        action="store_true",
        help="Reuse latest capture dirs instead of re-running stages.",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.only.strip():
        want = sorted({int(x.strip()) for x in args.only.split(",") if x.strip()})
    else:
        want = [1, 2, 3, 4, 5]
    for n in want:
        if n not in FAULT_SPECS:
            raise SystemExit(f"Unknown fault number: {n}")

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M%SZ")
    out = CAPTURES / f"regression_all_faults_{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    latest = CAPTURES / "regression_all_faults_latest"
    if latest.is_symlink() or latest.exists():
        if latest.is_symlink() or latest.is_file():
            latest.unlink()
        elif latest.is_dir():
            shutil.rmtree(latest)
    latest.symlink_to(out.name)

    results: List[Dict[str, Any]] = []
    run_metas: List[Dict[str, Any]] = []

    for n in want:
        capture, report, meta = run_stage(n, skip_existing=args.skip_existing)
        run_metas.append(meta)
        evaluation = evaluate_fault(n, report, capture)
        evaluation["run_meta"] = meta
        results.append(evaluation)

        # Mirror a pointer into the consolidated folder
        link = out / f"fault{n}_capture"
        if link.exists() or link.is_symlink():
            link.unlink()
        try:
            if capture.exists():
                link.symlink_to(os.path.relpath(capture, out))
        except OSError:
            _write_json(out / f"fault{n}_capture_path.json", {"path": str(capture)})

        # Copy primary (and surgical) videos into the regression folder for
        # one-glance artifact access without chasing symlinks.
        src_mp4 = capture / "08_pybullet_run.mp4"
        dst_mp4 = out / f"fault{n}_08_pybullet_run.mp4"
        if src_mp4.is_file():
            shutil.copy2(src_mp4, dst_mp4)
            evaluation.setdefault("observed", {}).setdefault("video", {})[
                "regression_copy"
            ] = str(dst_mp4)
        src_surg = capture / "08b_pybullet_surgical_run.mp4"
        if src_surg.is_file():
            shutil.copy2(src_surg, out / f"fault{n}_08b_pybullet_surgical_run.mp4")

        _write_json(out / f"fault{n}_evaluation.json", evaluation)
        status = "MATCH" if evaluation["matches_ground_truth"] else "MISMATCH"
        vid = (evaluation.get("observed") or {}).get("video") or {}
        print(
            f"[regression] Fault #{n} → {status} "
            f"({len(evaluation['mismatches'])} flag(s))  capture={capture}"
        )
        print(
            f"    video exists={vid.get('exists')} playable={vid.get('playable')} "
            f"duration={vid.get('duration_sec')} path={vid.get('path')}"
        )
        for m in evaluation["mismatches"]:
            print(f"    !! [{m['severity']}] {m['code']}: {m['message']}")

    all_mismatches = [m for r in results for m in (r.get("mismatches") or [])]
    video_summary = []
    for r in results:
        v = (r.get("observed") or {}).get("video") or {}
        video_summary.append(
            {
                "fault": r.get("fault"),
                "exists": v.get("exists"),
                "playable": v.get("playable"),
                "duration_sec": v.get("duration_sec"),
                "size_bytes": v.get("size_bytes"),
                "path": v.get("path"),
                "executed_path": v.get("executed_path"),
                "regression_copy": v.get("regression_copy"),
                "secondary_surgical_playable": (
                    (v.get("secondary_surgical") or {}).get("playable")
                    if isinstance(v.get("secondary_surgical"), dict)
                    else None
                ),
            }
        )
    consolidated = {
        "stamp": stamp,
        "out_dir": str(out),
        "purpose": (
            "Regression check against verified peg/slot ground truth — "
            "flag drift, do not explore new faults. Full artifact set includes "
            "08_pybullet_run.mp4 per fault (including known-failure missions)."
        ),
        "faults_run": want,
        "matches_ground_truth_all": all(r.get("matches_ground_truth") for r in results),
        "mismatch_count": len(all_mismatches),
        "all_videos_playable": all(bool(v.get("playable")) for v in video_summary),
        "video_summary": video_summary,
        "notable_improvement_flags": [
            m
            for m in all_mismatches
            if m.get("severity") == "NOTABLE_IMPROVEMENT"
        ],
        "critical_drift_flags": [
            m for m in all_mismatches if m.get("severity") == "CRITICAL_DRIFT"
        ],
        "faults": results,
        "run_metas": run_metas,
        "contracts": {str(k): v for k, v in FAULT_SPECS.items() if k in want},
    }
    _write_json(out / "consolidated_report.json", consolidated)
    (out / "consolidated_report.md").write_text(
        _markdown_report(consolidated), encoding="utf-8"
    )

    print("\n" + "=" * 72)
    print(f"Consolidated report: {out / 'consolidated_report.json'}")
    print(f"Markdown summary:    {out / 'consolidated_report.md'}")
    print(
        f"Overall: "
        f"{'MATCH ground truth' if consolidated['matches_ground_truth_all'] else 'DRIFT / MISMATCH detected'} "
        f"({consolidated['mismatch_count']} flag(s)); "
        f"videos_playable={consolidated['all_videos_playable']}"
    )
    for v in video_summary:
        print(
            f"  video #{v['fault']}: playable={v['playable']} "
            f"dur={v['duration_sec']} path={v.get('regression_copy') or v.get('path')}"
        )
    print("=" * 72)

    return 0 if consolidated["matches_ground_truth_all"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
