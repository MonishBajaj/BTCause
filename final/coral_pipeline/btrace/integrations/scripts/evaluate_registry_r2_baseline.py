#!/usr/bin/env python3
"""Registry R2: behavior semantic knowledge + OFF/PASSIVE corrected-fidelity identity.

Does not wire Registry semantics into BTRACE diagnosis.
Writes to a NEW out root (never phase33 / R0 / R1).

Usage:
  python -m btrace.integrations.scripts.evaluate_registry_r2_baseline \\
    --out-dir coral_pipeline/btrace_outputs/baselines/registry_r2_behavior_knowledge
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
from btrace.shared.state_model import StatePredicate  # noqa: E402
from bt_registry.safety.causal_identity import (  # noqa: E402
    compare_fingerprints,
    harvest_benchmark_fingerprints,
    overall_headline_metrics,
)
from bt_registry.safety.frozen_boundaries import boundary_table  # noqa: E402
from bt_registry.safety.passive_session import open_passive_session  # noqa: E402
from bt_registry.safety.registry_mode import (  # noqa: E402
    MODE_OFF,
    MODE_PASSIVE,
    set_registry_mode,
)
from bt_registry.semantic.api import BehaviorSemanticStore  # noqa: E402
from bt_registry.semantic.import_catalogue import (  # noqa: E402
    KIOS_DOMAIN_ID,
    import_kios_world_catalogue,
)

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


def _audit_frozen_core() -> Dict[str, Any]:
    shared = _CORAL / "btrace" / "shared"
    status: Dict[str, Any] = {"unchanged_expected": True, "files": {}}
    # Content-free existence check + size stamp for report (git may be unavailable)
    for name in FROZEN_SHARED:
        path = shared / name
        status["files"][name] = {
            "exists": path.is_file(),
            "size": path.stat().st_size if path.is_file() else None,
        }
        if not path.is_file():
            status["unchanged_expected"] = False
    return status


def _semantic_population(out_root: Path) -> Dict[str, Any]:
    sem = out_root / "semantic_population"
    report = import_kios_world_catalogue(str(sem), domain_id=KIOS_DOMAIN_ID)
    store = BehaviorSemanticStore(str(sem))
    inv = store.inventory()
    screw = store.get_behavior_knowledge("screw", KIOS_DOMAIN_ID)
    example = screw.to_dict() if screw is not None else None
    pred = StatePredicate(key="is_empty(clampgripper)", value=True)
    t0 = time.perf_counter()
    for _ in range(100):
        store.find_producers(pred, KIOS_DOMAIN_ID)
    prod_ms = (time.perf_counter() - t0) / 100 * 1000
    t0 = time.perf_counter()
    for _ in range(100):
        store.find_consumers(
            StatePredicate(key="hold(left_hand, clampgripper)", value=True),
            KIOS_DOMAIN_ID,
        )
    cons_ms = (time.perf_counter() - t0) / 100 * 1000
    t0 = time.perf_counter()
    for _ in range(100):
        store.get_behavior_knowledge("screw", KIOS_DOMAIN_ID)
    look_ms = (time.perf_counter() - t0) / 100 * 1000
    return {
        "import_report": report.to_dict(),
        "inventory": inv,
        "example_screw": example,
        "performance": {
            "n_entries": inv.get("n_behavior_schemas"),
            "producer_query_ms": round(prod_ms, 4),
            "consumer_query_ms": round(cons_ms, 4),
            "schema_lookup_ms": round(look_ms, 4),
        },
    }


def _report_md(report: Mapping[str, Any]) -> str:
    idn = report.get("off_vs_passive_identity") or {}
    inv = ((report.get("semantic_population") or {}).get("inventory")) or {}
    perf = ((report.get("semantic_population") or {}).get("performance")) or {}
    lines = [
        "# Registry R2 Behavior Knowledge Layer",
        "",
        f"generated_at_utc: {report.get('generated_at_utc')}",
        f"verdict: **{report.get('verdict')}**",
        "",
        "## OFF vs PASSIVE (with semantic poison loaded)",
        "",
        f"- OFF combined v2: {(report.get('modes') or {}).get('OFF', {}).get('combined_v2')}",
        f"- PASSIVE combined v2: {(report.get('modes') or {}).get('PASSIVE', {}).get('combined_v2')}",
        f"- scenario identity identical: {idn.get('identical')}",
        f"- n_identical/n_scenarios: {idn.get('n_identical')}/{idn.get('n_scenarios')}",
        "",
        "## Semantic inventory (KIOS import)",
        "",
        f"- behavior schemas: {inv.get('n_behavior_schemas')}",
        f"- requirements: {inv.get('n_requirements')}",
        f"- provides (ADD): {inv.get('n_provides_add')}",
        f"- deletes: {inv.get('n_deletes')}",
        f"- with parameter roles: {inv.get('n_with_parameter_roles')}",
        f"- with template refs: {inv.get('n_with_template_ref')}",
        "",
        "## Performance baseline",
        "",
        f"- producer_query_ms: {perf.get('producer_query_ms')}",
        f"- consumer_query_ms: {perf.get('consumer_query_ms')}",
        f"- schema_lookup_ms: {perf.get('schema_lookup_ms')}",
        "",
        "## Policy",
        "",
        "R2 adds independent behavior semantic knowledge.",
        "PASSIVE may load it; fed_to_diagnosis must remain false.",
        "No BehaviorKnowledgeProvider. No BTRACE causal consumption.",
        "",
    ]
    return "\n".join(lines) + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out-dir",
        default=str(
            _CORAL / "btrace_outputs" / "baselines" / "registry_r2_behavior_knowledge"
        ),
        help="NEW R2 output root (must not be a protected frozen path)",
    )
    parser.add_argument(
        "--skip-rerun",
        action="store_true",
        help="Reuse existing off/ and passive/ artifact trees if present",
    )
    args = parser.parse_args(argv)

    try:
        out_root = validate_new_benchmark_out_dir(args.out_dir)
    except ProtectedOutputError as exc:
        raise SystemExit(str(exc)) from exc

    protected = protected_paths_for_snapshot()
    # Also protect R0/R1 baselines
    for extra in (
        _CORAL / "btrace_outputs" / "baselines" / "registry_r0_safety_baseline",
        _CORAL / "btrace_outputs" / "baselines" / "registry_r1_information_model",
        PHASE33,
    ):
        if extra not in protected:
            protected.append(extra)
    before = _snapshot(protected)
    out_root.mkdir(parents=True, exist_ok=True)

    pop = _semantic_population(out_root)
    _write_json(out_root / "semantic_population.json", pop)

    off_dir = out_root / "off"
    passive_dir = out_root / "passive"

    with open_passive_session(
        plant_poison_card=True, plant_semantic_poison=True
    ) as passive:
        poison = passive.causal_poison_payload()
        _write_json(out_root / "passive_poison_payload.json", poison)
        _write_json(
            out_root / "passive_safe_reporting_view.json",
            passive.safe_reporting_view(),
        )
        _write_json(
            out_root / "passive_semantic_ids.json",
            {"semantic_ids": list(passive.loaded_semantic_ids)},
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

    off_fp = harvest_benchmark_fingerprints(off_dir)
    passive_fp = harvest_benchmark_fingerprints(passive_dir)
    identity = compare_fingerprints(off_fp, passive_fp)

    phase33_identity = None
    if PHASE33.is_dir():
        phase33_fp = harvest_benchmark_fingerprints(PHASE33)
        phase33_identity = compare_fingerprints(off_fp, phase33_fp)

    # Confirm PASSIVE marker
    marker_path = passive_dir / "registry_r0_mode_marker.json"
    marker = json.loads(marker_path.read_text(encoding="utf-8")) if marker_path.is_file() else {}
    if marker.get("fed_to_diagnosis") is not False:
        raise SystemExit(f"PASSIVE fed_to_diagnosis must be false: {marker}")
    if not marker.get("n_semantic_loaded"):
        raise SystemExit("PASSIVE must load semantic poison entries")

    frozen_audit = _audit_frozen_core()
    verdict = "BEHAVIOR_KNOWLEDGE_LAYER_READY"
    if not identity.get("identical"):
        verdict = "UNSAFE_TO_CONTINUE"
    if off_metrics.get("combined_v2") != "8/12" or passive_metrics.get("combined_v2") != "8/12":
        verdict = "UNSAFE_TO_CONTINUE"

    report = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "verdict": verdict,
        "modes": {"OFF": off_metrics, "PASSIVE": passive_metrics},
        "off_vs_passive_identity": identity,
        "off_vs_phase33_identity": phase33_identity,
        "passive_marker": marker,
        "semantic_population": pop,
        "frozen_core_audit": frozen_audit,
        "boundary_table": boundary_table(),
        "architecture": {
            "ssot": "OPTION_B_DTO_ROUNDTRIP_TO_BehaviorContract",
            "behavior_knowledge_provider": False,
            "fed_to_diagnosis": False,
        },
    }
    _write_json(out_root / "R2_REPORT.json", report)
    (out_root / "R2_REPORT.md").write_text(_report_md(report), encoding="utf-8")
    (out_root / "R2_SUMMARY.md").write_text(
        "\n".join(
            [
                "# Registry R2 Summary",
                "",
                f"Verdict: **{verdict}**",
                "",
                f"| Mode | combined v2 | wrong |",
                f"|---|---|---|",
                f"| OFF | {off_metrics.get('combined_v2')} | {off_metrics.get('wrong', 0)} |",
                f"| PASSIVE | {passive_metrics.get('combined_v2')} | {passive_metrics.get('wrong', 0)} |",
                f"| OFF ↔ PASSIVE | — | identity {identity.get('n_identical')}/{identity.get('n_scenarios')} |",
                "",
                "Behavior semantic layer is Registry-internal only.",
                "No BehaviorKnowledgeProvider. No BTRACE consumption.",
                "",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    _assert_untouched(before)
    print(json.dumps({"verdict": verdict, "identity": identity}, indent=2), flush=True)
    return 0 if verdict == "BEHAVIOR_KNOWLEDGE_LAYER_READY" else 1


if __name__ == "__main__":
    raise SystemExit(main())
