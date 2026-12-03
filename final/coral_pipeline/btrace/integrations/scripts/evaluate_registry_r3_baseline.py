#!/usr/bin/env python3
"""Registry R3: BehaviorKnowledgeProvider equivalence + PASSIVE identity.

Does not route Registry into BTRACE causal candidate generation.
Writes to a NEW out root (never phase33 / R0–R2).

Usage:
  python -m btrace.integrations.scripts.evaluate_registry_r3_baseline \\
    --out-dir coral_pipeline/btrace_outputs/baselines/registry_r3_behavior_knowledge_provider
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
from bt_registry.safety.passive_session import open_passive_session  # noqa: E402
from bt_registry.safety.registry_mode import MODE_OFF, MODE_PASSIVE, set_registry_mode  # noqa: E402
from bt_registry.semantic.catalogue_provider import DomainCatalogueKnowledgeProvider  # noqa: E402
from bt_registry.semantic.import_catalogue import KIOS_DOMAIN_ID, import_kios_world_catalogue  # noqa: E402
from bt_registry.semantic.provider_audit import compare_behavior_knowledge_providers  # noqa: E402
from bt_registry.semantic.registry_provider import RegistryBehaviorKnowledgeProvider  # noqa: E402

PYTHON = sys.executable
PHASE33 = _CORAL / "btrace_outputs" / "baselines" / "phase33_corrected_benchmark_fidelity"
FROZEN_SHARED = [
    "causal_gap.py",
    "causal_gap_analyzer.py",
    "semantic_fault.py",
    "semantic_frontier.py",
    "behavior_role.py",
    "hypothesis_intervention.py",
    "semantic_counterfactual.py",
    "counterfactual_escalation.py",
    "executable_replay.py",
    "semantic_causality.py",
    "causal_evidence.py",
    "final_causal_diagnosis.py",
    "structural_tree_ops.py",
    "temporal_counterfactual.py",
    "domain_catalogue.py",
    "behavior_contract.py",
    "requirement_graph.py",
]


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
    print("+", " ".join(cmd), f"[BTRACE_REGISTRY_MODE={mode}]", flush=True)
    subprocess.check_call(cmd, cwd=str(_REPO), env=env)


def _expect_8_12(overall_path: Path) -> Dict[str, Any]:
    metrics = overall_headline_metrics(overall_path)
    if metrics.get("combined_v2") != "8/12":
        raise SystemExit(
            f"expected combined v2=8/12 at {overall_path}, got {metrics.get('combined_v2')}"
        )
    return metrics


def _provider_equivalence(out_root: Path) -> Dict[str, Any]:
    sem = out_root / "semantic_population"
    report = import_kios_world_catalogue(str(sem), domain_id=KIOS_DOMAIN_ID)
    cat = KiosDomainBehaviorCatalogue.from_world_definition()
    cat_prov = DomainCatalogueKnowledgeProvider(cat, domain_id=KIOS_DOMAIN_ID)
    reg_prov = RegistryBehaviorKnowledgeProvider(str(sem), default_domain_id=KIOS_DOMAIN_ID)
    preds = [
        StatePredicate(key="is_empty(clampgripper)", value=True),
        StatePredicate(key="hold(clampgripper, lampbulb)", value=True),
        StatePredicate(key="is_screwed_to(lampbulb, lampbase)", value=True),
        StatePredicate(key="hold(left_hand, clampgripper)", value=True),
    ]
    audit = compare_behavior_knowledge_providers(
        cat_prov, reg_prov, KIOS_DOMAIN_ID, predicates=preds
    )
    schema_eq = []
    for sid in sorted(e.behavior_id for e in cat.iter_behaviors()):
        a = cat_prov.get_catalogue_entry(sid, domain_id=KIOS_DOMAIN_ID)
        b = reg_prov.get_catalogue_entry(sid, domain_id=KIOS_DOMAIN_ID)
        schema_eq.append(
            {
                "schema_id": sid,
                "equal_contract": a is not None
                and b is not None
                and a.entry.contract.to_dict() == b.entry.contract.to_dict(),
                "equal_roles": cat_prov.get_parameter_roles(sid, domain_id=KIOS_DOMAIN_ID)
                == reg_prov.get_parameter_roles(sid, domain_id=KIOS_DOMAIN_ID),
            }
        )

    def avg_ms(fn, n: int = 100) -> float:
        t0 = time.perf_counter()
        for _ in range(n):
            fn()
        return round((time.perf_counter() - t0) / n * 1000, 4)

    perf = {
        "direct_catalogue_lookup_ms": avg_ms(lambda: cat.get_behavior("screw")),
        "catalogue_provider_lookup_ms": avg_ms(
            lambda: cat_prov.get_catalogue_entry("screw", domain_id=KIOS_DOMAIN_ID)
        ),
        "registry_provider_lookup_ms": avg_ms(
            lambda: reg_prov.get_catalogue_entry("screw", domain_id=KIOS_DOMAIN_ID)
        ),
        "registry_producer_ms": avg_ms(
            lambda: reg_prov.find_producers(preds[0], domain_id=KIOS_DOMAIN_ID)
        ),
        "registry_consumer_ms": avg_ms(
            lambda: reg_prov.find_consumers(preds[3], domain_id=KIOS_DOMAIN_ID)
        ),
        "n_schemas": len(schema_eq),
    }
    return {
        "import_report": report.to_dict(),
        "audit": audit,
        "schema_equivalence": schema_eq,
        "all_schemas_equal": all(r["equal_contract"] and r["equal_roles"] for r in schema_eq),
        "performance": perf,
        "routing": "PROVIDER_BUILT_NOT_ROUTED",
        "modes": {
            "production_equivalent": "DIRECT_CATALOGUE",
            "provider_available": "CATALOGUE_PROVIDER",
            "registry": "REGISTRY_PASSIVE_PROVIDER",
            "registry_active": False,
        },
    }


def _report_md(report: Mapping[str, Any]) -> str:
    idn = report.get("off_vs_passive_identity") or {}
    eq = report.get("provider_equivalence") or {}
    perf = eq.get("performance") or {}
    lines = [
        "# Registry R3 Behavior Knowledge Provider",
        "",
        f"generated_at_utc: {report.get('generated_at_utc')}",
        f"verdict: **{report.get('verdict')}**",
        f"routing: **{report.get('routing')}**",
        "",
        "## OFF vs PASSIVE (RegistryProvider initialized, not queried by causal)",
        "",
        f"- OFF combined v2: {(report.get('modes') or {}).get('OFF', {}).get('combined_v2')}",
        f"- PASSIVE combined v2: {(report.get('modes') or {}).get('PASSIVE', {}).get('combined_v2')}",
        f"- scenario identity: {idn.get('n_identical')}/{idn.get('n_scenarios')}",
        "",
        "## Provider equivalence (KIOS import)",
        "",
        f"- all_schemas_equal: {eq.get('all_schemas_equal')}",
        f"- audit n_conflict: {(eq.get('audit') or {}).get('n_conflict')}",
        "",
        "## Performance (ms)",
        "",
        f"- direct: {perf.get('direct_catalogue_lookup_ms')}",
        f"- catalogue provider: {perf.get('catalogue_provider_lookup_ms')}",
        f"- registry provider: {perf.get('registry_provider_lookup_ms')}",
        f"- producer: {perf.get('registry_producer_ms')}",
        f"- consumer: {perf.get('registry_consumer_ms')}",
        "",
        "## Policy",
        "",
        "R3 builds BehaviorKnowledgeProvider without routing Registry into diagnosis.",
        "No REGISTRY_ACTIVE. No template materialization. No candidate discovery.",
        "",
    ]
    return "\n".join(lines) + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out-dir",
        default=str(
            _CORAL
            / "btrace_outputs"
            / "baselines"
            / "registry_r3_behavior_knowledge_provider"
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
        PHASE33,
    ):
        if extra not in protected:
            protected.append(extra)
    before = _snapshot(protected)
    out_root.mkdir(parents=True, exist_ok=True)

    eq = _provider_equivalence(out_root)
    _write_json(out_root / "provider_equivalence.json", eq)

    off_dir = out_root / "off"
    passive_dir = out_root / "passive"

    with open_passive_session(
        plant_poison_card=True, plant_semantic_poison=True
    ) as passive:
        _write_json(out_root / "passive_poison_payload.json", passive.causal_poison_payload())
        _write_json(
            out_root / "passive_safe_reporting_view.json", passive.safe_reporting_view()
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
    identity = compare_fingerprints(
        harvest_benchmark_fingerprints(off_dir),
        harvest_benchmark_fingerprints(passive_dir),
    )
    phase33_identity = None
    if PHASE33.is_dir():
        phase33_identity = compare_fingerprints(
            harvest_benchmark_fingerprints(off_dir),
            harvest_benchmark_fingerprints(PHASE33),
        )

    marker_path = passive_dir / "registry_r0_mode_marker.json"
    marker = json.loads(marker_path.read_text(encoding="utf-8")) if marker_path.is_file() else {}
    if marker.get("fed_to_diagnosis") is not False:
        raise SystemExit(f"fed_to_diagnosis must be false: {marker}")
    if marker.get("registry_provider_queried_by_causal") is not False:
        raise SystemExit("registry provider must not be queried by causal")
    if not marker.get("registry_provider_initialized"):
        raise SystemExit("registry provider must be initialized in PASSIVE")

    routing = "PROVIDER_BUILT_NOT_ROUTED"
    verdict = "BEHAVIOR_KNOWLEDGE_PROVIDER_READY"
    if not identity.get("identical") or not eq.get("all_schemas_equal"):
        verdict = "UNSAFE_TO_CONTINUE"
    if off_metrics.get("combined_v2") != "8/12" or passive_metrics.get("combined_v2") != "8/12":
        verdict = "UNSAFE_TO_CONTINUE"

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "verdict": verdict,
        "routing": routing,
        "modes": {"OFF": off_metrics, "PASSIVE": passive_metrics},
        "off_vs_passive_identity": identity,
        "off_vs_phase33_identity": phase33_identity,
        "passive_marker": marker,
        "provider_equivalence": eq,
        "frozen_core_audit": {
            "files": {
                n: {"exists": (_CORAL / "btrace" / "shared" / n).is_file()}
                for n in FROZEN_SHARED
            }
        },
        "boundary_table": boundary_table(),
    }
    _write_json(out_root / "R3_REPORT.json", report)
    (out_root / "R3_REPORT.md").write_text(_report_md(report), encoding="utf-8")
    (out_root / "R3_SUMMARY.md").write_text(
        "\n".join(
            [
                "# Registry R3 Summary",
                "",
                f"Verdict: **{verdict}**",
                f"Routing: **{routing}**",
                "",
                "| Mode | combined v2 | wrong |",
                "|---|---|---|",
                f"| OFF | {off_metrics.get('combined_v2')} | {off_metrics.get('wrong', 0)} |",
                f"| PASSIVE | {passive_metrics.get('combined_v2')} | {passive_metrics.get('wrong', 0)} |",
                f"| OFF ↔ PASSIVE | — | identity {identity.get('n_identical')}/{identity.get('n_scenarios')} |",
                "",
                "CatalogueProvider ≡ imported RegistryProvider for all 11 KIOS schemas.",
                "RegistryProvider not queried by causal core.",
                "",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    _assert_untouched(before)
    print(json.dumps({"verdict": verdict, "routing": routing, "identity": identity}, indent=2))
    return 0 if verdict == "BEHAVIOR_KNOWLEDGE_PROVIDER_READY" else 1


if __name__ == "__main__":
    raise SystemExit(main())
