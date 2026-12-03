#!/usr/bin/env python3
"""Registry R6: scaling / indexing / caching efficiency baseline.

Proves semantic transparency (index/cache ON vs OFF) and reports performance
across synthetic dataset sizes. Does not change causal semantics or defaults.

Usage:
  python -m btrace.integrations.scripts.evaluate_registry_r6_baseline \\
    --out-dir coral_pipeline/btrace_outputs/baselines/registry_r6_scaling_efficiency
"""

from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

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
from btrace.shared.executable_replay import INT_INSERT_BEHAVIOR, ReplayIntervention  # noqa: E402
from btrace.shared.state_model import StatePredicate  # noqa: E402
from bt_registry.safety.causal_identity import (  # noqa: E402
    compare_fingerprints,
    harvest_benchmark_fingerprints,
    overall_headline_metrics,
)
from bt_registry.semantic.api import BehaviorSemanticStore  # noqa: E402
from bt_registry.semantic.candidate_discovery import (  # noqa: E402
    DISCOVERY_CATALOGUE_ONLY,
    DISCOVERY_CATALOGUE_PLUS_REGISTRY,
)
from bt_registry.semantic.import_catalogue import KIOS_DOMAIN_ID, import_kios_world_catalogue  # noqa: E402
from bt_registry.semantic.scaling import ScalingSpec, write_dataset  # noqa: E402
from bt_registry.semantic.template import (  # noqa: E402
    MATERIALIZER_EXISTING,
    MATERIALIZER_REGISTRY,
)
from bt_registry.semantic.template_materializer import RegistryTemplateMaterializer  # noqa: E402

PYTHON = sys.executable
PHASE33 = _CORAL / "btrace_outputs" / "baselines" / "phase33_corrected_benchmark_fidelity"
R5 = _CORAL / "btrace_outputs" / "baselines" / "registry_r5_template_materialization"

SIZES = (10, 100, 1000, 5000, 10000)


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


def _median_ms(samples: Sequence[float]) -> float:
    return float(statistics.median(samples)) if samples else 0.0


def _time_ms(fn, repeats: int = 50, warmup: int = 5) -> Dict[str, float]:
    for _ in range(warmup):
        fn()
    samples = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - t0) * 1000.0)
    return {
        "median_ms": round(_median_ms(samples), 4),
        "mean_ms": round(float(statistics.mean(samples)), 4),
        "n": repeats,
    }


def _hit_sig(hits) -> List[tuple]:
    return [
        (
            h.entry.behavior_schema_id,
            h.entry.version,
            h.entry.knowledge_id,
            h.matched_key,
            tuple(sorted(h.binding.items())),
        )
        for h in hits
    ]


