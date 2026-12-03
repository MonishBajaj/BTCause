#!/usr/bin/env python3
"""Registry R5: existing vs Registry template materialization baselines.

Modes:
  A. CATALOGUE_ONLY + EXISTING_MATERIALIZER
  B. REGISTRY_DISCOVERY + EXISTING_MATERIALIZER
  C. REGISTRY_DISCOVERY + REGISTRY_TEMPLATE_MATERIALIZER

Default production remains EXISTING_MATERIALIZER (identity with phase33/R4).

Usage:
  python -m btrace.integrations.scripts.evaluate_registry_r5_baseline \\
    --out-dir coral_pipeline/btrace_outputs/baselines/registry_r5_template_materialization
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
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
from btrace.integrations.kios.counterfactual_executor import (  # noqa: E402
    build_inferred_behavior_subtree,
)
from btrace.integrations.kios.template_resolver import KiosExecutableTemplateResolver  # noqa: E402
from btrace.shared.executable_replay import (  # noqa: E402
    INT_INSERT_BEHAVIOR,
    INT_REPLACE_BEHAVIOR,
    ReplayIntervention,
)
from bt_registry.safety.causal_identity import (  # noqa: E402
    compare_fingerprints,
    harvest_benchmark_fingerprints,
    overall_headline_metrics,
)
from bt_registry.safety.frozen_boundaries import boundary_table  # noqa: E402
from bt_registry.semantic.candidate_discovery import (  # noqa: E402
    DISCOVERY_CATALOGUE_ONLY,
    DISCOVERY_CATALOGUE_PLUS_REGISTRY,
)
from bt_registry.semantic.import_catalogue import KIOS_DOMAIN_ID, import_kios_world_catalogue  # noqa: E402
from bt_registry.semantic.template import (  # noqa: E402
    MATERIALIZER_EXISTING,
    MATERIALIZER_REGISTRY,
)
from bt_registry.semantic.template_materializer import RegistryTemplateMaterializer  # noqa: E402

PYTHON = sys.executable
PHASE33 = _CORAL / "btrace_outputs" / "baselines" / "phase33_corrected_benchmark_fidelity"
R4 = _CORAL / "btrace_outputs" / "baselines" / "registry_r4_candidate_discovery"

FOCUS = ("delete_change_tool_branch", "wrong_action_place_for_screw")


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
) -> None:
    env = os.environ.copy()
    env["BTRACE_REGISTRY_MODE"] = "OFF"
    env["BTRACE_CANDIDATE_DISCOVERY"] = discovery_mode
    env["BTRACE_TEMPLATE_MATERIALIZER"] = materializer_mode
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
    print(
        "+",
        " ".join(cmd),
        f"[DISCOVERY={discovery_mode} MATERIALIZER={materializer_mode}]",
        flush=True,
    )
    subprocess.check_call(cmd, cwd=str(_REPO), env=env)


def _expect_8_12(path: Path) -> Dict[str, Any]:
    metrics = overall_headline_metrics(path)
    if metrics.get("combined_v2") != "8/12":
        raise SystemExit(f"expected 8/12 at {path}, got {metrics.get('combined_v2')}")
    return metrics


def _scenario_rows(run_dir: Path) -> List[Dict[str, Any]]:
    summary = run_dir / "overall_same_benchmark_summary.json"
    if not summary.is_file():
        return []
    data = json.loads(summary.read_text(encoding="utf-8"))
    rows = []
    scenarios = data.get("scenarios") or data.get("per_scenario") or []
    if isinstance(scenarios, Mapping):
        scenarios = [{"name": k, **v} for k, v in scenarios.items()]
    for sc in scenarios:
        name = sc.get("name") or sc.get("scenario") or sc.get("id")
        rows.append(
            {
                "scenario": name,
                "headline": sc.get("headline") or sc.get("status") or sc.get("result"),
                "root_cause_family": sc.get("root_cause_family") or sc.get("family"),
                "raw_keys": sorted(sc.keys())[:20],
            }
        )
    # Fallback: harvest fingerprints keys
    if not rows:
        fps = harvest_benchmark_fingerprints(run_dir)
        for name in sorted(fps.keys()):
            rows.append({"scenario": name, "fingerprint": fps[name]})
    return rows


def _materialization_microbench(semantic_dir: Path) -> Dict[str, Any]:
    import_kios_world_catalogue(str(semantic_dir), domain_id=KIOS_DOMAIN_ID)
    binding_ct = {
        "hand": "left",
        "tool1": "parallelgripper",
        "tool2": "clampgripper",
    }
    binding_sc = {
        "hand": "left",
        "tool": "parallelgripper",
        "part1": "lampbase",
        "part2": "lampbulb",
    }
    n = 100
    t0 = time.perf_counter()
    for _ in range(n):
        build_inferred_behavior_subtree("change_tool", binding_ct)
    existing_ms = (time.perf_counter() - t0) / n * 1000.0

    mat = RegistryTemplateMaterializer(
        semantic_dir=str(semantic_dir),
        domain_id=KIOS_DOMAIN_ID,
    )
    mat.register_resolver(KiosExecutableTemplateResolver())
    interv = ReplayIntervention(
        kind=INT_INSERT_BEHAVIOR,
        subject="change_tool",
        binding=binding_ct,
        insertion_before="x",
        metadata={"hypothesis_id": "bench"},
    )
    t0 = time.perf_counter()
    for _ in range(n):
        mat.materialize(interv)
    registry_ms = (time.perf_counter() - t0) / n * 1000.0

    # Equivalence check
    existing = build_inferred_behavior_subtree("change_tool", binding_ct)
    reg, audit = mat.materialize(interv)
    replace_existing = build_inferred_behavior_subtree("screw", binding_sc)
    replace_reg, _ = mat.materialize(
        ReplayIntervention(
            kind=INT_REPLACE_BEHAVIOR,
            subject="place",
            replacement_behavior="screw",
            binding=binding_sc,
            metadata={"hypothesis_id": "bench_r"},
        )
    )

    def core(node: Mapping[str, Any]) -> Any:
        return {
            "name": node.get("name"),
            "type_name": node.get("type_name"),
            "children": [core(c) for c in (node.get("children") or [])],
        }

    return {
        "existing_materializer_ms": round(existing_ms, 4),
        "registry_template_ms": round(registry_ms, 4),
        "overhead_ms": round(registry_ms - existing_ms, 4),
        "insert_change_tool_structure_equal": core(existing) == core(reg or {}),
        "replace_screw_structure_equal": core(replace_existing) == core(replace_reg or {}),
        "sample_audit": audit.to_dict() if audit else None,
        "n_iters": n,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out-dir",
        default=str(
            _CORAL / "btrace_outputs" / "baselines" / "registry_r5_template_materialization"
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
        _CORAL / "btrace_outputs" / "baselines" / "registry_r0_safety_baseline",
        _CORAL / "btrace_outputs" / "baselines" / "registry_r1_information_model",
        _CORAL / "btrace_outputs" / "baselines" / "registry_r2_behavior_knowledge",
        _CORAL / "btrace_outputs" / "baselines" / "registry_r3_behavior_knowledge_provider",
        R4,
        PHASE33,
    ):
        if extra not in protected:
            protected.append(extra)
    before = _snapshot(protected)
    out_root.mkdir(parents=True, exist_ok=True)

    sem = out_root / "semantic_population"
    micro = _materialization_microbench(sem)
    _write_json(out_root / "materialization_microbench.json", micro)

    a_dir = out_root / "catalogue_only_existing_materializer"
    b_dir = out_root / "registry_discovery_existing_materializer"
    c_dir = out_root / "registry_discovery_registry_template"

    if not args.skip_rerun or not (a_dir / "overall_same_benchmark_summary.json").is_file():
        _run_corrected(
            a_dir,
            discovery_mode=DISCOVERY_CATALOGUE_ONLY,
            materializer_mode=MATERIALIZER_EXISTING,
            semantic_dir=None,
        )
    if not args.skip_rerun or not (b_dir / "overall_same_benchmark_summary.json").is_file():
        _run_corrected(
            b_dir,
            discovery_mode=DISCOVERY_CATALOGUE_PLUS_REGISTRY,
            materializer_mode=MATERIALIZER_EXISTING,
            semantic_dir=sem,
        )
    if not args.skip_rerun or not (c_dir / "overall_same_benchmark_summary.json").is_file():
        _run_corrected(
            c_dir,
            discovery_mode=DISCOVERY_CATALOGUE_PLUS_REGISTRY,
            materializer_mode=MATERIALIZER_REGISTRY,
            semantic_dir=sem,
        )

    a_m = _expect_8_12(a_dir / "overall_same_benchmark_summary.json")
    b_m = _expect_8_12(b_dir / "overall_same_benchmark_summary.json")
    c_m = _expect_8_12(c_dir / "overall_same_benchmark_summary.json")

    id_ab = compare_fingerprints(
        harvest_benchmark_fingerprints(a_dir),
        harvest_benchmark_fingerprints(b_dir),
    )
    id_ac = compare_fingerprints(
        harvest_benchmark_fingerprints(a_dir),
        harvest_benchmark_fingerprints(c_dir),
    )
    id_bc = compare_fingerprints(
        harvest_benchmark_fingerprints(b_dir),
        harvest_benchmark_fingerprints(c_dir),
    )
    id_phase33 = None
    if PHASE33.is_dir():
        id_phase33 = compare_fingerprints(
            harvest_benchmark_fingerprints(a_dir),
            harvest_benchmark_fingerprints(PHASE33),
        )

    scenario_table = {
        "A_existing": _scenario_rows(a_dir),
        "B_discovery_existing": _scenario_rows(b_dir),
        "C_discovery_registry_template": _scenario_rows(c_dir),
        "focus": list(FOCUS),
    }
    _write_json(out_root / "scenario_materialization_table.json", scenario_table)

    wrong_ok = all(int(m.get("wrong") or 0) == 0 for m in (a_m, b_m, c_m))
    identity_ok = bool(id_ac.get("identical")) and bool(id_ab.get("identical"))
    struct_ok = bool(micro.get("insert_change_tool_structure_equal")) and bool(
        micro.get("replace_screw_structure_equal")
    )

    verdict = "REGISTRY_TEMPLATE_MATERIALIZATION_READY"
    if not wrong_ok or a_m.get("combined_v2") != "8/12" or c_m.get("combined_v2") != "8/12":
        verdict = "REGISTRY_TEMPLATE_MATERIALIZATION_UNSAFE"
    elif not identity_ok or not struct_ok:
        verdict = "NEEDS_MORE_TEMPLATE_WORK"
    elif id_phase33 is not None and not id_phase33.get("identical"):
        verdict = "NEEDS_MORE_TEMPLATE_WORK"

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "verdict": verdict,
        "integration_surface": (
            "KIOSCounterfactualExecutor INSERT/REPLACE via "
            "RegistryTemplateMaterializer + KiosExecutableTemplateResolver"
        ),
        "default_materializer": MATERIALIZER_EXISTING,
        "registry_template_default": False,
        "modes": {
            "A_catalogue_only_existing": a_m,
            "B_registry_discovery_existing": b_m,
            "C_registry_discovery_registry_template": c_m,
        },
        "identity": {
            "A_vs_B": id_ab,
            "A_vs_C": id_ac,
            "B_vs_C": id_bc,
            "A_vs_phase33": id_phase33,
        },
        "microbench": micro,
        "boundary_table": boundary_table(),
        "focus_scenarios": list(FOCUS),
        "hard_safety_wrong_zero": wrong_ok,
    }
    _write_json(out_root / "R5_REPORT.json", report)

    summary_md = "\n".join(
        [
            "# Registry R5 Template Materialization",
            "",
            f"Verdict: **{verdict}**",
            "",
            "| Mode | combined v2 | wrong |",
            "|---|---|---|",
            f"| A CATALOGUE_ONLY + EXISTING | {a_m.get('combined_v2')} | {a_m.get('wrong', 0)} |",
            f"| B REGISTRY_DISCOVERY + EXISTING | {b_m.get('combined_v2')} | {b_m.get('wrong', 0)} |",
            f"| C REGISTRY_DISCOVERY + REGISTRY_TEMPLATE | {c_m.get('combined_v2')} | {c_m.get('wrong', 0)} |",
            f"| A ↔ C identity | {id_ac.get('n_identical')}/{id_ac.get('n_scenarios')} | — |",
            f"| A ↔ phase33 | {(id_phase33 or {}).get('n_identical')}/{(id_phase33 or {}).get('n_scenarios')} | — |",
            "",
            f"Structure equal (INSERT change_tool / REPLACE screw): "
            f"{micro.get('insert_change_tool_structure_equal')} / "
            f"{micro.get('replace_screw_structure_equal')}",
            "",
            f"Perf existing vs registry (ms): {micro.get('existing_materializer_ms')} vs "
            f"{micro.get('registry_template_ms')} (overhead {micro.get('overhead_ms')})",
            "",
            "Default materializer remains EXISTING_MATERIALIZER.",
            "",
        ]
    )
    (out_root / "R5_SUMMARY.md").write_text(summary_md + "\n", encoding="utf-8")
    (out_root / "R5_REPORT.md").write_text(
        f"# Registry R5 Report\n\nverdict: **{verdict}**\n\n"
        f"See R5_REPORT.json for full identity / microbench.\n",
        encoding="utf-8",
    )

    _assert_untouched(before)
    print(json.dumps({"verdict": verdict, "A_vs_C": id_ac}, indent=2))
    return 0 if verdict == "REGISTRY_TEMPLATE_MATERIALIZATION_READY" else 1


if __name__ == "__main__":
    raise SystemExit(main())
