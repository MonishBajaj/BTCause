#!/usr/bin/env python3
"""Same-benchmark evaluation into an explicit NEW output directory.

Requires --out-dir. Refuses protected frozen paths (Phase-16, v1/v2 baselines, kios/*).
Does not modify diagnosis algorithms.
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
_KIOS = _REPO / "kios-main" / "kios_bt_planning"
if _KIOS.is_dir() and str(_KIOS) not in sys.path:
    sys.path.insert(0, str(_KIOS))
os.environ.setdefault("KIOS_DATA_DIR", str(_REPO / "kios-main" / "data"))

from btrace.integrations.evaluation.benchmark_output_safety import (  # noqa: E402
    ProtectedOutputError,
    protected_paths_for_snapshot,
    validate_new_benchmark_out_dir,
)
from btrace.integrations.evaluation.same_benchmark_v2 import (  # noqa: E402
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


def run_phase6(out_dir: Path, *, predicate_removal_fidelity: str = "legacy") -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    rows: List[Dict[str, Any]] = []
    wanted = set(PHASE6_SCENARIOS)
    for scenario in load_catalogue():
        if scenario.id not in wanted:
            continue
        tree, world, _meta, _target = materialize(scenario)
        world_for_run = apply_world_overlays(world, scenario.persistent_faults)
        kwargs = runner_kwargs(scenario.persistent_faults)
        kwargs["predicate_removal_fidelity"] = predicate_removal_fidelity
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
            structure_map=run.structure_map,
            extra_metadata={
                "scenario_id": scenario.id,
                "eval_only": True,
                "predicate_removal_fidelity": predicate_removal_fidelity,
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
            metadata={
                "kios_result": run.result,
                "predicate_removal_fidelity": predicate_removal_fidelity,
            },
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
            f"[eval] phase6 {scenario.id}: "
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
        "# Same-benchmark evaluation (configurable out-dir)",
        "",
        f"generated_at_utc: {overall.get('generated_at_utc')}",
        f"out_root: {overall.get('out_root')}",
        "",
        "## Headline",
        "",
        f"Tier-2: v1={t2.get('btrace_v1_match')} tip={t2.get('tip_match')} v2={t2.get('btrace_v2_match')}",
        f"Phase-6: v1={p6.get('btrace_v1_match')} tip={p6.get('tip_match')} v2={p6.get('btrace_v2_match')}",
        f"Combined: v1={comb['v1']} tip={comb['tip']} v2={comb['v2']}",
        "",
    ]
    return "\n".join(lines) + "\n"


def _maybe_init_passive_registry(out_root: Path) -> None:
    """Registry R0: PASSIVE may load cards; must not feed diagnosis APIs.

    Evaluation-only hook. Does not alter diagnosis algorithms.
    """
    mode = (os.environ.get("BTRACE_REGISTRY_MODE") or "OFF").strip().upper()
    marker = {
        "BTRACE_REGISTRY_MODE": mode,
        "registry_initialized": False,
        "fed_to_diagnosis": False,
    }
    if mode == "PASSIVE":
        from bt_registry.safety.passive_session import open_passive_session
        from bt_registry.safety.forbidden_flows import assert_no_forbidden_causal_payload
        from bt_registry.semantic.api import BehaviorSemanticStore

        with open_passive_session(
            plant_poison_card=True, plant_semantic_poison=True
        ) as session:
            marker["registry_initialized"] = True
            marker["n_cards_loaded"] = len(session.loaded_cards)
            marker["n_semantic_loaded"] = len(session.loaded_semantic_ids)
            marker["semantic_ids"] = list(session.loaded_semantic_ids)
            marker["registry_provider_initialized"] = session.registry_provider_initialized
            marker["registry_provider_queried_by_causal"] = (
                session.registry_provider_queried_by_causal
            )
            marker["provider_mode"] = session.provider_mode
            if session.semantic_dir is not None:
                store = BehaviorSemanticStore(str(session.semantic_dir))
                marker["semantic_inventory"] = store.inventory()
            marker["safe_reporting_view"] = session.safe_reporting_view()
            # Prove poison payload is rejected for causal surfaces.
            try:
                assert_no_forbidden_causal_payload(session.causal_poison_payload())
                marker["poison_rejected"] = False
            except Exception as exc:  # ForbiddenRegistryFlowError
                marker["poison_rejected"] = True
                marker["poison_reject_type"] = type(exc).__name__
            # Explicit: nothing from Registry (plans, semantics, or provider)
            # is passed into run_btrace_on_kios_trace.
            marker["fed_to_diagnosis"] = False
            marker["r3_routing"] = "PROVIDER_BUILT_NOT_ROUTED"
    _write_json(out_root / "registry_r0_mode_marker.json", marker)


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out-dir",
        required=True,
        help="NEW output directory under baselines (must not be a protected frozen path)",
    )
    parser.add_argument(
        "--skip-fault-suite",
        action="store_true",
        help="Skip supplementary fault-suite targets run",
    )
    parser.add_argument(
        "--predicate-removal-fidelity",
        choices=("legacy", "corrected"),
        default="legacy",
        help=(
            "Evaluation-only RemovePredicateFault semantics. "
            "legacy=historical wipe (default, Track A); "
            "corrected=single-predicate removal (Track B)."
        ),
    )
    args = parser.parse_args(argv)

    try:
        out_root = validate_new_benchmark_out_dir(args.out_dir)
    except ProtectedOutputError as exc:
        raise SystemExit(str(exc)) from exc

    if not BASELINE_JSON.is_file():
        raise SystemExit(f"missing frozen baseline: {BASELINE_JSON}")

    protected = protected_paths_for_snapshot()
    before = _snapshot(protected)
    out_root.mkdir(parents=True, exist_ok=True)
    _maybe_init_passive_registry(out_root)
    tier2_out = out_root / "tier2"
    phase6_out = out_root / "phase6"
    fault_supp_out = out_root / "fault_suite_targets_included_supplementary"

    fidelity = args.predicate_removal_fidelity
    _run(
        [
            PYTHON,
            str(_CORAL / "experiments" / "kios_repair" / "run_tier2.py"),
            "--all",
            "--skip-llm",
            "--out-dir",
            str(tier2_out),
            "--predicate-removal-fidelity",
            fidelity,
        ]
    )
    run_phase6(phase6_out, predicate_removal_fidelity=fidelity)
    if not args.skip_fault_suite:
        _run(
            [
                PYTHON,
                str(_CORAL / "run_kios_fault_suite.py"),
                "--out-dir",
                str(fault_supp_out),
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
        v2_root=tier2_out,
        targets_excluded=True,
    )
    phase6_cmp = build_suite_comparison(
        suite_name="Phase-6 structural mutations",
        scenarios=PHASE6_SCENARIOS,
        frozen_rows=phase6_frozen,
        v2_root=phase6_out,
        targets_excluded=True,
    )
    supplementary = None
    if not args.skip_fault_suite:
        supplementary = build_supplementary_targets(
            frozen_fault_rows=fault_frozen,
            v2_root=fault_supp_out,
        )

    t2m = tier2_cmp["metrics"]
    p6m = phase6_cmp["metrics"]
    v1_n = int(str(t2m["btrace_v1_match"]).split("/")[0]) + int(str(p6m["btrace_v1_match"]).split("/")[0])
    tip_n = int(str(t2m["tip_match"]).split("/")[0]) + int(str(p6m["tip_match"]).split("/")[0])
    v2_n = int(str(t2m["btrace_v2_match"]).split("/")[0]) + int(str(p6m["btrace_v2_match"]).split("/")[0])
    overall = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "out_root": str(out_root),
        "policy": "configurable_out_dir_same_frozen_benchmark",
        "predicate_removal_fidelity": fidelity,
        "eval_track": "CORRECTED_FIDELITY" if fidelity == "corrected" else "LEGACY_ORIGINAL",
        "phase16_reference": {"tier2": "4/7", "phase6": "2/5", "combined": "6/12"},
        "combined": {"v1": f"{v1_n}/12", "tip": f"{tip_n}/12", "v2": f"{v2_n}/12"},
        "tier2": tier2_cmp,
        "phase6": phase6_cmp,
        "supplementary_targets_included": supplementary,
    }
    _write_json(out_root / "tier2_v1_tip_v2_comparison.json", tier2_cmp)
    (out_root / "tier2_v1_tip_v2_comparison.md").write_text(format_suite_md(tier2_cmp), encoding="utf-8")
    _write_json(out_root / "phase6_v1_tip_v2_comparison.json", phase6_cmp)
    (out_root / "phase6_v1_tip_v2_comparison.md").write_text(format_suite_md(phase6_cmp), encoding="utf-8")
    _write_json(out_root / "overall_same_benchmark_summary.json", overall)
    (out_root / "overall_same_benchmark_summary.md").write_text(_overall_md(overall), encoding="utf-8")

    _assert_untouched(before)
    print(f"wrote {out_root / 'overall_same_benchmark_summary.md'}")
    print(
        f"HEADLINE Tier-2: v1={t2m['btrace_v1_match']} tip={t2m['tip_match']} v2={t2m['btrace_v2_match']}"
    )
    print(
        f"HEADLINE Phase-6: v1={p6m['btrace_v1_match']} tip={p6m['tip_match']} v2={p6m['btrace_v2_match']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
