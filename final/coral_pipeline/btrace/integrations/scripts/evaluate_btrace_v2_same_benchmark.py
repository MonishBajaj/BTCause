#!/usr/bin/env python3
"""Evaluation only: rerun original Tier-2 + Phase-6 under BTRACE-v2; compare to frozen v1/tip.

Does not modify BTRACE algorithms or overwrite historical kios/* / Phase 0–14 baselines.
"""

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

from btrace.integrations.evaluation.same_benchmark_v2 import (  # noqa: E402
    OUT_ROOT,
    PHASE6_SCENARIOS,
    TIER2_FAULTS,
    build_suite_comparison,
    build_supplementary_targets,
    format_suite_md,
)
from btrace.integrations.evaluation.v1_baseline import BASELINE_JSON, _load_json  # noqa: E402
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
    BASELINE_JSON,
    _CORAL / "btrace_outputs" / "baselines" / "btrace_v1_baseline.md",
    _CORAL / "btrace_outputs" / "baselines" / "phase14_vs_phase13.json",
    _CORAL / "btrace_outputs" / "baselines" / "phase14_vs_phase13.md",
    _CORAL / "btrace_outputs" / "baselines" / "phase13_vs_phase12.json",
    _CORAL / "btrace_outputs" / "baselines" / "phase13_vs_phase12.md",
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
            extra_metadata={"scenario_id": scenario.id, "eval_only": True},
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
            f"[eval-v2] phase6 {scenario.id}: "
            f"v2={diagnosis.get('primary_root_cause_v2_display') or diagnosis.get('primary_root_cause_v2')!r}"
        )
    payload = {"generated_at_utc": datetime.now(timezone.utc).isoformat(), "scenarios": rows}
    (out_dir / "phase6_v2_runs.json").write_text(
        json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8"
    )
    return payload


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")


