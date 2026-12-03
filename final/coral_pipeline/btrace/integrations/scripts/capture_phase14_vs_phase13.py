#!/usr/bin/env python3
"""Capture Phase-14 scratch reruns and Phase-14 vs Phase-13 causal identity."""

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

from btrace.integrations.evaluation.phase5_compare import harvest_phase5  # noqa: E402
from btrace.integrations.evaluation.phase13_compare import PHASE13_VS_PHASE12_JSON  # noqa: E402
from btrace.integrations.evaluation.phase14_compare import write_phase14_vs_phase13  # noqa: E402
from btrace.integrations.kios.counterfactual_executor import make_kios_replay_context  # noqa: E402
from btrace.integrations.kios.pipeline import run_btrace_on_kios_trace  # noqa: E402
from btrace.integrations.kios.symbolic_runner import run_kios_skeleton  # noqa: E402
from experiments.kios_repair.catalogue import load_catalogue, materialize  # noqa: E402
from experiments.kios_repair.faults import apply_world_overlays, runner_kwargs  # noqa: E402

PYTHON = sys.executable

PROTECTED = [
    _CORAL / "btrace_outputs" / "kios" / "tier2",
    _CORAL / "btrace_outputs" / "kios" / "fault_suite",
    _CORAL / "btrace_outputs" / "kios" / "repair_stress",
    _CORAL / "btrace_outputs" / "baselines" / "phase5_vs_phase4.json",
    _CORAL / "btrace_outputs" / "baselines" / "phase5_vs_phase4.md",
    _CORAL / "btrace_outputs" / "baselines" / "phase6_vs_phase5.json",
    _CORAL / "btrace_outputs" / "baselines" / "phase6_vs_phase5.md",
    _CORAL / "btrace_outputs" / "baselines" / "phase7_vs_phase6.json",
    _CORAL / "btrace_outputs" / "baselines" / "phase7_vs_phase6.md",
    _CORAL / "btrace_outputs" / "baselines" / "phase8_vs_phase7.json",
    _CORAL / "btrace_outputs" / "baselines" / "phase8_vs_phase7.md",
    _CORAL / "btrace_outputs" / "baselines" / "phase9_vs_phase8.json",
    _CORAL / "btrace_outputs" / "baselines" / "phase9_vs_phase8.md",
    _CORAL / "btrace_outputs" / "baselines" / "phase10_vs_phase9.json",
    _CORAL / "btrace_outputs" / "baselines" / "phase10_vs_phase9.md",
    _CORAL / "btrace_outputs" / "baselines" / "phase11_vs_phase10.json",
    _CORAL / "btrace_outputs" / "baselines" / "phase11_vs_phase10.md",
    _CORAL / "btrace_outputs" / "baselines" / "phase12_vs_phase11.json",
    _CORAL / "btrace_outputs" / "baselines" / "phase12_vs_phase11.md",
    _CORAL / "btrace_outputs" / "baselines" / "phase13_vs_phase12.json",
    _CORAL / "btrace_outputs" / "baselines" / "phase13_vs_phase12.md",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase6_tier2",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase6_fault_suite",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase6_phase6",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase7_tier2",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase7_fault_suite",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase7_phase6",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase8_tier2",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase8_fault_suite",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase8_phase6",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase9_tier2",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase9_fault_suite",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase9_phase6",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase10_tier2",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase10_fault_suite",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase10_phase6",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase11_tier2",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase11_fault_suite",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase11_phase6",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase12_tier2",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase12_fault_suite",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase12_phase6",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase13_tier2",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase13_fault_suite",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase13_phase6",
]

SCRATCH_TIER2 = _CORAL / "btrace_outputs" / "baselines" / "scratch_phase14_tier2"
SCRATCH_FAULT = _CORAL / "btrace_outputs" / "baselines" / "scratch_phase14_fault_suite"
SCRATCH_PHASE6 = _CORAL / "btrace_outputs" / "baselines" / "scratch_phase14_phase6"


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


def run_repair_catalogue_btrace(out_dir: Path) -> Dict[str, Any]:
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
        replay_ctx = make_kios_replay_context(
            skeleton=tree,
            world=world_for_run,
            fault_kwargs=kwargs,
            loop_max=40,
            exclude_node_types=["target"],
            original_tick_records=run.tick_records,
            original_mission_outcome="FAILURE" if run.result != "success" else "SUCCESS",
            replay_structural_controls=scenario.id == "block_screw",
            extra_metadata={
                "scenario_id": scenario.id,
                "inferred_not_planted_restore": True,
            },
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
            replay_context=replay_ctx,
        )
        diagnosis = {}
        step16 = out_dir / scenario.id / "step16_final_causal_diagnosis.json"
        if step16.is_file():
            diagnosis = json.loads(step16.read_text(encoding="utf-8"))
        rows.append(
            {
                "scenario": scenario.id,
                "kios_result": run.result,
                "btrace_root_cause": (artifacts.root_cause or {}).get("node_name"),
                "primary_root_cause_v2": diagnosis.get("primary_root_cause_v2"),
                "primary_root_cause_v2_display": diagnosis.get("primary_root_cause_v2_display"),
            }
        )
        print(
            f"[phase14] {scenario.id}: legacy_rc={(artifacts.root_cause or {}).get('node_name')!r} "
            f"v2={diagnosis.get('primary_root_cause_v2_display') or diagnosis.get('primary_root_cause_v2')!r}"
        )
    payload = {"generated_at_utc": datetime.now(timezone.utc).isoformat(), "scenarios": rows}
    text = json.dumps(payload, indent=2, default=str) + "\n"
    (out_dir / "phase6_btrace_runs.json").write_text(text, encoding="utf-8")
    return payload


def main() -> int:
    if not PHASE13_VS_PHASE12_JSON.is_file():
        raise SystemExit(f"missing Phase-13 comparison: {PHASE13_VS_PHASE12_JSON}")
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
    _run([PYTHON, str(_CORAL / "run_kios_fault_suite.py"), "--out-dir", str(SCRATCH_FAULT)])
    run_repair_catalogue_btrace(SCRATCH_PHASE6)
    harvest = harvest_phase5(
        tier2_dir=SCRATCH_TIER2,
        fault_suite_dir=SCRATCH_FAULT,
        phase6_dir=SCRATCH_PHASE6,
    )
    payload = write_phase14_vs_phase13(harvest)
    _assert_historical_untouched(before)
    print(f"wrote {_CORAL / 'btrace_outputs' / 'baselines' / 'phase14_vs_phase13.json'}")
    print(f"wrote {_CORAL / 'btrace_outputs' / 'baselines' / 'phase14_vs_phase13.md'}")
    return 0 if payload.get("identical") else 2


if __name__ == "__main__":
    raise SystemExit(main())
