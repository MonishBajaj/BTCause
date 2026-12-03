"""
Phase 4C-lite — run VirtualHome symbolic + BTRACE baseline, then every fault config.

Orchestrates ``main_VH_btrace.py`` (does not duplicate its logic). Isolated failures
per fault config; suite artifacts under ``btrace_outputs/vh/fault_suite/``.

Usage (from this directory)::

    python run_vh_fault_suite.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_SCRIPT_DIR = Path(__file__).resolve().parent
_BTPG_ROOT = _SCRIPT_DIR.parent
_CORAL = _BTPG_ROOT.parent / "coral_pipeline"
_VH_OUT = _SCRIPT_DIR / "btrace_outputs" / "vh"
_FAULT_CONFIG_DIR = _SCRIPT_DIR / "fault_configs"
_SUITE_OUT = _VH_OUT / "fault_suite"
_MAIN = _SCRIPT_DIR / "main_VH_btrace.py"

_BASELINE_MATRIX = _VH_OUT / "btpg_vh_baseline_matrix.json"
_FAULT_MATRIX = _VH_OUT / "btpg_vh_fault_matrix.json"
_COMPARISON_JSON = _VH_OUT / "btpg_vh_observability_comparison.json"


def _ensure_coral_path() -> bool:
    if not _CORAL.is_dir():
        return False
    cp = str(_CORAL.resolve())
    if cp not in sys.path:
        sys.path.insert(0, cp)
    return True


def _read_json(path: Path) -> Optional[Any]:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _first_matrix_row(path: Path) -> Optional[Dict[str, Any]]:
    data = _read_json(path)
    if not isinstance(data, dict):
        return None
    rows = data.get("rows")
    if not rows or not isinstance(rows[0], dict):
        return None
    return dict(rows[0])


def _run_main_vh(
    *,
    fault_config: Optional[Path],
    timeout_s: int = 600,
) -> Tuple[int, str, str]:
    env = os.environ.copy()
    env["BTPG_BTRACE_ADAPTER"] = "1"
    if fault_config is not None:
        env["BTPG_BTRACE_FAULT_CONFIG"] = str(fault_config.resolve())
    else:
        env.pop("BTPG_BTRACE_FAULT_CONFIG", None)
    proc = subprocess.run(
        [sys.executable, str(_MAIN)],
        cwd=str(_SCRIPT_DIR),
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout_s,
    )
    return proc.returncode, proc.stdout or "", proc.stderr or ""


def _failed_stub_row(
    config_path: Path, *, exit_code: int, stderr: str, stdout_tail: str
) -> Dict[str, Any]:
    tail = (stderr or "")[-4000:]
    out_tail = (stdout or "")[-2000:]
    return {
        "scenario_name": f"suite_failed:{config_path.stem}",
        "fault_type": "suite_run_failed",
        "fault_config_path": str(config_path.resolve()),
        "suite_entry_type": "fault",
        "suite_run_failed": True,
        "suite_subprocess_exit_code": exit_code,
        "suite_subprocess_stderr_tail": tail,
        "suite_subprocess_stdout_tail": out_tail,
        "fault_applied": None,
        "fault_effect": "suite_run_failed",
        "fault_message": f"Subprocess exit {exit_code}; see suite_subprocess_stderr_tail.",
        "suite_detectable_causal_signal": None,
        "suite_comparison_present": False,
    }


def main() -> int:
    if not _MAIN.is_file():
        print("[Phase4C-lite] main_VH_btrace.py not found:", _MAIN)
        return 2

    if not _ensure_coral_path():
        print("[Phase4C-lite] coral_pipeline not found at", _CORAL)
        return 2

    from btrace.integrations.evaluation.export import write_matrix_csv
    from btrace.integrations.evaluation.fault_suite import (
        annotate_baseline_row_for_suite,
        build_fault_suite_summary,
        merge_fault_row_with_comparison,
    )

    _SUITE_OUT.mkdir(parents=True, exist_ok=True)

    print("[Phase4C-lite] Running baseline (no BTPG_BTRACE_FAULT_CONFIG) …")
    base_code, base_out, base_err = _run_main_vh(fault_config=None)
    baseline_row: Optional[Dict[str, Any]] = None
    if base_code == 0:
        baseline_row = _first_matrix_row(_BASELINE_MATRIX)
    else:
        print(
            f"[Phase4C-lite] Baseline subprocess failed (exit {base_code}); "
            "suite will continue without baseline row."
        )
        if base_err.strip():
            print(base_err[-2000:])

    configs = sorted(_FAULT_CONFIG_DIR.glob("*.json"))
    if not configs:
        print("[Phase4C-lite] No fault_configs/*.json found under", _FAULT_CONFIG_DIR)

    fault_rows: List[Optional[Dict[str, Any]]] = []
    comparisons: List[Optional[Dict[str, Any]]] = []
    run_ok: List[bool] = []
    configs_failed: List[Dict[str, Any]] = []
    fault_runs_payload: List[Dict[str, Any]] = []

    for cfg in configs:
        print(f"[Phase4C-lite] Fault run: {cfg.name} …")
        code, out, err = _run_main_vh(fault_config=cfg)
        ok = code == 0
        run_ok.append(ok)
        row: Optional[Dict[str, Any]] = None
        comp: Optional[Dict[str, Any]] = None
        if not ok:
            configs_failed.append(
                {
                    "config_path": str(cfg.resolve()),
                    "exit_code": code,
                    "stderr_tail": (err or "")[-4000:],
                }
            )
            stub = _failed_stub_row(cfg, exit_code=code, stderr=err, stdout_tail=out)
            fault_runs_payload.append(
                {
                    "config_path": str(cfg.resolve()),
                    "config_name": cfg.name,
                    "exit_code": code,
                    "run_succeeded": False,
                    "fault_row": stub,
                    "observability_comparison": None,
                }
            )
            fault_rows.append(stub)
            comparisons.append(None)
            continue

        row = _first_matrix_row(_FAULT_MATRIX)
        if row is None:
            configs_failed.append(
                {
                    "config_path": str(cfg.resolve()),
                    "exit_code": code,
                    "stderr_tail": "exit 0 but btpg_vh_fault_matrix.json missing or empty",
                }
            )
            run_ok[-1] = False
            stub = _failed_stub_row(
                cfg,
                exit_code=code,
                stderr="btpg_vh_fault_matrix.json missing after successful exit",
                stdout_tail=out,
            )
            fault_runs_payload.append(
                {
                    "config_path": str(cfg.resolve()),
                    "config_name": cfg.name,
                    "exit_code": code,
                    "run_succeeded": False,
                    "fault_row": stub,
                    "observability_comparison": None,
                }
            )
            fault_rows.append(stub)
            comparisons.append(None)
            continue

        comp_data = _read_json(_COMPARISON_JSON)
        comp = comp_data if isinstance(comp_data, dict) else None
        fault_runs_payload.append(
            {
                "config_path": str(cfg.resolve()),
                "config_name": cfg.name,
                "exit_code": code,
                "run_succeeded": True,
                "fault_row": row,
                "observability_comparison": comp,
            }
        )
        fault_rows.append(row)
        comparisons.append(comp)

    summary_core = build_fault_suite_summary(
        fault_rows,
        comparisons,
        baseline_row=baseline_row,
        run_ok=run_ok,
    )
    summary: Dict[str, Any] = {
        **summary_core,
        "baseline_subprocess_exit_code": base_code,
        "baseline_row_present": baseline_row is not None,
        "configs_failed_to_run": configs_failed,
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "fault_suite_output_dir": str(_SUITE_OUT.resolve()),
    }

    csv_rows: List[Dict[str, Any]] = []
    if baseline_row is not None:
        csv_rows.append(annotate_baseline_row_for_suite(baseline_row))
    for fr in fault_runs_payload:
        fr_row = fr.get("fault_row")
        if isinstance(fr_row, dict):
            c = fr.get("observability_comparison")
            comp_dict = c if isinstance(c, dict) else None
            csv_rows.append(merge_fault_row_with_comparison(fr_row, comp_dict))

    matrix_json: Dict[str, Any] = {
        "phase": "4c_lite",
        "generated_utc": summary["generated_utc"],
        "baseline_subprocess": {
            "exit_code": base_code,
            "row": baseline_row,
        },
        "fault_runs": fault_runs_payload,
        "suite_matrix_rows": csv_rows,
    }
    matrix_json_path = _SUITE_OUT / "fault_suite_matrix.json"
    matrix_json_path.write_text(
        json.dumps(matrix_json, indent=2, default=str),
        encoding="utf-8",
    )
    write_matrix_csv(csv_rows, _SUITE_OUT / "fault_suite_matrix.csv")

    summary_path = _SUITE_OUT / "fault_suite_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")

    print()
    print("[Phase4C-lite] Fault Suite Summary")
    print(f"- Total configs: {summary['total_configs']}")
    print(f"- Successful runs: {summary['successful_runs']}")
    print(f"- Failed runs: {summary['failed_runs']}")
    print(f"- Applied faults: {summary['applied_faults']}")
    print(f"- No-op faults: {summary['no_op_faults']}")
    print(f"- Detectable causal signals: {summary['detectable_faults']}")
    print(f"- Root-cause matches: {summary['root_cause_matches']}")
    _amd = summary.get("average_merit_delta")
    _atd = summary.get("average_tick_delta")
    print(
        f"- Avg MERIT delta: {_amd if _amd is not None else 'n/a'} "
        f"(over runs with baseline + fault merit)"
    )
    print(
        f"- Avg tick delta: {_atd if _atd is not None else 'n/a'} "
        f"(over runs with baseline + fault ticks)"
    )
    print(f"- Output directory: {_SUITE_OUT.resolve()}")
    print(f"  matrix JSON: {matrix_json_path.resolve()}")
    print(f"  summary JSON: {summary_path.resolve()}")

    return 1 if base_code != 0 or configs_failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