def _overall_md(overall: Mapping[str, Any]) -> str:
    t2 = overall["tier2"]["metrics"]
    p6 = overall["phase6"]["metrics"]
    comb = overall["combined"]
    lines = [
        "# Same-benchmark evaluation: BTRACE-v1 vs Tip vs BTRACE-v2",
        "",
        f"generated_at_utc: {overall.get('generated_at_utc')}",
        "",
        "## Headline",
        "",
        "Same original Tier-2 benchmark:",
        f"BTRACE-v1 = {t2.get('btrace_v1_match')}",
        f"Tip = {t2.get('tip_match')}",
        f"BTRACE-v2 = {t2.get('btrace_v2_match')}",
        "",
        "Same original Phase-6 benchmark:",
        f"BTRACE-v1 = {p6.get('btrace_v1_match')}",
        f"Tip = {p6.get('tip_match')}",
        f"BTRACE-v2 = {p6.get('btrace_v2_match')}",
        "",
        "## Combined (compatible exact/canonical matching)",
        "",
        "```",
        "Benchmark          BTRACE-v1     Tip       BTRACE-v2",
        "-----------------------------------------------------",
        f"Tier-2             {t2.get('btrace_v1_match'):<12} {t2.get('tip_match'):<9} {t2.get('btrace_v2_match')}",
        f"Phase-6            {p6.get('btrace_v1_match'):<12} {p6.get('tip_match'):<9} {p6.get('btrace_v2_match')}",
        "-----------------------------------------------------",
        f"Combined           {comb['v1']:<12} {comb['tip']:<9} {comb['v2']}",
        "```",
        "",
        f"- legacy_correct_v2_wrong (Tier-2+Phase-6): {overall['regressions']['legacy_correct_v2_wrong']}",
        f"- tip_correct_v2_wrong (Tier-2+Phase-6): {overall['regressions']['tip_correct_v2_wrong']}",
        "",
        str(overall.get("note") or ""),
        "",
        "## Historical protection",
        "",
        "Confirmed: frozen `btrace_v1_baseline.json` and `kios/{tier2,fault_suite,repair_stress}` untouched.",
        "",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    if not BASELINE_JSON.is_file():
        raise SystemExit(f"missing frozen baseline: {BASELINE_JSON}")
    before = _snapshot(PROTECTED)
    OUT_ROOT.mkdir(parents=True, exist_ok=True)

    # Fresh Tier-2 under BTRACE-v2 (targets excluded via run_tier2)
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

    # Supplementary targets-included fault suite (not in headline)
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

    # Verify tip frozen values exist for all Tier-2 faults
    tip_check = {r["scenario"]: r.get("tip_root_cause") for r in tier2_frozen if r.get("scenario") in TIER2_FAULTS}
    if len(tip_check) != len(TIER2_FAULTS):
        raise SystemExit(f"frozen tip incomplete: {tip_check.keys()}")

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

    # Harvest compact v2 json dumps
    tier2_v2_rows = []
    for name in TIER2_FAULTS:
        diag_path = TIER2_OUT / name / "btrace" / "step16_final_causal_diagnosis.json"
        if not diag_path.is_file():
            diag_path = TIER2_OUT / name / "step16_final_causal_diagnosis.json"
        diag = _load_json(diag_path) if diag_path.is_file() else {}
        tier2_v2_rows.append(
            {
                "scenario": name,
                "primary_root_cause_v2": diag.get("primary_root_cause_v2"),
                "primary_root_cause_v2_display": diag.get("primary_root_cause_v2_display"),
                "cause_type": diag.get("cause_type"),
                "validation_class": diag.get("validation_class"),
                "source": str(diag_path) if diag_path.is_file() else None,
            }
        )
    phase6_v2_rows = []
    for name in PHASE6_SCENARIOS:
        diag_path = PHASE6_OUT / name / "step16_final_causal_diagnosis.json"
        diag = _load_json(diag_path) if diag_path.is_file() else {}
        phase6_v2_rows.append(
            {
                "scenario": name,
                "primary_root_cause_v2": diag.get("primary_root_cause_v2"),
                "primary_root_cause_v2_display": diag.get("primary_root_cause_v2_display"),
                "cause_type": diag.get("cause_type"),
                "validation_class": diag.get("validation_class"),
                "source": str(diag_path) if diag_path.is_file() else None,
            }
        )

    _write_json(OUT_ROOT / "tier2_v2.json", {"rows": tier2_v2_rows})
    _write_json(OUT_ROOT / "phase6_v2.json", {"rows": phase6_v2_rows})
    _write_json(OUT_ROOT / "tier2_v1_tip_v2_comparison.json", tier2_cmp)
    (OUT_ROOT / "tier2_v1_tip_v2_comparison.md").write_text(format_suite_md(tier2_cmp), encoding="utf-8")
    _write_json(OUT_ROOT / "phase6_v1_tip_v2_comparison.json", phase6_cmp)
    (OUT_ROOT / "phase6_v1_tip_v2_comparison.md").write_text(format_suite_md(phase6_cmp), encoding="utf-8")
    _write_json(OUT_ROOT / "fault_suite_targets_supplementary.json", supplementary)

    t2m = tier2_cmp["metrics"]
    p6m = phase6_cmp["metrics"]
    v1_n = int(str(t2m["btrace_v1_match"]).split("/")[0]) + int(str(p6m["btrace_v1_match"]).split("/")[0])
    tip_n = int(str(t2m["tip_match"]).split("/")[0]) + int(str(p6m["tip_match"]).split("/")[0])
    v2_n = int(str(t2m["btrace_v2_match"]).split("/")[0]) + int(str(p6m["btrace_v2_match"]).split("/")[0])
    overall = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "policy": "evaluation_only_same_frozen_benchmark",
        "do_not_overwrite": [
            "kios/tier2",
            "kios/fault_suite",
            "kios/repair_stress",
            "btrace_v1_baseline.json",
        ],
        "headline": {
            "tier2": {
                "btrace_v1": t2m["btrace_v1_match"],
                "tip": t2m["tip_match"],
                "btrace_v2": t2m["btrace_v2_match"],
                "btrace_v2_family": t2m["btrace_v2_family_match"],
            },
            "phase6": {
                "btrace_v1": p6m["btrace_v1_match"],
                "tip": p6m["tip_match"],
                "btrace_v2": p6m["btrace_v2_match"],
                "btrace_v2_family": p6m["btrace_v2_family_match"],
            },
        },
        "combined": {
            "v1": f"{v1_n}/12",
            "tip": f"{tip_n}/12",
            "v2": f"{v2_n}/12",
            "note": "Exact/canonical matching compatible across suites via shared rule book.",
        },
        "regressions": {
            "legacy_correct_v2_wrong": t2m["legacy_correct_v2_wrong"] + p6m["legacy_correct_v2_wrong"],
            "tip_correct_v2_wrong": t2m["tip_correct_v2_wrong"] + p6m["tip_correct_v2_wrong"],
        },
        "tier2": tier2_cmp,
        "phase6": phase6_cmp,
        "supplementary_targets_included": supplementary,
        "note": (
            "Tip values are taken from frozen btrace_v1_baseline.json (not recomputed). "
            "BTRACE-v2 uses primary_root_cause_v2 only; MissionExplanation.root_cause ignored. "
            "No BTRACE algorithm changes in this evaluation."
        ),
    }
    _write_json(OUT_ROOT / "overall_same_benchmark_summary.json", overall)
    (OUT_ROOT / "overall_same_benchmark_summary.md").write_text(_overall_md(overall), encoding="utf-8")

    _assert_untouched(before)
    print(f"wrote {OUT_ROOT / 'overall_same_benchmark_summary.md'}")
    print(
        f"HEADLINE Tier-2: v1={t2m['btrace_v1_match']} tip={t2m['tip_match']} v2={t2m['btrace_v2_match']}"
    )
    print(
        f"HEADLINE Phase-6: v1={p6m['btrace_v1_match']} tip={p6m['tip_match']} v2={p6m['btrace_v2_match']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
