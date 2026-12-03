"""Phase-1 vs BTRACE-v1 comparison (behavioral, not a correctness oracle)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from btrace.integrations.evaluation.regression import MODE_COMPARE, compare_baselines
from btrace.integrations.evaluation.v1_baseline import (
    BASELINE_JSON,
    CATALOGUE_PHASE1,
    _hp_from_step4,
    _load_json,
    _node_name,
    _step_paths,
    empty_row,
    harvest_kios_fault_suite,
    harvest_tier2,
)

PHASE1_JSON = Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase1_vs_v1.json"
PHASE1_MD = Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase1_vs_v1.md"

_COMPARE_FIELDS = (
    "btrace_root_cause",
    "hp_ac1",
    "hp_ac2",
    "responsibility",
    "causal_candidates",
    "causal_edge_count",
    "failure_node_count",
    "mission_outcome",
)


def wiring_from_dir(scenario_dir: Optional[Path]) -> Dict[str, Any]:
    empty = {
        "explicit_root_used": None,
        "dag_used": None,
        "find_root_cause_reachable": None,
        "root_node_name": None,
        "root_source": None,
    }
    if scenario_dir is None:
        return empty
    step0 = Path(scenario_dir) / "step0_metadata.json"
    if not step0.is_file():
        return empty
    meta = _load_json(step0)
    source = meta.get("root_source")
    return {
        "explicit_root_used": source == "EXPLICIT_ROOT",
        "dag_used": bool(meta.get("hp_dag_passed")),
        "find_root_cause_reachable": meta.get("find_root_cause_reachable"),
        "root_node_name": meta.get("root_node_name"),
        "root_source": source,
    }


def _rows_by_scenario(suite: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for row in suite.get("rows") or []:
        name = row.get("scenario")
        if name is None:
            continue
        out[str(name)] = dict(row)
    return out


def harvest_phase6_from_btrace_dirs(
    run_dir: Path,
    catalogue_path: Path = CATALOGUE_PHASE1,
) -> Dict[str, Any]:
    """Harvest Phase-6 catalogue BTRACE re-runs (no repair loop)."""
    catalogue = {}
    if catalogue_path.is_file():
        cat = _load_json(catalogue_path)
        catalogue = {s["id"]: s for s in cat.get("scenarios") or []}
    runs_path = run_dir / "phase6_btrace_runs.json"
    runs = _load_json(runs_path) if runs_path.is_file() else {"scenarios": []}
    run_by_id = {r["scenario"]: r for r in runs.get("scenarios") or []}

    rows: List[Dict[str, Any]] = []
    for scenario_id, cat in catalogue.items():
        scenario_dir = run_dir / scenario_id
        step3_path, step4_path = _step_paths(scenario_dir)
        step4 = _load_json(step4_path) if step4_path else None
        payload3 = _load_json(step3_path) if step3_path else {}
        fail_n = len(payload3.get("failure_nodes") or []) if payload3 else None
        edge_n = len(payload3.get("graph_edges") or []) if payload3 else None
        run_meta = run_by_id.get(scenario_id) or {}
        btrace_root = _node_name(run_meta.get("btrace_root_cause"))
        if btrace_root is None and step4:
            # fall back to explainer-selected name if the run index omitted it
            btrace_root = _node_name(
                ((step4.get("explanation") or {}) if isinstance(step4, dict) else {}).get(
                    "root_cause"
                )
            )
        hp = _hp_from_step4(step4, btrace_root)
        expected = cat.get("ground_truth_node")
        tip = _node_name(run_meta.get("tip_root_cause"))
        wiring = wiring_from_dir(scenario_dir if scenario_dir.is_dir() else None)
        rows.append(
            empty_row(
                scenario_id,
                fault_type=cat.get("class") or cat.get("operator"),
                expected_root_cause=expected,
                btrace_root_cause=btrace_root,
                btrace_available=btrace_root is not None,
                btrace_match=(btrace_root == expected) if expected else None,
                tip_root_cause=tip,
                tip_match=(tip == expected) if expected else None,
                mission_outcome=run_meta.get("mission_outcome"),
                tick_count=run_meta.get("tick_count"),
                failure_node_count=fail_n,
                causal_edge_count=edge_n,
                source_artifacts=str(scenario_dir) if scenario_dir.is_dir() else None,
                **hp,
                **wiring,
            )
        )
    return {
        "backend": "btrace_rerun_no_repair_loop",
        "reproducible": True,
        "source": str(run_dir.resolve()),
        "harvested": True,
        "rows": rows,
        "note": (
            "Phase-1 re-run of catalogue mutations through BTRACE only. "
            "Repair-loop success rates are not re-measured."
        ),
    }


def _attach_wiring_to_suite(suite: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(suite)
    rows = []
    for row in suite.get("rows") or []:
        updated = dict(row)
        artifacts = row.get("source_artifacts") or row.get("artifacts_dir")
        updated.update(wiring_from_dir(Path(artifacts) if artifacts else None))
        rows.append(updated)
    out["rows"] = rows
    return out


def build_scenario_comparisons(
    v1_payload: Mapping[str, Any],
    phase1_payload: Mapping[str, Any],
) -> Dict[str, Any]:
    suites: Dict[str, Any] = {}
    for suite_name in ("tier2", "kios_fault_suite", "phase6"):
        v1_rows = _rows_by_scenario((v1_payload.get("suites") or {}).get(suite_name) or {})
        p1_rows = _rows_by_scenario((phase1_payload.get("suites") or {}).get(suite_name) or {})
        comparisons = []
        for scenario, v1 in v1_rows.items():
            p1 = p1_rows.get(scenario) or {}
            v1_candidates = v1.get("causal_candidates") or []
            p1_candidates = p1.get("causal_candidates") or []
            changed_fields = []
            for field in _COMPARE_FIELDS:
                if v1.get(field) != p1.get(field):
                    changed_fields.append(field)
            comparisons.append(
                {
                    "scenario": scenario,
                    "v1_root_cause": v1.get("btrace_root_cause"),
                    "phase1_root_cause": p1.get("btrace_root_cause"),
                    "v1_hp_ac1": v1.get("hp_ac1"),
                    "phase1_hp_ac1": p1.get("hp_ac1"),
                    "v1_hp_ac2": v1.get("hp_ac2"),
                    "phase1_hp_ac2": p1.get("hp_ac2"),
                    "v1_responsibility": v1.get("responsibility"),
                    "phase1_responsibility": p1.get("responsibility"),
                    "v1_candidate_count": len(v1_candidates),
                    "phase1_candidate_count": len(p1_candidates),
                    "v1_causal_edge_count": v1.get("causal_edge_count"),
                    "phase1_causal_edge_count": p1.get("causal_edge_count"),
                    "v1_failure_node_count": v1.get("failure_node_count"),
                    "phase1_failure_node_count": p1.get("failure_node_count"),
                    "explicit_root_used": p1.get("explicit_root_used"),
                    "dag_used": p1.get("dag_used"),
                    "find_root_cause_reachable": p1.get("find_root_cause_reachable"),
                    "changed": bool(changed_fields),
                    "changed_fields": changed_fields,
                }
            )
        suites[suite_name] = {
            "comparisons": comparisons,
            "n_changed": sum(1 for c in comparisons if c["changed"]),
            "n_scenarios": len(comparisons),
        }
    return suites


def format_phase1_md(
    payload: Mapping[str, Any],
    comparison: Mapping[str, Any],
) -> str:
    lines = [
        "# Phase 1 vs BTRACE-v1",
        "",
        "Behavioral comparison only. Differences are not labelled improvements or regressions.",
        "",
        f"generated_at_utc: {payload.get('generated_at_utc')}",
        "",
        "Mission-outcome algorithm was not redesigned in Phase 1. "
        "The generic status accessor is used to read the explicitly supplied root.",
        "",
    ]
    cmp_result = payload.get("comparator") or {}
    lines.append(
        f"Comparator (compare mode): ok={cmp_result.get('ok')} "
        f"changed={((cmp_result.get('summary') or {}).get('n_changed'))} "
        f"missing={((cmp_result.get('summary') or {}).get('n_missing'))}"
    )
    lines.append("")
    for suite_name, suite in (comparison.get("suites") or comparison).items():
        if not isinstance(suite, dict) or "comparisons" not in suite:
            continue
        lines.extend(
            [
                f"## {suite_name}",
                "",
                f"changed {suite.get('n_changed')}/{suite.get('n_scenarios')}",
                "",
                "| scenario | v1 RC | phase1 RC | v1 AC1 | p1 AC1 | v1 AC2 | p1 AC2 | "
                "v1 resp | p1 resp | v1 cand | p1 cand | v1 edges | p1 edges | "
                "explicit root | dag | changed |",
                "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
            ]
        )
        for row in suite.get("comparisons") or []:
            lines.append(
                "| {scenario} | {v1_root_cause} | {phase1_root_cause} | {v1_hp_ac1} | "
                "{phase1_hp_ac1} | {v1_hp_ac2} | {phase1_hp_ac2} | {v1_responsibility} | "
                "{phase1_responsibility} | {v1_candidate_count} | {phase1_candidate_count} | "
                "{v1_causal_edge_count} | {phase1_causal_edge_count} | {explicit_root_used} | "
                "{dag_used} | {changed} |".format(**{k: row.get(k) for k in row})
            )
        lines.append("")
    return "\n".join(lines) + "\n"


def write_phase1_vs_v1(
    phase1_harvest: Mapping[str, Any],
    *,
    v1_path: Path = BASELINE_JSON,
    json_path: Path = PHASE1_JSON,
    md_path: Path = PHASE1_MD,
) -> Dict[str, Any]:
    v1 = _load_json(v1_path)
    comparator = compare_baselines(v1, phase1_harvest, mode=MODE_COMPARE)
    comparisons = build_scenario_comparisons(v1, phase1_harvest)
    payload = {
        "baseline_id": "phase1-vs-v1",
        "policy": "behavioral_comparison_not_correctness",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "v1_baseline": str(v1_path),
        "do_not_overwrite_v1": True,
        "suites": phase1_harvest.get("suites"),
        "comparisons": comparisons,
        "comparator": {
            "ok": comparator.get("ok"),
            "summary": comparator.get("summary"),
            "changed": comparator.get("changed"),
            "missing": comparator.get("missing"),
            "added": comparator.get("added"),
            "warnings": comparator.get("warnings"),
            "failures": comparator.get("failures"),
        },
        "pytest": phase1_harvest.get("pytest") or {},
        "note": (
            "Phase 1 measured representation/wiring only. "
            "Do not treat field changes as scientific improvements."
        ),
    }
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    md_path.write_text(format_phase1_md(payload, comparisons), encoding="utf-8")
    return payload


def harvest_phase1(
    *,
    tier2_dir: Path,
    fault_suite_dir: Path,
    phase6_dir: Path,
) -> Dict[str, Any]:
    tier2 = _attach_wiring_to_suite(harvest_tier2(tier2_dir))
    fault = _attach_wiring_to_suite(harvest_kios_fault_suite(fault_suite_dir))
    phase6 = harvest_phase6_from_btrace_dirs(phase6_dir)
    return {
        "baseline_id": "btrace-phase1",
        "policy": "representation_and_wiring_only",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "suites": {
            "tier2": tier2,
            "kios_fault_suite": fault,
            "phase6": phase6,
        },
    }
