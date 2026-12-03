#!/usr/bin/env python3
"""Prompt-4/Phase-23 frozen same-benchmark rerun → btrace_outputs/baselines/phase23_replace_behavior_same_benchmark/.

Does not overwrite btrace_v2_same_benchmark/ or historical kios/* baselines.
"""

from __future__ import annotations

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
_KIOS = _REPO / "kios-main" / "kios_bt_planning"
if _KIOS.is_dir() and str(_KIOS) not in sys.path:
    sys.path.insert(0, str(_KIOS))
os.environ.setdefault("KIOS_DATA_DIR", str(_REPO / "kios-main" / "data"))

from btrace.integrations.evaluation.same_benchmark_v2 import (  # noqa: E402
    PHASE6_SCENARIOS,
    TIER2_FAULTS,
    build_suite_comparison,
    build_supplementary_targets,
    format_suite_md,
)
from btrace.integrations.evaluation.v1_baseline import BASELINE_JSON, _load_json  # noqa: E402
from btrace.integrations.evaluation.benchmark_output_safety import validate_new_benchmark_out_dir  # noqa: E402
from btrace.integrations.kios.counterfactual_executor import make_kios_replay_context  # noqa: E402
from btrace.integrations.kios.pipeline import run_btrace_on_kios_trace  # noqa: E402
from btrace.integrations.kios.symbolic_runner import run_kios_skeleton  # noqa: E402
from experiments.kios_repair.catalogue import load_catalogue, materialize  # noqa: E402
from experiments.kios_repair.faults import apply_world_overlays, runner_kwargs  # noqa: E402

PYTHON = sys.executable

OUT_ROOT = _CORAL / "btrace_outputs" / "baselines" / "phase23_replace_behavior_same_benchmark"
SAME_BENCHMARK_V2 = _CORAL / "btrace_outputs" / "baselines" / "btrace_v2_same_benchmark"

PROTECTED = [
    _CORAL / "btrace_outputs" / "kios" / "tier2",
    _CORAL / "btrace_outputs" / "kios" / "fault_suite",
    _CORAL / "btrace_outputs" / "kios" / "repair_stress",
    BASELINE_JSON,
    SAME_BENCHMARK_V2,
    _CORAL / "btrace_outputs" / "baselines" / "phase15_causal_coverage",
    _CORAL / "btrace_outputs" / "baselines" / "phase16_same_benchmark",
    _CORAL / "btrace_outputs" / "baselines" / "phase22_behavior_role_semantics_same_benchmark",
]

TIER2_OUT = OUT_ROOT / "tier2"
PHASE6_OUT = OUT_ROOT / "phase6"
FAULT_SUPP_OUT = OUT_ROOT / "fault_suite_targets_included_supplementary"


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


def _run(cmd: List[str]) -> None:
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join([str(_CORAL), str(_KIOS), env.get("PYTHONPATH", "")])
    print("+", " ".join(cmd), flush=True)
    subprocess.check_call(cmd, cwd=str(_REPO), env=env)


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")


def run_phase6(out_dir: Path) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows: List[Dict[str, Any]] = []
    wanted = set(PHASE6_SCENARIOS)
    for scenario in load_catalogue():
        if scenario.id not in wanted:
            continue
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
            replay_structural_controls=False,
            extra_metadata={"scenario_id": scenario.id, "phase23": True},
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
        step16 = out_dir / scenario.id / "step16_final_causal_diagnosis.json"
        diagnosis = _load_json(step16) if step16.is_file() else {}
        rows.append(
            {
                "scenario": scenario.id,
                "kios_result": run.result,
                "legacy_root_cause": (artifacts.root_cause or {}).get("node_name"),
                "primary_root_cause_v2": diagnosis.get("primary_root_cause_v2"),
                "primary_root_cause_v2_display": diagnosis.get("primary_root_cause_v2_display"),
            }
        )
        print(
            f"[phase23] phase6 {scenario.id}: "
            f"v2={diagnosis.get('primary_root_cause_v2_display') or diagnosis.get('primary_root_cause_v2')!r}"
        )
    payload = {"generated_at_utc": datetime.now(timezone.utc).isoformat(), "scenarios": rows}
    (out_dir / "phase6_v2_runs.json").write_text(
        json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8"
    )
    return payload


