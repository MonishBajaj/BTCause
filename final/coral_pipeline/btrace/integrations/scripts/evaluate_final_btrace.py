#!/usr/bin/env python3
"""Reproduce corrected-fidelity final metrics and Prompt-10 evaluation tables.

Does not modify production causal inference.

Usage:
  # Harvest-only (uses existing phase33 artifacts; default):
  python -m btrace.integrations.scripts.evaluate_final_btrace

  # Optionally re-run corrected 12-scenario suite into a NEW directory first:
  python -m btrace.integrations.scripts.evaluate_final_btrace --rerun-corrected \\
      --out-dir coral_pipeline/btrace_outputs/baselines/phase34_corrected_rerun_tmp
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

_CORAL = Path(__file__).resolve().parents[3]
_REPO = _CORAL.parent
if str(_CORAL) not in sys.path:
    sys.path.insert(0, str(_CORAL))
_KIOS = _REPO / "kios-main" / "kios_bt_planning"
if _KIOS.is_dir() and str(_KIOS) not in sys.path:
    sys.path.insert(0, str(_KIOS))
os.environ.setdefault("KIOS_DATA_DIR", str(_REPO / "kios-main" / "data"))

from btrace.integrations.evaluation.comprehensive_final_evaluation import (  # noqa: E402
    OUT,
    PHASE33,
    build_report,
    write_outputs,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rerun-corrected",
        action="store_true",
        help="Re-run corrected-fidelity 12-scenario suite before harvesting (optional).",
    )
    parser.add_argument(
        "--out-dir",
        help="NEW out-dir for optional corrected re-run (must not be protected).",
    )
    args = parser.parse_args(argv)

    if args.rerun_corrected:
        if not args.out_dir:
            raise SystemExit("--out-dir required with --rerun-corrected")
        cmd = [
            sys.executable,
            str(_CORAL / "btrace" / "integrations" / "scripts" / "evaluate_same_benchmark_to_dir.py"),
            "--out-dir",
            args.out_dir,
            "--predicate-removal-fidelity",
            "corrected",
            "--skip-fault-suite",
        ]
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join(
            [str(_CORAL), str(_KIOS), env.get("PYTHONPATH", "")]
        )
        print("+", " ".join(cmd), flush=True)
        subprocess.check_call(cmd, cwd=str(_REPO), env=env)

    if not (PHASE33 / "overall_same_benchmark_summary.json").is_file():
        raise SystemExit(f"missing corrected-fidelity artifacts: {PHASE33}")

    report = build_report()
    write_outputs(report)
    metrics = report["metrics"]
    print(json.dumps({
        "primary_track": "phase33_corrected_benchmark_fidelity",
        "correct": metrics["correct"],
        "wrong_available": metrics["wrong_available"],
        "unresolved": metrics["unresolved"],
        "resolved_precision": metrics["resolved_precision"],
        "correct_diagnosis_coverage": metrics["correct_diagnosis_coverage"],
        "healthy_UNKNOWN": report["unknown_quality"]["healthy_UNKNOWN"],
        "architectural_UNKNOWN": report["unknown_quality"]["architectural_UNKNOWN"],
        "freeze_decision": report["freeze_decision"],
        "outputs": str(OUT),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