def _profile_size(sem_dir: Path, n: int, env: Dict[str, str]) -> Dict[str, Any]:
    old = {k: os.environ.get(k) for k in ("BTRACE_REGISTRY_INDEX", "BTRACE_REGISTRY_CACHE")}
    try:
        for k, v in env.items():
            os.environ[k] = v
        pred = StatePredicate(key="hold(a, b)", value=True)
        domain = "scale_lab"

        tracemalloc.start()
        t0 = time.perf_counter()
        store = BehaviorSemanticStore(str(sem_dir))
        store._ensure_index()
        startup_ms = (time.perf_counter() - t0) * 1000.0
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        # Cold producer (clear metrics; first query after ensure may be warm index)
        store2 = BehaviorSemanticStore(str(sem_dir))
        t0 = time.perf_counter()
        store2.find_producers(pred, domain)
        cold_prod = (time.perf_counter() - t0) * 1000.0

        warm_prod = _time_ms(lambda: store2.find_producers(pred, domain), repeats=40, warmup=10)
        cold_store_c = BehaviorSemanticStore(str(sem_dir))
        t0 = time.perf_counter()
        cold_store_c.find_consumers(pred, domain)
        cold_cons = (time.perf_counter() - t0) * 1000.0
        warm_cons = _time_ms(
            lambda: store2.find_consumers(pred, domain), repeats=40, warmup=10
        )
        schema = _time_ms(
            lambda: store2.get_behavior_knowledge("beh_00000", domain),
            repeats=100,
            warmup=10,
        )
        # schema may miss — use first listed
        sids = store2.list_schema_ids(domain)
        if sids:
            schema = _time_ms(
                lambda: store2.get_behavior_knowledge(sids[0], domain),
                repeats=100,
                warmup=10,
            )

        return {
            "n_entries": n,
            "startup_ms": round(startup_ms, 4),
            "producer_cold_ms": round(cold_prod, 4),
            "producer_warm_ms": warm_prod["median_ms"],
            "consumer_cold_ms": round(cold_cons, 4),
            "consumer_warm_ms": warm_cons["median_ms"],
            "schema_lookup_ms": schema["median_ms"],
            "memory_current_kib": round(current / 1024.0, 2),
            "memory_peak_kib": round(peak / 1024.0, 2),
            "index_entry_count": store2.index.index_entry_count,
            "producer_index_keys": store2.index.producer_index_keys,
            "metrics": store2.metrics_snapshot(),
            "env": dict(env),
        }
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _equivalence_matrix(sem_dir: Path) -> Dict[str, Any]:
    pred = StatePredicate(key="hold(a, b)", value=True)
    domain = "scale_lab"
    matrix = {}
    old = {k: os.environ.get(k) for k in ("BTRACE_REGISTRY_INDEX", "BTRACE_REGISTRY_CACHE")}
    try:
        for idx in ("ON", "OFF"):
            for cache in ("ON", "OFF"):
                os.environ["BTRACE_REGISTRY_INDEX"] = idx
                os.environ["BTRACE_REGISTRY_CACHE"] = cache
                store = BehaviorSemanticStore(str(sem_dir))
                matrix[f"index_{idx}_cache_{cache}"] = _hit_sig(
                    store.find_producers(pred, domain)
                )
        base = matrix["index_ON_cache_ON"]
        identical = all(v == base for v in matrix.values())
        return {"identical": identical, "n_hits": len(base)}
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _kios_profile(sem_dir: Path) -> Dict[str, Any]:
    import_kios_world_catalogue(str(sem_dir), domain_id=KIOS_DOMAIN_ID)
    store = BehaviorSemanticStore(str(sem_dir))
    preds = [
        StatePredicate(key="is_empty(clampgripper)", value=True),
        StatePredicate(key="hold(clampgripper, lampbulb)", value=True),
        StatePredicate(key="is_screwed_to(lampbulb, lampbase)", value=True),
    ]
    t0 = time.perf_counter()
    store._ensure_index()
    load_ms = (time.perf_counter() - t0) * 1000.0
    prod = []
    for p in preds:
        prod.append(_time_ms(lambda p=p: store.find_producers(p, KIOS_DOMAIN_ID)))
    cons = []
    for p in preds:
        cons.append(_time_ms(lambda p=p: store.find_consumers(p, KIOS_DOMAIN_ID)))
    schema = _time_ms(lambda: store.get_behavior_knowledge("screw", KIOS_DOMAIN_ID))
    tmpl = _time_ms(lambda: store.get_executable_template_ref("screw", KIOS_DOMAIN_ID))

    # R5 materialization
    binding = {
        "hand": "left",
        "tool1": "parallelgripper",
        "tool2": "clampgripper",
    }
    existing = _time_ms(lambda: build_inferred_behavior_subtree("change_tool", binding))
    mat = RegistryTemplateMaterializer(
        semantic_dir=str(sem_dir), domain_id=KIOS_DOMAIN_ID
    )
    mat.register_resolver(KiosExecutableTemplateResolver())
    interv = ReplayIntervention(
        kind=INT_INSERT_BEHAVIOR,
        subject="change_tool",
        binding=binding,
        insertion_before="x",
        metadata={"hypothesis_id": "r6"},
    )
    # cold resolver
    cold = _time_ms(lambda: mat.materialize(interv), repeats=20, warmup=0)
    warm = _time_ms(lambda: mat.materialize(interv), repeats=40, warmup=10)
    return {
        "n_schemas": store.index.index_entry_count,
        "store_ensure_ms": round(load_ms, 4),
        "producer_warm_ms": [p["median_ms"] for p in prod],
        "consumer_warm_ms": [c["median_ms"] for c in cons],
        "schema_lookup_ms": schema["median_ms"],
        "template_ref_ms": tmpl["median_ms"],
        "existing_materializer_ms": existing["median_ms"],
        "registry_materializer_cold_ms": cold["median_ms"],
        "registry_materializer_warm_ms": warm["median_ms"],
    }


def _run_corrected(
    out_dir: Path,
    *,
    discovery_mode: str,
    materializer_mode: str,
    semantic_dir: Optional[Path],
    index_mode: str,
    cache_mode: str,
) -> None:
    env = os.environ.copy()
    env["BTRACE_REGISTRY_MODE"] = "OFF"
    env["BTRACE_CANDIDATE_DISCOVERY"] = discovery_mode
    env["BTRACE_TEMPLATE_MATERIALIZER"] = materializer_mode
    env["BTRACE_REGISTRY_INDEX"] = index_mode
    env["BTRACE_REGISTRY_CACHE"] = cache_mode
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
    print("+", " ".join(cmd), f"[{discovery_mode}/{materializer_mode}/idx={index_mode}/cache={cache_mode}]", flush=True)
    subprocess.check_call(cmd, cwd=str(_REPO), env=env)