def _overall_md(overall: Mapping[str, Any]) -> str:
    t2 = overall["tier2"]["metrics"]
    p6 = overall["phase6"]["metrics"]
    comb = overall["combined"]
    lines = [
        "# Prompt-4/Phase-23 same-benchmark: BTRACE-v1 vs Tip vs Phase14 vs Phase23",
        "",
        f"generated_at_utc: {overall.get('generated_at_utc')}",
        "",
        "## Headline",
        "",
        "```",
        "Benchmark          BTRACE-v1     Tip       Phase14    Phase23",
        "---------------------------------------------------------------",
        f"Tier-2             {t2.get('btrace_v1_match'):<12} {t2.get('tip_match'):<9} "
        f"{overall['phase14_headline']['tier2']:<10} {t2.get('btrace_v2_match')}",
        f"Phase-6            {p6.get('btrace_v1_match'):<12} {p6.get('tip_match'):<9} "
        f"{overall['phase14_headline']['phase6']:<10} {p6.get('btrace_v2_match')}",
        "---------------------------------------------------------------",
        f"Combined           {comb['v1']:<12} {comb['tip']:<9} "
        f"{overall['phase14_headline']['combined']:<10} {comb['v2']}",
        "```",
        "",
        "Prompt-4/Phase-23 output root: `btrace_outputs/baselines/phase23_replace_behavior_same_benchmark/`",
        "Frozen Phase-14 reference: `btrace_v2_same_benchmark/` (untouched).",
        "",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    if not BASELINE_JSON.is_file():
        raise SystemExit(f"missing frozen baseline: {BASELINE_JSON}")
    validate_new_benchmark_out_dir(OUT_ROOT)
    before = _snapshot(PROTECTED)
    OUT_ROOT.mkdir(parents=True, exist_ok=True)

    _run(
        [
            PYTHON,
            str(_CORAL / "experiments" / "kios_repair" / "run_tier2.py"),
            "--all",
            "--skip-llm",
            "--out-dir",
            str(TIER2_OUT),
        ]
    )
    run_phase6(PHASE6_OUT)
    _run(
        [
            PYTHON,
            str(_CORAL / "run_kios_fault_suite.py"),
            "--out-dir",
            str(FAULT_SUPP_OUT),
        ]
    )

    frozen = _load_json(BASELINE_JSON)
    suites = frozen.get("suites") or {}
    tier2_frozen = (suites.get("tier2") or {}).get("rows") or []
    phase6_frozen = (suites.get("phase6") or {}).get("rows") or []
    fault_frozen = (suites.get("kios_fault_suite") or {}).get("rows") or []

    tier2_cmp = build_suite_comparison(
        suite_name="Tier-2 (targets_excluded=true)",
        scenarios=TIER2_FAULTS,
        frozen_rows=tier2_frozen,
        v2_root=TIER2_OUT,
        targets_excluded=True,
    )
    phase6_cmp = build_suite_comparison(
        suite_name="Phase-6 structural mutations",
        scenarios=PHASE6_SCENARIOS,
        frozen_rows=phase6_frozen,
        v2_root=PHASE6_OUT,
        targets_excluded=True,
    )
    supplementary = build_supplementary_targets(
        frozen_fault_rows=fault_frozen,
        v2_root=FAULT_SUPP_OUT,
    )

    t2m = tier2_cmp["metrics"]
    p6m = phase6_cmp["metrics"]
    v1_n = int(str(t2m["btrace_v1_match"]).split("/")[0]) + int(str(p6m["btrace_v1_match"]).split("/")[0])
    tip_n = int(str(t2m["tip_match"]).split("/")[0]) + int(str(p6m["tip_match"]).split("/")[0])
    v2_n = int(str(t2m["btrace_v2_match"]).split("/")[0]) + int(str(p6m["btrace_v2_match"]).split("/")[0])

    overall = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "policy": "phase23_counterfactual_escalation_same_frozen_benchmark",
        "phase14_headline": {"tier2": "2/7", "phase6": "2/5", "combined": "4/12"},
        "headline": {
            "tier2": {
                "btrace_v1": t2m["btrace_v1_match"],
                "tip": t2m["tip_match"],
                "phase14": "2/7",
                "phase23": t2m["btrace_v2_match"],
            },
            "phase6": {
                "btrace_v1": p6m["btrace_v1_match"],
                "tip": p6m["tip_match"],
                "phase14": "2/5",
                "phase23": p6m["btrace_v2_match"],
            },
        },
        "combined": {
            "v1": f"{v1_n}/12",
            "tip": f"{tip_n}/12",
            "phase14": "4/12",
            "v2": f"{v2_n}/12",
        },
        "tier2": tier2_cmp,
        "phase6": phase6_cmp,
        "supplementary_targets_included": supplementary,
    }
    _write_json(OUT_ROOT / "tier2_v1_tip_v2_comparison.json", tier2_cmp)
    (OUT_ROOT / "tier2_v1_tip_v2_comparison.md").write_text(format_suite_md(tier2_cmp), encoding="utf-8")
    _write_json(OUT_ROOT / "phase6_v1_tip_v2_comparison.json", phase6_cmp)
    (OUT_ROOT / "phase6_v1_tip_v2_comparison.md").write_text(format_suite_md(phase6_cmp), encoding="utf-8")
    _write_json(OUT_ROOT / "overall_same_benchmark_summary.json", overall)
    (OUT_ROOT / "overall_same_benchmark_summary.md").write_text(_overall_md(overall), encoding="utf-8")

    _assert_untouched(before)
    print(f"wrote {OUT_ROOT / 'overall_same_benchmark_summary.md'}")
    print(
        f"HEADLINE Tier-2: v1={t2m['btrace_v1_match']} tip={t2m['tip_match']} "
        f"p14=2/7 p16={t2m['btrace_v2_match']}"
    )
    print(
        f"HEADLINE Phase-6: v1={p6m['btrace_v1_match']} tip={p6m['tip_match']} "
        f"p14=2/5 p16={p6m['btrace_v2_match']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
