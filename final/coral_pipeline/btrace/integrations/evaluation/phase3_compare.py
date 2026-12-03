"""Phase-3 vs v1 / Phase-1 / Phase-2 comparison.

Behavioral, not a correctness oracle. Does not overwrite earlier baselines.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from btrace.integrations.evaluation.phase1_compare import PHASE1_JSON
from btrace.integrations.evaluation.phase2_compare import (
    CRITICAL_SCENARIOS,
    PHASE2_VS_V1_JSON,
    _hp_for_node,
    _rows_by_scenario,
    harvest_phase2,
    outcome_from_dir,
    outcome_mismatches,
)
from btrace.integrations.evaluation.regression import MODE_COMPARE, compare_baselines
from btrace.integrations.evaluation.v1_baseline import BASELINE_JSON, _load_json

PHASE3_VS_V1_JSON = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase3_vs_v1.json"
)
PHASE3_VS_V1_MD = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase3_vs_v1.md"
)
PHASE3_VS_PHASE1_JSON = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase3_vs_phase1.json"
)
PHASE3_VS_PHASE1_MD = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase3_vs_phase1.md"
)
PHASE3_VS_PHASE2_JSON = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase3_vs_phase2.json"
)
PHASE3_VS_PHASE2_MD = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase3_vs_phase2.md"
)

_COMPARE_FIELDS = (
    "btrace_root_cause",
    "hp_ac1",
    "hp_ac2",
    "responsibility",
    "causal_candidates",
    "causal_edge_count",
    "failure_node_count",
    "mission_outcome",
    "runtime_outcome",
    "btrace_outcome",
    "outcome_alignment",
    "hp_mission_outcome",
    "explainer_mission_outcome",
    "counterfactual_method",
    "counterfactual_root_status",
    "counterfactual_outcome",
    "intervention_taxonomy",
    "unknown_node_count",
    "newly_reachable_count",
)


def _cf_from_row(row: Mapping[str, Any], node_name: Optional[str] = None) -> Dict[str, Any]:
    details = row.get("causal_candidate_details") or []
    chosen = None
    probe = node_name or row.get("btrace_root_cause")
    if probe:
        matched = [d for d in details if d.get("node_name") == probe]
        if matched:
            chosen = matched[0]
    if chosen is None and len(details) == 1:
        chosen = details[0]
    if chosen is None:
        return {
            "counterfactual_method": row.get("counterfactual_method"),
            "counterfactual_root_status": row.get("counterfactual_root_status"),
            "counterfactual_outcome": row.get("counterfactual_outcome"),
            "intervention_taxonomy": row.get("intervention_taxonomy"),
            "unknown_node_count": row.get("unknown_node_count"),
            "newly_reachable_count": row.get("newly_reachable_count"),
            "observed_status": row.get("observed_status"),
            "intervened_status": row.get("intervened_status"),
        }
    return {
        "counterfactual_method": chosen.get("counterfactual_method"),
        "counterfactual_root_status": chosen.get("counterfactual_root_status"),
        "counterfactual_outcome": chosen.get("counterfactual_outcome"),
        "intervention_taxonomy": chosen.get("intervention_taxonomy"),
        "unknown_node_count": chosen.get("unknown_node_count"),
        "newly_reachable_count": chosen.get("newly_reachable_count"),
        "observed_status": chosen.get("observed_status"),
        "intervened_status": chosen.get("intervened_status"),
    }


def _attach_cf_to_suite(suite: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(suite)
    rows = []
    for row in suite.get("rows") or []:
        updated = dict(row)
        artifacts = updated.get("source_artifacts") or updated.get("artifacts_dir")
        updated.update(outcome_from_dir(Path(artifacts) if artifacts else None))
        updated.update(_cf_from_row(updated))
        if updated.get("btrace_outcome") is None:
            updated["btrace_outcome"] = updated.get("mission_outcome")
        rows.append(updated)
    out["rows"] = rows
    return out


def harvest_phase3(
    *,
    tier2_dir: Path,
    fault_suite_dir: Path,
    phase6_dir: Path,
) -> Dict[str, Any]:
    harvest = harvest_phase2(
        tier2_dir=tier2_dir,
        fault_suite_dir=fault_suite_dir,
        phase6_dir=phase6_dir,
    )
    suites = harvest.get("suites") or {}
    return {
        "baseline_id": "btrace-phase3",
        "policy": "structural_counterfactual_only",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "suites": {
            "tier2": _attach_cf_to_suite(suites.get("tier2") or {}),
            "kios_fault_suite": _attach_cf_to_suite(suites.get("kios_fault_suite") or {}),
            "phase6": _attach_cf_to_suite(suites.get("phase6") or {}),
        },
    }


def build_scenario_comparisons(
    left_payload: Mapping[str, Any],
    right_payload: Mapping[str, Any],
    *,
    left_label: str,
    right_label: str,
) -> Dict[str, Any]:
    suites: Dict[str, Any] = {}
    for suite_name in ("tier2", "kios_fault_suite", "phase6"):
        left_rows = _rows_by_scenario((left_payload.get("suites") or {}).get(suite_name) or {})
        right_rows = _rows_by_scenario((right_payload.get("suites") or {}).get(suite_name) or {})
        comparisons = []
        for scenario, left in left_rows.items():
            right = right_rows.get(scenario) or {}
            left_candidates = left.get("causal_candidates") or []
            right_candidates = right.get("causal_candidates") or []
            changed_fields = [
                field for field in _COMPARE_FIELDS if left.get(field) != right.get(field)
            ]
            comparisons.append(
                {
                    "scenario": scenario,
                    f"{left_label}_root_cause": left.get("btrace_root_cause"),
                    f"{right_label}_root_cause": right.get("btrace_root_cause"),
                    f"{left_label}_hp_ac1": left.get("hp_ac1"),
                    f"{right_label}_hp_ac1": right.get("hp_ac1"),
                    f"{left_label}_hp_ac2": left.get("hp_ac2"),
                    f"{right_label}_hp_ac2": right.get("hp_ac2"),
                    f"{left_label}_responsibility": left.get("responsibility"),
                    f"{right_label}_responsibility": right.get("responsibility"),
                    f"{left_label}_candidate_count": len(left_candidates),
                    f"{right_label}_candidate_count": len(right_candidates),
                    f"{left_label}_causal_edge_count": left.get("causal_edge_count"),
                    f"{right_label}_causal_edge_count": right.get("causal_edge_count"),
                    f"{left_label}_failure_node_count": left.get("failure_node_count"),
                    f"{right_label}_failure_node_count": right.get("failure_node_count"),
                    f"{left_label}_mission_outcome": left.get("mission_outcome"),
                    f"{right_label}_mission_outcome": right.get("mission_outcome"),
                    "runtime_outcome": right.get("runtime_outcome"),
                    "btrace_outcome": right.get("btrace_outcome"),
                    "outcome_alignment": right.get("outcome_alignment"),
                    "hp_mission_outcome": right.get("hp_mission_outcome"),
                    "explainer_mission_outcome": right.get("explainer_mission_outcome"),
                    "counterfactual_method": right.get("counterfactual_method"),
                    "counterfactual_root_status": right.get("counterfactual_root_status"),
                    "counterfactual_outcome": right.get("counterfactual_outcome"),
                    "intervention_taxonomy": right.get("intervention_taxonomy"),
                    "unknown_node_count": right.get("unknown_node_count"),
                    "newly_reachable_count": right.get("newly_reachable_count"),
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


def critical_scenario_rows(harvest: Mapping[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for suite_name, suite in (harvest.get("suites") or {}).items():
        by_name = _rows_by_scenario(suite)
        for scenario in CRITICAL_SCENARIOS:
            row = by_name.get(scenario)
            if not row:
                continue
            expected = row.get("expected_root_cause")
            hp = _hp_for_node(row, expected)
            cf = _cf_from_row(row, hp.get("node_name") or expected)
            rows.append(
                {
                    "suite": suite_name,
                    "scenario": scenario,
                    "runtime_outcome": row.get("runtime_outcome"),
                    "btrace_outcome": row.get("btrace_outcome") or row.get("mission_outcome"),
                    "outcome_alignment": row.get("outcome_alignment"),
                    "hp_mission_outcome": row.get("hp_mission_outcome"),
                    "explainer_mission_outcome": row.get("explainer_mission_outcome"),
                    "selected_root_cause": row.get("btrace_root_cause"),
                    "expected_root_cause": expected,
                    "candidate_count": len(row.get("causal_candidates") or []),
                    "hp_probe_node": hp.get("node_name"),
                    "hp_ac1": hp.get("hp_ac1"),
                    "hp_ac2": hp.get("hp_ac2"),
                    "responsibility": hp.get("responsibility"),
                    "hp_source": hp.get("hp_source"),
                    **cf,
                }
            )
    return rows


def format_comparison_md(
    payload: Mapping[str, Any],
    comparison: Mapping[str, Any],
    *,
    title: str,
    left_label: str,
    right_label: str,
) -> str:
    lines = [
        f"# {title}",
        "",
        "Behavioral comparison only. Differences are not labelled improvements or regressions.",
        "",
        f"generated_at_utc: {payload.get('generated_at_utc')}",
        "",
        "Phase 3 measures structural counterfactuals only. It does not add action effects, "
        "world replay, or behavior contracts.",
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
                f"| scenario | {left_label} RC | {right_label} RC | "
                f"{left_label} AC1 | {right_label} AC1 | {left_label} AC2 | {right_label} AC2 | "
                f"CF method | CF root | CF φ | taxonomy | unknown | reachable | changed |",
                "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
            ]
        )
        for row in suite.get("comparisons") or []:
            lines.append(
                "| {scenario} | {lrc} | {rrc} | {lac1} | {rac1} | {lac2} | {rac2} | "
                "{method} | {cf_root} | {cf_out} | {tax} | {unk} | {reach} | {changed} |".format(
                    scenario=row.get("scenario"),
                    lrc=row.get(f"{left_label}_root_cause"),
                    rrc=row.get(f"{right_label}_root_cause"),
                    lac1=row.get(f"{left_label}_hp_ac1"),
                    rac1=row.get(f"{right_label}_hp_ac1"),
                    lac2=row.get(f"{left_label}_hp_ac2"),
                    rac2=row.get(f"{right_label}_hp_ac2"),
                    method=row.get("counterfactual_method"),
                    cf_root=row.get("counterfactual_root_status"),
                    cf_out=row.get("counterfactual_outcome"),
                    tax=row.get("intervention_taxonomy"),
                    unk=row.get("unknown_node_count"),
                    reach=row.get("newly_reachable_count"),
                    changed=row.get("changed"),
                )
            )
        lines.append("")

    lines.extend(["## Critical scenarios", ""])
    crit = payload.get("critical_scenarios") or []
    if not crit:
        lines.append("(none harvested)")
    else:
        lines.extend(
            [
                "| suite | scenario | runtime | btrace | selected RC | probe | AC1 | AC2 | "
                "CF method | CF root | CF φ | taxonomy | unknown | reachable |",
                "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
            ]
        )
        for row in crit:
            lines.append(
                "| {suite} | {scenario} | {runtime_outcome} | {btrace_outcome} | "
                "{selected_root_cause} | {hp_probe_node} | {hp_ac1} | {hp_ac2} | "
                "{counterfactual_method} | {counterfactual_root_status} | "
                "{counterfactual_outcome} | {intervention_taxonomy} | "
                "{unknown_node_count} | {newly_reachable_count} |".format(**row)
            )
        lines.append("")

    lines.extend(["## runtime_outcome != btrace_outcome", ""])
    mismatches = payload.get("outcome_mismatches") or []
    if not mismatches:
        lines.append("None.")
    else:
        lines.extend(
            [
                "| suite | scenario | runtime | btrace | policy | source |",
                "|---|---|---|---|---|---|",
            ]
        )
        for row in mismatches:
            lines.append(
                "| {suite} | {scenario} | {runtime_outcome} | {btrace_outcome} | "
                "{outcome_policy} | {outcome_source} |".format(**row)
            )
        lines.append("")
    lines.append("")
    return "\n".join(lines) + "\n"


def _write_pair(
    *,
    left: Mapping[str, Any],
    right: Mapping[str, Any],
    json_path: Path,
    md_path: Path,
    baseline_id: str,
    title: str,
    left_label: str,
    right_label: str,
    left_path: Optional[Path] = None,
) -> Dict[str, Any]:
    comparator = compare_baselines(left, right, mode=MODE_COMPARE)
    comparisons = build_scenario_comparisons(
        left, right, left_label=left_label, right_label=right_label
    )
    payload = {
        "baseline_id": baseline_id,
        "policy": "behavioral_comparison_not_correctness",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "left_baseline": str(left_path) if left_path else left.get("baseline_id"),
        "do_not_overwrite_v1": True,
        "do_not_overwrite_phase1": True,
        "do_not_overwrite_phase2": True,
        "suites": right.get("suites"),
        "comparisons": comparisons,
        "critical_scenarios": critical_scenario_rows(right),
        "outcome_mismatches": outcome_mismatches(right),
        "comparator": {
            "ok": comparator.get("ok"),
            "summary": comparator.get("summary"),
            "changed": comparator.get("changed"),
            "missing": comparator.get("missing"),
            "added": comparator.get("added"),
            "warnings": comparator.get("warnings"),
            "failures": comparator.get("failures"),
        },
        "pytest": right.get("pytest") or {},
        "note": (
            "Phase 3 measured structural counterfactual recomputation only. "
            "UNKNOWN roots on early-sequence repairs are expected; they are not "
            "fabricated as SUCCESS."
        ),
    }
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    md_path.write_text(
        format_comparison_md(
            payload, comparisons, title=title, left_label=left_label, right_label=right_label
        ),
        encoding="utf-8",
    )
    return payload


def write_phase3_comparisons(
    phase3_harvest: Mapping[str, Any],
    *,
    v1_path: Path = BASELINE_JSON,
    phase1_path: Path = PHASE1_JSON,
    phase2_path: Path = PHASE2_VS_V1_JSON,
    vs_v1_json: Path = PHASE3_VS_V1_JSON,
    vs_v1_md: Path = PHASE3_VS_V1_MD,
    vs_phase1_json: Path = PHASE3_VS_PHASE1_JSON,
    vs_phase1_md: Path = PHASE3_VS_PHASE1_MD,
    vs_phase2_json: Path = PHASE3_VS_PHASE2_JSON,
    vs_phase2_md: Path = PHASE3_VS_PHASE2_MD,
) -> Dict[str, Any]:
    v1 = _load_json(v1_path)
    phase1 = _load_json(phase1_path)
    phase2 = _load_json(phase2_path)
    vs_v1 = _write_pair(
        left=v1,
        right=phase3_harvest,
        json_path=vs_v1_json,
        md_path=vs_v1_md,
        baseline_id="phase3-vs-v1",
        title="Phase 3 vs BTRACE-v1",
        left_label="v1",
        right_label="phase3",
        left_path=v1_path,
    )
    vs_phase1 = _write_pair(
        left=phase1,
        right=phase3_harvest,
        json_path=vs_phase1_json,
        md_path=vs_phase1_md,
        baseline_id="phase3-vs-phase1",
        title="Phase 3 vs Phase 1",
        left_label="phase1",
        right_label="phase3",
        left_path=phase1_path,
    )
    vs_phase2 = _write_pair(
        left=phase2,
        right=phase3_harvest,
        json_path=vs_phase2_json,
        md_path=vs_phase2_md,
        baseline_id="phase3-vs-phase2",
        title="Phase 3 vs Phase 2",
        left_label="phase2",
        right_label="phase3",
        left_path=phase2_path,
    )
    return {"vs_v1": vs_v1, "vs_phase1": vs_phase1, "vs_phase2": vs_phase2}
