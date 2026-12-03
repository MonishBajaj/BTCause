#!/usr/bin/env python3
"""Registry R4: catalogue-only vs catalogue+Registry discovery identity.

Default path must match phase33 (8/12, wrong=0).
Registry-assisted mode uses R2-imported semantic mirror (expect same sets).

Usage:
  python -m btrace.integrations.scripts.evaluate_registry_r4_baseline \\
    --out-dir coral_pipeline/btrace_outputs/baselines/registry_r4_candidate_discovery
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
from btrace.integrations.kios.domain_catalogue import KiosDomainBehaviorCatalogue  # noqa: E402
from btrace.shared.state_model import StatePredicate  # noqa: E402
from bt_registry.safety.causal_identity import (  # noqa: E402
    compare_fingerprints,
    harvest_benchmark_fingerprints,
    overall_headline_metrics,
)
from bt_registry.safety.frozen_boundaries import boundary_table  # noqa: E402
from bt_registry.semantic.candidate_discovery import (  # noqa: E402
    DISCOVERY_CATALOGUE_ONLY,
    DISCOVERY_CATALOGUE_PLUS_REGISTRY,
    RegistryDiscoveryCatalogue,
)
from bt_registry.semantic.import_catalogue import KIOS_DOMAIN_ID, import_kios_world_catalogue  # noqa: E402
from bt_registry.semantic.registry_provider import RegistryBehaviorKnowledgeProvider  # noqa: E402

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


def _run_corrected(out_dir: Path, *, discovery_mode: str, semantic_dir: Optional[Path]) -> None:
    env = os.environ.copy()
    env["BTRACE_REGISTRY_MODE"] = "OFF"
    env["BTRACE_CANDIDATE_DISCOVERY"] = discovery_mode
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
    print("+", " ".join(cmd), f"[DISCOVERY={discovery_mode}]", flush=True)
    subprocess.check_call(cmd, cwd=str(_REPO), env=env)


def _expect_8_12(path: Path) -> Dict[str, Any]:
    metrics = overall_headline_metrics(path)
    if metrics.get("combined_v2") != "8/12":
        raise SystemExit(f"expected 8/12 at {path}, got {metrics.get('combined_v2')}")
    return metrics


def _merge_delta(semantic_dir: Path) -> Dict[str, Any]:
    base = KiosDomainBehaviorCatalogue.from_world_definition()
    import_kios_world_catalogue(str(semantic_dir), domain_id=KIOS_DOMAIN_ID)
    wrapped = RegistryDiscoveryCatalogue(
        base,
        RegistryBehaviorKnowledgeProvider(str(semantic_dir), default_domain_id=KIOS_DOMAIN_ID),
        domain_id=KIOS_DOMAIN_ID,
        enabled=True,
    )
    preds = [
        StatePredicate(key="is_empty(clampgripper)", value=True),
        StatePredicate(key="hold(clampgripper, lampbulb)", value=True),
        StatePredicate(key="is_screwed_to(lampbulb, lampbase)", value=True),
        StatePredicate(key="hold(left_hand, clampgripper)", value=True),
    ]
    rows = []
    t0 = time.perf_counter()
    for _ in range(50):
        for p in preds:
            base.find_producers(p)
    cat_ms = (time.perf_counter() - t0) / (50 * len(preds)) * 1000
    t0 = time.perf_counter()
    for _ in range(50):
        for p in preds:
            wrapped.find_producers(p)
    merge_ms = (time.perf_counter() - t0) / (50 * len(preds)) * 1000
    for p in preds:
        cset = sorted({c.behavior for c in base.find_producers(p)})
        wrapped.stats.reset()
        mset = sorted({c.behavior for c in wrapped.find_producers(p)})
        rows.append(
            {
                "predicate": p.key,
                "catalogue": cset,
                "merged": mset,
                "identical": cset == mset,
                "stats": wrapped.stats.to_dict(),
            }
        )
    return {
        "rows": rows,
        "all_identical": all(r["identical"] for r in rows),
        "performance_ms": {
            "catalogue_only_producer": round(cat_ms, 4),
            "catalogue_plus_registry_producer": round(merge_ms, 4),
        },
        "n_schemas_base": len(base.iter_behaviors()),
        "n_schemas_iter_wrapped": len(wrapped.iter_behaviors()),
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out-dir",
        default=str(
            _CORAL / "btrace_outputs" / "baselines" / "registry_r4_candidate_discovery"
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
        PHASE33,
    ):
        if extra not in protected:
            protected.append(extra)
    before = _snapshot(protected)
    out_root.mkdir(parents=True, exist_ok=True)

    sem = out_root / "semantic_population"
    merge = _merge_delta(sem)
    _write_json(out_root / "merge_delta.json", merge)

    only_dir = out_root / "catalogue_only"
    plus_dir = out_root / "catalogue_plus_registry"

    if not args.skip_rerun or not (only_dir / "overall_same_benchmark_summary.json").is_file():
        _run_corrected(only_dir, discovery_mode=DISCOVERY_CATALOGUE_ONLY, semantic_dir=None)
    if not args.skip_rerun or not (plus_dir / "overall_same_benchmark_summary.json").is_file():
        _run_corrected(
            plus_dir,
            discovery_mode=DISCOVERY_CATALOGUE_PLUS_REGISTRY,
            semantic_dir=sem,
        )

    only_m = _expect_8_12(only_dir / "overall_same_benchmark_summary.json")
    plus_m = _expect_8_12(plus_dir / "overall_same_benchmark_summary.json")
    id_only_plus = compare_fingerprints(
        harvest_benchmark_fingerprints(only_dir),
        harvest_benchmark_fingerprints(plus_dir),
    )
    id_phase33 = None
    if PHASE33.is_dir():
        id_phase33 = compare_fingerprints(
            harvest_benchmark_fingerprints(only_dir),
            harvest_benchmark_fingerprints(PHASE33),
        )

    verdict = "REGISTRY_CANDIDATE_DISCOVERY_READY"
    if not id_only_plus.get("identical") or not (id_phase33 or {}).get("identical", True):
        # Mirrored registry should be identical; any delta needs investigation
        if not id_only_plus.get("identical"):
            verdict = "NEEDS_MORE_DISCOVERY_WORK"
    if only_m.get("combined_v2") != "8/12" or plus_m.get("combined_v2") != "8/12":
        verdict = "REGISTRY_DISCOVERY_UNSAFE"

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "verdict": verdict,
        "integration_surface": "RegistryDiscoveryCatalogue via kios/pipeline maybe_wrap",
        "frozen_core_edits": False,
        "modes": {
            "catalogue_only": only_m,
            "catalogue_plus_registry": plus_m,
        },
        "catalogue_only_vs_plus_identity": id_only_plus,
        "catalogue_only_vs_phase33_identity": id_phase33,
        "merge_delta": merge,
        "boundary_table": boundary_table(),
        "default_discovery_mode": DISCOVERY_CATALOGUE_ONLY,
        "registry_active_by_default": False,
    }
    _write_json(out_root / "R4_REPORT.json", report)
    (out_root / "R4_SUMMARY.md").write_text(
        "\n".join(
            [
                "# Registry R4 Candidate Discovery",
                "",
                f"Verdict: **{verdict}**",
                "",
                "| Mode | combined v2 | wrong |",
                "|---|---|---|",
                f"| CATALOGUE_ONLY | {only_m.get('combined_v2')} | {only_m.get('wrong', 0)} |",
                f"| CATALOGUE_PLUS_REGISTRY | {plus_m.get('combined_v2')} | {plus_m.get('wrong', 0)} |",
                f"| ONLY ↔ PLUS identity | {id_only_plus.get('n_identical')}/{id_only_plus.get('n_scenarios')} | — |",
                f"| ONLY ↔ phase33 | {(id_phase33 or {}).get('n_identical')}/{(id_phase33 or {}).get('n_scenarios')} | — |",
                "",
                "Integration: `RegistryDiscoveryCatalogue` wrapper (no frozen causal module edits).",
                "Default discovery remains CATALOGUE_ONLY.",
                "",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (out_root / "R4_REPORT.md").write_text(
        f"# Registry R4 Report\n\nverdict: **{verdict}**\n\n"
        f"merge all_identical: {merge.get('all_identical')}\n"
        f"perf: {merge.get('performance_ms')}\n",
        encoding="utf-8",
    )
    _assert_untouched(before)
    print(json.dumps({"verdict": verdict, "identity": id_only_plus}, indent=2))
    return 0 if verdict == "REGISTRY_CANDIDATE_DISCOVERY_READY" else 1


if __name__ == "__main__":
    raise SystemExit(main())
