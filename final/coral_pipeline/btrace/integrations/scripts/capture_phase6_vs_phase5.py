#!/usr/bin/env python3
"""Capture Phase-6 scratch reruns and Phase-6 vs Phase-5 causal identity."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

_CORAL = Path(__file__).resolve().parents[3]
_REPO = _CORAL.parent
if str(_CORAL) not in sys.path:
    sys.path.insert(0, str(_CORAL))
_KIOS = _REPO / "kios-main" / "kios_bt_planning"
if _KIOS.is_dir() and str(_KIOS) not in sys.path:
    sys.path.insert(0, str(_KIOS))
os.environ.setdefault("KIOS_DATA_DIR", str(_REPO / "kios-main" / "data"))

from btrace.integrations.evaluation.phase5_compare import (  # noqa: E402
    PHASE5_VS_PHASE4_JSON,
    harvest_phase5,
)
from btrace.integrations.evaluation.phase6_compare import write_phase6_vs_phase5  # noqa: E402
from btrace.integrations.kios.pipeline import run_btrace_on_kios_trace  # noqa: E402
from btrace.integrations.kios.symbolic_runner import run_kios_skeleton  # noqa: E402
from experiments.kios_repair.catalogue import load_catalogue, materialize  # noqa: E402
from experiments.kios_repair.faults import apply_world_overlays, runner_kwargs  # noqa: E402

PYTHON = sys.executable

PROTECTED = [
    _CORAL / "btrace_outputs" / "kios" / "tier2",
    _CORAL / "btrace_outputs" / "kios" / "fault_suite",
    _CORAL / "btrace_outputs" / "kios" / "repair_stress",
    _CORAL / "btrace_outputs" / "baselines" / "btrace_v1_baseline.json",
    _CORAL / "btrace_outputs" / "baselines" / "btrace_v1_baseline.md",
    _CORAL / "btrace_outputs" / "baselines" / "phase1_vs_v1.json",
    _CORAL / "btrace_outputs" / "baselines" / "phase1_vs_v1.md",
    _CORAL / "btrace_outputs" / "baselines" / "phase2_vs_v1.json",
    _CORAL / "btrace_outputs" / "baselines" / "phase2_vs_v1.md",
    _CORAL / "btrace_outputs" / "baselines" / "phase2_vs_phase1.json",
    _CORAL / "btrace_outputs" / "baselines" / "phase2_vs_phase1.md",
    _CORAL / "btrace_outputs" / "baselines" / "phase3_vs_v1.json",
    _CORAL / "btrace_outputs" / "baselines" / "phase3_vs_v1.md",
    _CORAL / "btrace_outputs" / "baselines" / "phase3_vs_phase1.json",
    _CORAL / "btrace_outputs" / "baselines" / "phase3_vs_phase1.md",
    _CORAL / "btrace_outputs" / "baselines" / "phase3_vs_phase2.json",
    _CORAL / "btrace_outputs" / "baselines" / "phase3_vs_phase2.md",
    _CORAL / "btrace_outputs" / "baselines" / "phase4_vs_phase3.json",
    _CORAL / "btrace_outputs" / "baselines" / "phase4_vs_phase3.md",
    _CORAL / "btrace_outputs" / "baselines" / "phase5_vs_phase4.json",
    _CORAL / "btrace_outputs" / "baselines" / "phase5_vs_phase4.md",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase1_tier2",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase1_fault_suite",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase1_phase6",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase2_tier2",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase2_fault_suite",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase2_phase6",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase3_tier2",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase3_fault_suite",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase3_phase6",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase4_tier2",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase4_fault_suite",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase4_phase6",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase5_tier2",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase5_fault_suite",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase5_phase6",
]

SCRATCH_TIER2 = _CORAL / "btrace_outputs" / "baselines" / "scratch_phase6_tier2"
SCRATCH_FAULT = _CORAL / "btrace_outputs" / "baselines" / "scratch_phase6_fault_suite"
SCRATCH_PHASE6 = _CORAL / "btrace_outputs" / "baselines" / "scratch_phase6_phase6"


def _assert_historical_untouched(before: Dict[Path, tuple]) -> None:
    for path, stamp in before.items():
        if not path.exists():
            raise SystemExit(f"protected path disappeared: {path}")
        now = (path.stat().st_mtime_ns, path.stat().st_size if path.is_file() else None)
        if now != stamp:
            raise SystemExit(f"protected path was modified: {path}")


def _snapshot(paths: List[Path]) -> Dict[Path, tuple]:
    out: Dict[Path, tuple] = {}
    for path in paths:
        if path.exists():
            st = path.stat()
            out[path] = (st.st_mtime_ns, st.st_size if path.is_file() else None)
    return out


def _run(cmd: List[str]) -> None:
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        [str(_CORAL), str(_KIOS), env.get("PYTHONPATH", "")]
    )
    print("+", " ".join(cmd), flush=True)
    subprocess.check_call(cmd, cwd=str(_REPO), env=env)


def run_phase6_catalogue_btrace(out_dir: Path) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows: List[Dict[str, Any]] = []
    for scenario in load_catalogue():
        tree, world, _meta, _target = materialize(scenario)
        world_for_run = apply_world_overlays(world, scenario.persistent_faults)
        kwargs = runner_kwargs(scenario.persistent_faults)
        run = run_kios_skeleton(
            tree,
            world_for_run,
            loop_max=40,
            exclude_node_types=["target"],
            **kwargs,
        )
        artifacts = run_btrace_on_kios_trace(
            tick_records=run.tick_records,
            structure_map=run.structure_map,
            out_dir=out_dir / scenario.id,
            scenario_name=scenario.id,
            expected_root_cause=scenario.ground_truth_node,
            openai_api_key=None,
            write_matrix=False,
            runtime_result=run.result,
            metadata={"kios_result": run.result},
        )
        tip = (run.final_node or {}).get("name")
        btrace_name = (artifacts.root_cause or {}).get("node_name")
        rows.append(
            {
                "scenario": scenario.id,
                "kios_result": run.result,
                "tick_count": run.tick_count,
                "tip_root_cause": tip,
                "btrace_root_cause": btrace_name,
                "mission_outcome": artifacts.mission_outcome,
                "expected_root_cause": scenario.ground_truth_node,
            }
        )
        print(f"[phase6-cat] {scenario.id}: kios={run.result} rc={btrace_name!r}")
    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "scenarios": rows,
    }
    (out_dir / "phase6_btrace_runs.json").write_text(
        json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8"
    )
    return payload


def main() -> int:
    if not PHASE5_VS_PHASE4_JSON.is_file():
        raise SystemExit(f"missing Phase-5 comparison: {PHASE5_VS_PHASE4_JSON}")
    before = _snapshot(PROTECTED)
    _run(
        [
            PYTHON,
            str(_CORAL / "experiments" / "kios_repair" / "run_tier2.py"),
            "--all",
            "--skip-llm",
            "--out-dir",
            str(SCRATCH_TIER2),
        ]
    )
    _run(
        [
            PYTHON,
            str(_CORAL / "run_kios_fault_suite.py"),
            "--out-dir",
            str(SCRATCH_FAULT),
        ]
    )
    run_phase6_catalogue_btrace(SCRATCH_PHASE6)
    harvest = harvest_phase5(
        tier2_dir=SCRATCH_TIER2,
        fault_suite_dir=SCRATCH_FAULT,
        phase6_dir=SCRATCH_PHASE6,
    )
    payload = write_phase6_vs_phase5(harvest)
    _assert_historical_untouched(before)
    print(f"wrote {_CORAL / 'btrace_outputs' / 'baselines' / 'phase6_vs_phase5.json'}")
    print(f"wrote {_CORAL / 'btrace_outputs' / 'baselines' / 'phase6_vs_phase5.md'}")
    return 0 if payload.get("identical") else 2


if __name__ == "__main__":
    raise SystemExit(main())
