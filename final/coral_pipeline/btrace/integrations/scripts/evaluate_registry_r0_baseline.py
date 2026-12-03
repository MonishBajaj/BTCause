#!/usr/bin/env python3
"""Registry R0: run corrected-fidelity 12-scenario benchmark in OFF and PASSIVE modes.

Does not modify diagnosis algorithms. Writes to a NEW out root (never phase33).

Usage:
  python -m btrace.integrations.scripts.evaluate_registry_r0_baseline \\
    --out-dir coral_pipeline/btrace_outputs/baselines/registry_r0_safety_baseline
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping

_CORAL = Path(__file__).resolve().parents[3]
_REPO = _CORAL.parent
if str(_CORAL) not in sys.path:
    sys.path.insert(0, str(_CORAL))

from btrace.integrations.evaluation.benchmark_output_safety import (  # noqa: E402
    ProtectedOutputError,
    protected_paths_for_snapshot,
    validate_new_benchmark_out_dir,
)
from bt_registry.safety.causal_identity import (  # noqa: E402
    compare_fingerprints,
    harvest_benchmark_fingerprints,
    overall_headline_metrics,
)
from bt_registry.safety.frozen_boundaries import boundary_table  # noqa: E402
from bt_registry.safety.passive_session import open_passive_session  # noqa: E402
from bt_registry.safety.registry_mode import (  # noqa: E402
    MODE_OFF,
    MODE_PASSIVE,
    set_registry_mode,
)
from bt_registry.safety.writeback_characterization import (  # noqa: E402
    writeback_characterization,
)

PYTHON = sys.executable
PHASE33 = _CORAL / "btrace_outputs" / "baselines" / "phase33_corrected_benchmark_fidelity"


def _snapshot(paths: List[Path]) -> Dict[Path, tuple]:
    out: Dict[Path, tuple] = {}
    for path in paths:
        if path.exists():
            st = path.stat()
            out[path] = (st.st_mtime_ns, st.st_size if path.is_file() else None)
    return out


def _assert_untouched(before: Dict[Path, tuple]) -> None:
    for path, stamp in before.items():
        if not path.exists():
            raise SystemExit(f"protected path disappeared: {path}")
        now = (path.stat().st_mtime_ns, path.stat().st_size if path.is_file() else None)
        if now != stamp:
            raise SystemExit(f"protected path was modified: {path}")


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")


def _run_corrected_benchmark(out_dir: Path, *, mode: str) -> None:
    env = os.environ.copy()
    env["BTRACE_REGISTRY_MODE"] = mode
    env["PYTHONPATH"] = os.pathsep.join([str(_CORAL), env.get("PYTHONPATH", "")])
    cmd = [
        PYTHON,
        str(_CORAL / "btrace" / "integrations" / "scripts" / "evaluate_same_benchmark_to_dir.py"),
        "--out-dir",
        str(out_dir),
        "--predicate-removal-fidelity",
        "corrected",
        "--skip-fault-suite",
    ]
    print("+", " ".join(cmd), f"[BTRACE_REGISTRY_MODE={mode}]", flush=True)
    subprocess.check_call(cmd, cwd=str(_REPO), env=env)


def _expect_8_12(overall_path: Path) -> Dict[str, Any]:
    metrics = overall_headline_metrics(overall_path)
    if metrics.get("combined_v2") != "8/12":
        raise SystemExit(
            f"expected combined v2=8/12 at {overall_path}, got {metrics.get('combined_v2')}"
        )
    return metrics


def _report_md(report: Mapping[str, Any]) -> str:
    idn = report.get("off_vs_passive_identity") or {}
    lines = [
        "# Registry R0 Safety Baseline",
        "",
        f"generated_at_utc: {report.get('generated_at_utc')}",
        f"verdict: **{report.get('verdict')}**",
        "",
        "## OFF vs PASSIVE",
        "",
        f"- OFF combined v2: {(report.get('modes') or {}).get('OFF', {}).get('combined_v2')}",
        f"- PASSIVE combined v2: {(report.get('modes') or {}).get('PASSIVE', {}).get('combined_v2')}",
        f"- scenario identity identical: {idn.get('identical')}",
        f"- n_identical/n_scenarios: {idn.get('n_identical')}/{idn.get('n_scenarios')}",
        "",
        "## Policy",
        "",
        "PASSIVE may load Registry cards but must not influence causal diagnosis.",
        "Forbidden fields: success_rate, node_signature, stored root_cause,",
        "reference trees, benchmark labels/repairs.",
        "",
    ]
    return "\n".join(lines) + "\n"


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out-dir",
        default=str(
            _CORAL / "btrace_outputs" / "baselines" / "registry_r0_safety_baseline"
        ),
        help="NEW R0 output root (must not be a protected frozen path)",
    )
    parser.add_argument(
        "--skip-rerun",
        action="store_true",
        help="Reuse existing off/ and passive/ artifact trees if present",
    )
    args = parser.parse_args(argv)

    try:
        out_root = validate_new_benchmark_out_dir(args.out_dir)
    except ProtectedOutputError as exc:
        raise SystemExit(str(exc)) from exc

    protected = protected_paths_for_snapshot()
    before = _snapshot(protected)
    out_root.mkdir(parents=True, exist_ok=True)

    off_dir = out_root / "off"
    passive_dir = out_root / "passive"

    with open_passive_session(plant_poison_card=True) as passive:
        poison = passive.causal_poison_payload()
        _write_json(out_root / "passive_poison_payload.json", poison)
        _write_json(
            out_root / "passive_safe_reporting_view.json",
            passive.safe_reporting_view(),
        )

        if not args.skip_rerun or not (
            off_dir / "overall_same_benchmark_summary.json"
        ).is_file():
            set_registry_mode(MODE_OFF)
            _run_corrected_benchmark(off_dir, mode="OFF")

        if not args.skip_rerun or not (
            passive_dir / "overall_same_benchmark_summary.json"
        ).is_file():
            set_registry_mode(MODE_PASSIVE)
            _run_corrected_benchmark(passive_dir, mode="PASSIVE")

    off_metrics = _expect_8_12(off_dir / "overall_same_benchmark_summary.json")
    passive_metrics = _expect_8_12(passive_dir / "overall_same_benchmark_summary.json")

    off_fp = harvest_benchmark_fingerprints(off_dir)
    passive_fp = harvest_benchmark_fingerprints(passive_dir)
    identity = compare_fingerprints(off_fp, passive_fp)

    phase33_identity = None
    if (PHASE33 / "overall_same_benchmark_summary.json").is_file():
        phase33_fp = harvest_benchmark_fingerprints(PHASE33)
        phase33_identity = compare_fingerprints(off_fp, phase33_fp)

    report = {
        "phase": "REGISTRY_R0",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "out_root": str(out_root),
        "authoritative_phase33": str(PHASE33),
        "modes": {
            "OFF": off_metrics,
            "PASSIVE": passive_metrics,
        },
        "off_vs_passive_identity": identity,
        "off_vs_phase33_identity": phase33_identity,
        "expected": {
            "correct": 8,
            "wrong": 0,
            "unknown": 4,
            "combined_v2": "8/12",
        },
        "module_boundaries": boundary_table(),
        "writeback_characterization": writeback_characterization(),
        "verdict": (
            "SAFE_BASELINE_ESTABLISHED"
            if identity.get("identical")
            and off_metrics.get("combined_v2") == "8/12"
            and passive_metrics.get("combined_v2") == "8/12"
            else "BASELINE_FAILED"
        ),
    }
    _write_json(out_root / "R0_OFF_VS_PASSIVE_IDENTITY.json", identity)
    _write_json(out_root / "R0_FINGERPRINTS_OFF.json", off_fp)
    _write_json(out_root / "R0_FINGERPRINTS_PASSIVE.json", passive_fp)
    _write_json(out_root / "R0_REPORT.json", report)
    (out_root / "R0_REPORT.md").write_text(_report_md(report), encoding="utf-8")

    _assert_untouched(before)
    print(f"R0 verdict: {report['verdict']}", flush=True)
    if report["verdict"] != "SAFE_BASELINE_ESTABLISHED":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