def _wrong(path: Path) -> int:
    data = json.loads(path.read_text(encoding="utf-8"))
    return int((((data.get("tier2") or {}).get("metrics") or {}).get("v2_wrong_answer")) or 0)


def _expect(path: Path) -> Dict[str, Any]:
    m = overall_headline_metrics(path)
    m["wrong"] = _wrong(path)
    if m.get("combined_v2") != "8/12" or m["wrong"] != 0:
        raise SystemExit(f"expected 8/12 wrong=0 at {path}, got {m}")
    return m


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out-dir",
        default=str(
            _CORAL / "btrace_outputs" / "baselines" / "registry_r6_scaling_efficiency"
        ),
    )
    parser.add_argument("--skip-rerun", action="store_true")
    parser.add_argument("--skip-large", action="store_true", help="Cap synthetic at 1000")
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
        _CORAL / "btrace_outputs" / "baselines" / "registry_r4_candidate_discovery",
        R5,
        PHASE33,
    ):
        if extra not in protected:
            protected.append(extra)
    before = _snapshot(protected)
    out_root.mkdir(parents=True, exist_ok=True)

    sizes = SIZES if not args.skip_large else (10, 100, 1000)
    scale_root = out_root / "synthetic"
    perf_rows = []
    equiv = {}
    for n in sizes:
        sem = scale_root / f"n_{n}"
        if not (sem / "scale_lab").exists():
            write_dataset(str(sem), ScalingSpec(n_entries=n, seed="registry_r6_scaling_v1"))
        row_on = _profile_size(
            sem, n, {"BTRACE_REGISTRY_INDEX": "ON", "BTRACE_REGISTRY_CACHE": "ON"}
        )
        row_off = _profile_size(
            sem, n, {"BTRACE_REGISTRY_INDEX": "OFF", "BTRACE_REGISTRY_CACHE": "OFF"}
        )
        perf_rows.append({"indexed_cached": row_on, "scan_nocache": row_off})
        equiv[str(n)] = _equivalence_matrix(sem)

    _write_json(out_root / "performance_table.json", {"rows": perf_rows, "sizes": list(sizes)})
    _write_json(out_root / "equivalence_matrix.json", equiv)

    kios_sem = out_root / "kios_semantic"
    kios_prof = _kios_profile(kios_sem)
    _write_json(out_root / "kios_profile.json", kios_prof)

    # Benchmarks: A/B/C with index+cache ON (default after R6), plus OFF ablation
    a_dir = out_root / "A_catalogue_only_existing"
    b_dir = out_root / "B_registry_discovery_existing"
    c_dir = out_root / "C_registry_discovery_registry_template"
    c_off = out_root / "C_ablation_index_cache_off"

    if not args.skip_rerun or not (a_dir / "overall_same_benchmark_summary.json").is_file():
        _run_corrected(
            a_dir,
            discovery_mode=DISCOVERY_CATALOGUE_ONLY,
            materializer_mode=MATERIALIZER_EXISTING,
            semantic_dir=None,
            index_mode="ON",
            cache_mode="ON",
        )
    if not args.skip_rerun or not (b_dir / "overall_same_benchmark_summary.json").is_file():
        _run_corrected(
            b_dir,
            discovery_mode=DISCOVERY_CATALOGUE_PLUS_REGISTRY,
            materializer_mode=MATERIALIZER_EXISTING,
            semantic_dir=kios_sem,
            index_mode="ON",
            cache_mode="ON",
        )
    if not args.skip_rerun or not (c_dir / "overall_same_benchmark_summary.json").is_file():
        _run_corrected(
            c_dir,
            discovery_mode=DISCOVERY_CATALOGUE_PLUS_REGISTRY,
            materializer_mode=MATERIALIZER_REGISTRY,
            semantic_dir=kios_sem,
            index_mode="ON",
            cache_mode="ON",
        )
    if not args.skip_rerun or not (c_off / "overall_same_benchmark_summary.json").is_file():
        _run_corrected(
            c_off,
            discovery_mode=DISCOVERY_CATALOGUE_PLUS_REGISTRY,
            materializer_mode=MATERIALIZER_REGISTRY,
            semantic_dir=kios_sem,
            index_mode="OFF",
            cache_mode="OFF",
        )

    a_m = _expect(a_dir / "overall_same_benchmark_summary.json")
    b_m = _expect(b_dir / "overall_same_benchmark_summary.json")
    c_m = _expect(c_dir / "overall_same_benchmark_summary.json")
    c_off_m = _expect(c_off / "overall_same_benchmark_summary.json")

    id_ac = compare_fingerprints(
        harvest_benchmark_fingerprints(a_dir),
        harvest_benchmark_fingerprints(c_dir),
    )
    id_c_off = compare_fingerprints(
        harvest_benchmark_fingerprints(c_dir),
        harvest_benchmark_fingerprints(c_off),
    )
    id_phase33 = None
    if PHASE33.is_dir():
        id_phase33 = compare_fingerprints(
            harvest_benchmark_fingerprints(a_dir),
            harvest_benchmark_fingerprints(PHASE33),
        )

    all_equiv = all(v.get("identical") for v in equiv.values())
    verdict = "REGISTRY_SCALING_READY"
    if not all_equiv or not id_ac.get("identical") or not id_c_off.get("identical"):
        verdict = "OPTIMIZATION_CHANGED_SEMANTICS"
    elif a_m["combined_v2"] != "8/12" or c_m["wrong"] != 0:
        verdict = "NEEDS_MORE_PERFORMANCE_WORK"

    # Complexity notes from code structure
    complexity = {
        "schema_lookup": "O(1) via (domain,schema[,version]) map",
        "producer_lookup": "O(k) after functor/arity index; k=candidates with matching functor",
        "consumer_lookup": "O(k) after requirement functor index",
        "template_ref_lookup": "O(1) via template_ref map",
        "scan_fallback": "O(n) eligible entries when BTRACE_REGISTRY_INDEX=OFF",
        "n": "eligible semantic entries in domain-relevant index",
        "k": "entries sharing predicate functor/arity in domain",
    }

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "verdict": verdict,
        "default_discovery_unchanged": DISCOVERY_CATALOGUE_ONLY,
        "default_materializer_unchanged": MATERIALIZER_EXISTING,
        "index_default": "ON (internal Registry; semantically transparent)",
        "cache_default": "ON (query cache; semantically transparent)",
        "modes": {"A": a_m, "B": b_m, "C": c_m, "C_index_cache_OFF": c_off_m},
        "identity": {
            "A_vs_C": id_ac,
            "C_ON_vs_OFF": id_c_off,
            "A_vs_phase33": id_phase33,
        },
        "synthetic_equivalence": equiv,
        "performance_rows": perf_rows,
        "kios_profile": kios_prof,
        "complexity": complexity,
        "concurrency": "single-process/single-writer assumption; no locks",
        "persisted_index": "deferred — in-memory rebuild sufficient through 10k",
    }
    _write_json(out_root / "R6_REPORT.json", report)

    # Markdown table
    lines = [
        "# Registry R6 Scaling Efficiency",
        "",
        f"Verdict: **{verdict}**",
        "",
        "| Entries | Schema lookup (ms) | Producer cold | Producer warm | Consumer cold | Consumer warm | Mem peak KiB |",
        "|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for item in perf_rows:
        r = item["indexed_cached"]
        lines.append(
            f"| {r['n_entries']} | {r['schema_lookup_ms']} | {r['producer_cold_ms']} | "
            f"{r['producer_warm_ms']} | {r['consumer_cold_ms']} | {r['consumer_warm_ms']} | "
            f"{r['memory_peak_kib']} |"
        )
    lines.extend(
        [
            "",
            f"A/B/C: {a_m.get('combined_v2')} / {b_m.get('combined_v2')} / {c_m.get('combined_v2')} "
            f"(wrong {a_m.get('wrong')}/{b_m.get('wrong')}/{c_m.get('wrong')})",
            f"A↔C identity: {id_ac.get('n_identical')}/{id_ac.get('n_scenarios')}",
            f"C index/cache ON↔OFF: {id_c_off.get('n_identical')}/{id_c_off.get('n_scenarios')}",
            "",
            "Integration defaults unchanged (catalogue-only, EXISTING_MATERIALIZER).",
            "",
        ]
    )
    (out_root / "R6_SUMMARY.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out_root / "R6_REPORT.md").write_text(
        f"# Registry R6 Report\n\nverdict: **{verdict}**\n\nSee R6_REPORT.json.\n",
        encoding="utf-8",
    )

    _assert_untouched(before)
    print(json.dumps({"verdict": verdict, "A_vs_C": id_ac.get("identical"), "C_ON_OFF": id_c_off.get("identical")}, indent=2))
    return 0 if verdict == "REGISTRY_SCALING_READY" else 1


if __name__ == "__main__":
    raise SystemExit(main())
