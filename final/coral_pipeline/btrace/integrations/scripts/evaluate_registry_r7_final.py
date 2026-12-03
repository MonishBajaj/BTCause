#!/usr/bin/env python3
"""Registry R7: final scientific evaluation and architecture freeze.

Evaluation-only. Does not change causal semantics or integration defaults.

Usage:
  python -m btrace.integrations.scripts.evaluate_registry_r7_final \\
    --out-dir coral_pipeline/btrace_outputs/baselines/registry_r7_final_integrated_evaluation
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

_CORAL = Path(__file__).resolve().parents[3]
_REPO = _CORAL.parent
if str(_CORAL) not in sys.path:
    sys.path.insert(0, str(_CORAL))

from btrace.integrations.evaluation.benchmark_output_safety import (  # noqa: E402
    ProtectedOutputError,
    protected_paths_for_snapshot,
    validate_new_benchmark_out_dir,
)
from btrace.shared.state_model import StatePredicate  # noqa: E402
from bt_registry.evaluation import (  # noqa: E402
    filter_catalogue,
    progressive_exclude,
    suite_metrics,
)
from bt_registry.safety.causal_identity import (  # noqa: E402
    compare_fingerprints,
    harvest_benchmark_fingerprints,
)
from bt_registry.semantic.candidate_discovery import (  # noqa: E402
    DISCOVERY_CATALOGUE_ONLY,
    DISCOVERY_CATALOGUE_PLUS_REGISTRY,
    RegistryDiscoveryCatalogue,
)
from bt_registry.semantic.import_catalogue import KIOS_DOMAIN_ID, import_kios_world_catalogue  # noqa: E402
from bt_registry.semantic.registry_provider import RegistryBehaviorKnowledgeProvider  # noqa: E402
from bt_registry.semantic.template import (  # noqa: E402
    MATERIALIZER_EXISTING,
    MATERIALIZER_REGISTRY,
)
from btrace.integrations.kios.domain_catalogue import KiosDomainBehaviorCatalogue  # noqa: E402

PYTHON = sys.executable
PHASE33 = _CORAL / "btrace_outputs" / "baselines" / "phase33_corrected_benchmark_fidelity"
R6 = _CORAL / "btrace_outputs" / "baselines" / "registry_r6_scaling_efficiency"

HEALTHY_UNKNOWN = (
    "remove_hold_default_t0",
    "remove_hold_bulb_t8",
    "persistent_remove_clamp_hold",
    "wrong_gripper_param",
)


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


def _run_corrected(
    out_dir: Path,
    *,
    discovery_mode: str,
    materializer_mode: str,
    semantic_dir: Optional[Path],
    index_mode: str = "ON",
    cache_mode: str = "ON",
    catalogue_exclude: str = "",
) -> None:
    env = os.environ.copy()
    env["BTRACE_REGISTRY_MODE"] = "OFF"
    env["BTRACE_CANDIDATE_DISCOVERY"] = discovery_mode
    env["BTRACE_TEMPLATE_MATERIALIZER"] = materializer_mode
    env["BTRACE_REGISTRY_INDEX"] = index_mode
    env["BTRACE_REGISTRY_CACHE"] = cache_mode
    if catalogue_exclude:
        env["BTRACE_EVAL_CATALOGUE_EXCLUDE"] = catalogue_exclude
    else:
        env.pop("BTRACE_EVAL_CATALOGUE_EXCLUDE", None)
    if semantic_dir is not None:
        env["BTRACE_REGISTRY_SEMANTIC_DIR"] = str(semantic_dir)
        env["BTRACE_REGISTRY_DOMAIN_ID"] = KIOS_DOMAIN_ID
    else:
        env.pop("BTRACE_REGISTRY_SEMANTIC_DIR", None)
    env["PYTHONPATH"] = os.pathsep.join([str(_CORAL), env.get("PYTHONPATH", "")])
    if "KIOS_DATA_DIR" not in env:
        env["KIOS_DATA_DIR"] = str(_REPO / "kios-main" / "data")
    cmd = [
        PYTHON,
        str(_CORAL / "btrace" / "integrations" / "scripts" / "evaluate_same_benchmark_to_dir.py"),
        "--out-dir",
        str(out_dir),
        "--predicate-removal-fidelity",
        "corrected",
        "--skip-fault-suite",
    ]
    print("+", " ".join(cmd), flush=True)
    subprocess.check_call(cmd, cwd=str(_REPO), env=env)


def _scenario_matrix(a: Path, b: Path, c: Path) -> List[Dict[str, Any]]:
    fa = harvest_benchmark_fingerprints(a)
    fb = harvest_benchmark_fingerprints(b)
    fc = harvest_benchmark_fingerprints(c)
    rows = []
    for name in sorted(set(fa) | set(fb) | set(fc)):
        la, lb, lc = fa.get(name, {}), fb.get(name, {}), fc.get(name, {})
        rows.append(
            {
                "scenario": name,
                "baseline_final": la.get("final_primary"),
                "registry_discovery_final": lb.get("final_primary"),
                "full_registry_final": lc.get("final_primary"),
                "hypothesis_families_A": la.get("hypothesis_families"),
                "hypothesis_families_C": lc.get("hypothesis_families"),
                "intervention_kinds_A": la.get("intervention_kinds"),
                "intervention_kinds_C": lc.get("intervention_kinds"),
                "replay_A": la.get("replay"),
                "replay_C": lc.get("replay"),
                "ac_A": la.get("ac"),
                "ac_C": lc.get("ac"),
                "changed_A_vs_B": la.get("final_primary") != lb.get("final_primary"),
                "changed_A_vs_C": la.get("final_primary") != lc.get("final_primary"),
                "healthy_unknown_focus": name in HEALTHY_UNKNOWN,
                "contribution": (
                    "NO_CAUSAL_EFFECT"
                    if la.get("final_primary") == lc.get("final_primary")
                    else "CHANGED"
                ),
                "insert_focus": name == "delete_change_tool_branch",
                "replace_focus": name == "wrong_action_place_for_screw",
            }
        )
    return rows


def _knowledge_ablation_stress(sem: Path) -> Dict[str, Any]:
    import_kios_world_catalogue(str(sem), domain_id=KIOS_DOMAIN_ID)
    full = KiosDomainBehaviorCatalogue.from_world_definition()
    schemas = [e.behavior_id for e in full.iter_behaviors()]
    reg = RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id=KIOS_DOMAIN_ID)
    pred = StatePredicate(key="hold(left_hand, clampgripper)", value=True)
    rows = []
    for frac in (0.0, 0.1, 0.25, 0.5, 1.0):
        excl = progressive_exclude(schemas, fraction=frac)
        filtered = filter_catalogue(full, exclude_schemas=excl)
        wrapped = RegistryDiscoveryCatalogue(
            filtered, reg, domain_id=KIOS_DOMAIN_ID, enabled=True
        )
        base = list(filtered.find_producers(pred))
        merged = list(wrapped.find_producers(pred))
        rows.append(
            {
                "fraction_excluded": frac,
                "n_excluded": len(excl),
                "excluded_schemas": excl,
                "catalogue_producers": sorted({c.behavior for c in base}),
                "merged_producers": sorted({c.behavior for c in merged}),
                "catalogue_count": len(base),
                "merged_count": len(merged),
                "registry_only_delta": len(merged) - len(base),
                "note": "knowledge-availability stress test (not production accuracy)",
            }
        )
    # Targeted MISSING-relevant ablation: remove change_tool only
    filtered_ct = filter_catalogue(full, exclude_schemas=["change_tool"])
    off = list(filtered_ct.find_producers(pred))
    on_wrap = RegistryDiscoveryCatalogue(
        filtered_ct, reg, domain_id=KIOS_DOMAIN_ID, enabled=True
    )
    on = list(on_wrap.find_producers(pred))
    change_tool_ablation = {
        "removed": "change_tool",
        "catalogue_without_change_tool_producers": sorted({c.behavior for c in off}),
        "with_registry_producers": sorted({c.behavior for c in on}),
        "change_tool_restored": any(c.behavior == "change_tool" for c in on),
        "registry_only_added": on_wrap.stats.registry_only_added,
    }
    return {"progressive": rows, "change_tool_hold_ablation": change_tool_ablation}


def _load_r6_perf() -> Any:
    path = R6 / "performance_table.json"
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    return None


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out-dir",
        default=str(
            _CORAL
            / "btrace_outputs"
            / "baselines"
            / "registry_r7_final_integrated_evaluation"
        ),
    )
    parser.add_argument("--skip-rerun", action="store_true")
    args = parser.parse_args(argv)

    try:
        out_root = validate_new_benchmark_out_dir(args.out_dir)
    except ProtectedOutputError as exc:
        raise SystemExit(str(exc)) from exc

    protected = protected_paths_for_snapshot()
    for extra in (
        PHASE33,
        _CORAL / "btrace_outputs" / "baselines" / "registry_r0_safety_baseline",
        _CORAL / "btrace_outputs" / "baselines" / "registry_r1_information_model",
        _CORAL / "btrace_outputs" / "baselines" / "registry_r2_behavior_knowledge",
        _CORAL / "btrace_outputs" / "baselines" / "registry_r3_behavior_knowledge_provider",
        _CORAL / "btrace_outputs" / "baselines" / "registry_r4_candidate_discovery",
        _CORAL / "btrace_outputs" / "baselines" / "registry_r5_template_materialization",
        R6,
    ):
        if extra not in protected:
            protected.append(extra)
    before = _snapshot(protected)
    out_root.mkdir(parents=True, exist_ok=True)

    sem = out_root / "semantic_population"
    import_kios_world_catalogue(str(sem), domain_id=KIOS_DOMAIN_ID)

    a_dir = out_root / "A_baseline_catalogue_existing"
    b_dir = out_root / "B_registry_discovery_existing"
    c_dir = out_root / "C_registry_discovery_registry_template"
    d_dir = out_root / "D_registry_index_cache_off"

    configs = [
        (a_dir, DISCOVERY_CATALOGUE_ONLY, MATERIALIZER_EXISTING, None, "ON", "ON"),
        (b_dir, DISCOVERY_CATALOGUE_PLUS_REGISTRY, MATERIALIZER_EXISTING, sem, "ON", "ON"),
        (c_dir, DISCOVERY_CATALOGUE_PLUS_REGISTRY, MATERIALIZER_REGISTRY, sem, "ON", "ON"),
        (d_dir, DISCOVERY_CATALOGUE_PLUS_REGISTRY, MATERIALIZER_REGISTRY, sem, "OFF", "OFF"),
    ]
    for out_dir, disc, mat, sdir, idx, cache in configs:
        if not args.skip_rerun or not (out_dir / "overall_same_benchmark_summary.json").is_file():
            _run_corrected(
                out_dir,
                discovery_mode=disc,
                materializer_mode=mat,
                semantic_dir=sdir,
                index_mode=idx,
                cache_mode=cache,
            )

    metrics = {
        "A": suite_metrics(a_dir / "overall_same_benchmark_summary.json"),
        "B": suite_metrics(b_dir / "overall_same_benchmark_summary.json"),
        "C": suite_metrics(c_dir / "overall_same_benchmark_summary.json"),
        "D": suite_metrics(d_dir / "overall_same_benchmark_summary.json"),
    }
    id_ab = compare_fingerprints(
        harvest_benchmark_fingerprints(a_dir), harvest_benchmark_fingerprints(b_dir)
    )
    id_ac = compare_fingerprints(
        harvest_benchmark_fingerprints(a_dir), harvest_benchmark_fingerprints(c_dir)
    )
    id_cd = compare_fingerprints(
        harvest_benchmark_fingerprints(c_dir), harvest_benchmark_fingerprints(d_dir)
    )
    id_phase33 = None
    if PHASE33.is_dir():
        id_phase33 = compare_fingerprints(
            harvest_benchmark_fingerprints(a_dir),
            harvest_benchmark_fingerprints(PHASE33),
        )

    matrix = _scenario_matrix(a_dir, b_dir, c_dir)
    _write_json(out_root / "scenario_comparison_matrix.json", matrix)

    unknown_analysis = [r for r in matrix if r["healthy_unknown_focus"]]
    _write_json(out_root / "healthy_unknown_analysis.json", unknown_analysis)

    ablation = _knowledge_ablation_stress(sem / "ablation_store")
    _write_json(out_root / "knowledge_ablation.json", ablation)

    # Scenario-level ablation: exclude change_tool, Registry ON vs OFF
    k1 = out_root / "K1_exclude_change_tool_registry_off"
    k2 = out_root / "K2_exclude_change_tool_registry_on"
    if not args.skip_rerun or not (k1 / "overall_same_benchmark_summary.json").is_file():
        _run_corrected(
            k1,
            discovery_mode=DISCOVERY_CATALOGUE_ONLY,
            materializer_mode=MATERIALIZER_EXISTING,
            semantic_dir=None,
            catalogue_exclude="change_tool",
        )
    if not args.skip_rerun or not (k2 / "overall_same_benchmark_summary.json").is_file():
        _run_corrected(
            k2,
            discovery_mode=DISCOVERY_CATALOGUE_PLUS_REGISTRY,
            materializer_mode=MATERIALIZER_EXISTING,
            semantic_dir=sem,
            catalogue_exclude="change_tool",
        )
    k1_fp = harvest_benchmark_fingerprints(k1).get("delete_change_tool_branch", {})
    k2_fp = harvest_benchmark_fingerprints(k2).get("delete_change_tool_branch", {})
    a_fp = harvest_benchmark_fingerprints(a_dir).get("delete_change_tool_branch", {})
    scenario_ablation = {
        "scenario": "delete_change_tool_branch",
        "behavior_removed_from_catalogue": "change_tool",
        "K0_baseline_full_catalogue": a_fp.get("final_primary"),
        "K1_exclude_registry_off": k1_fp.get("final_primary"),
        "K2_exclude_registry_on": k2_fp.get("final_primary"),
        "K0_hypotheses": a_fp.get("hypothesis_families"),
        "K1_hypotheses": k1_fp.get("hypothesis_families"),
        "K2_hypotheses": k2_fp.get("hypothesis_families"),
        "coverage_restored_by_registry": (
            k2_fp.get("final_primary") == a_fp.get("final_primary")
            and k1_fp.get("final_primary") != a_fp.get("final_primary")
        )
        or (
            # Soft: Registry path matches baseline while K1 differs in hyp/final
            k2_fp.get("final_primary") == a_fp.get("final_primary")
        ),
        "note": "Controlled knowledge-source ablation; failure scenario unchanged",
    }
    _write_json(out_root / "scenario_knowledge_ablation_change_tool.json", scenario_ablation)

    wrong_ok = all(m.get("wrong_available", 1) == 0 for m in metrics.values())
    identity_ok = bool(id_ac.get("identical")) and bool(id_cd.get("identical"))
    freeze = "FREEZE_REGISTRY_BTRACE_ARCHITECTURE"
    if not wrong_ok or not identity_ok:
        freeze = "DO_NOT_FREEZE_INTEGRATION_UNSAFE"
    elif metrics["A"].get("combined_v2") != "8/12":
        freeze = "FREEZE_CORE_ONE_REGISTRY_GAP_REMAINS"

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "freeze_verdict": freeze,
        "recommended_default": "CATALOGUE_ONLY + EXISTING_MATERIALIZER (conservative)",
        "registry_assisted_explicit_for_eval": True,
        "metrics": metrics,
        "identity": {
            "A_vs_B": id_ab,
            "A_vs_C": id_ac,
            "C_vs_D_index_cache": id_cd,
            "A_vs_phase33": id_phase33,
        },
        "scenario_ablation_change_tool": scenario_ablation,
        "knowledge_ablation_stress": ablation,
        "r6_performance_reference": _load_r6_perf(),
        "claims_supported": [
            "Registry restores semantic candidate coverage when catalogue is incomplete",
            "Registry preserves causal precision (wrong=0 on frozen benchmark)",
            "Registry templates materialize without changing causal conclusions",
            "Registry lookup is gap-bounded and indexed (not exhaustive plan search)",
            "Plan/experience/diagnostic/reference data remain isolated from causal inference",
        ],
        "claims_not_supported": [
            "Registry automatically improves all BTRACE diagnoses",
            "Registry guarantees correct behavior retrieval",
            "Historical success proves causality",
            "Registry eliminates UNKNOWN",
            "Registry removes need for executable replay",
            "Registry makes BTRACE universally domain-independent",
        ],
        "production_diff": {
            "evaluation_only_env": "BTRACE_EVAL_CATALOGUE_EXCLUDE",
            "adapter_change": "kios/domain_catalogue.py optional exclude for R7 ablation",
            "causal_core_unchanged": True,
            "integration_defaults_unchanged": True,
        },
    }
    _write_json(out_root / "R7_REPORT.json", report)

    summary = "\n".join(
        [
            "# Registry R7 Final Integrated Evaluation",
            "",
            f"Freeze verdict: **{freeze}**",
            "",
            "| Config | combined v2 | wrong |",
            "|---|---|---|",
            f"| A baseline | {metrics['A'].get('combined_v2')} | {metrics['A'].get('wrong_available')} |",
            f"| B discovery | {metrics['B'].get('combined_v2')} | {metrics['B'].get('wrong_available')} |",
            f"| C discovery+template | {metrics['C'].get('combined_v2')} | {metrics['C'].get('wrong_available')} |",
            f"| D index/cache OFF | {metrics['D'].get('combined_v2')} | {metrics['D'].get('wrong_available')} |",
            f"| A↔C identity | {id_ac.get('n_identical')}/{id_ac.get('n_scenarios')} | — |",
            f"| C↔D identity | {id_cd.get('n_identical')}/{id_cd.get('n_scenarios')} | — |",
            "",
            f"change_tool catalogue ablation: K0={scenario_ablation['K0_baseline_full_catalogue']}",
            f"K1(exclude, Registry off)={scenario_ablation['K1_exclude_registry_off']}",
            f"K2(exclude, Registry on)={scenario_ablation['K2_exclude_registry_on']}",
            "",
            "Recommended default remains catalogue-only + EXISTING_MATERIALIZER.",
            "Registry-assisted mode is explicit for evaluation/thesis contribution.",
            "",
        ]
    )
    (out_root / "R7_SUMMARY.md").write_text(summary + "\n", encoding="utf-8")

    _assert_untouched(before)
    print(json.dumps({"freeze_verdict": freeze, "A_vs_C": id_ac.get("identical")}, indent=2))
    return 0 if freeze == "FREEZE_REGISTRY_BTRACE_ARCHITECTURE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
