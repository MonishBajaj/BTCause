"""Phase-2 vs BTRACE-v1 and Phase-2 vs Phase-1 comparison.

Behavioral, not a correctness oracle. Does not overwrite v1 or Phase-1 artifacts.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from btrace.integrations.evaluation.phase1_compare import (
    PHASE1_JSON,
    harvest_phase1,
)
from btrace.integrations.evaluation.regression import MODE_COMPARE, compare_baselines
from btrace.integrations.evaluation.v1_baseline import BASELINE_JSON, _load_json

PHASE2_VS_V1_JSON = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase2_vs_v1.json"
)
PHASE2_VS_V1_MD = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase2_vs_v1.md"
)
PHASE2_VS_PHASE1_JSON = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase2_vs_phase1.json"
)
PHASE2_VS_PHASE1_MD = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase2_vs_phase1.md"
)

CRITICAL_SCENARIOS = (
    "block_change_tool",
    "block_pick_up",
    "block_screw",
    "null_effect_screw",
    "remove_hold_default_t0",
    "delete_change_tool_branch",
    "wrong_gripper_param",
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
)


def outcome_from_dir(scenario_dir: Optional[Path]) -> Dict[str, Any]:
    empty = {
        "runtime_outcome": None,
        "btrace_outcome": None,
        "outcome_alignment": None,
        "outcome_policy": None,
        "outcome_source": None,
        "hp_mission_outcome": None,
        "explainer_mission_outcome": None,
    }
    if scenario_dir is None:
        return empty
    step0 = Path(scenario_dir) / "step0_metadata.json"
    if not step0.is_file():
        return empty
    meta = _load_json(step0)
    return {
        "runtime_outcome": meta.get("runtime_outcome"),
        "btrace_outcome": meta.get("btrace_outcome"),
        "outcome_alignment": meta.get("outcome_alignment"),
        "outcome_policy": meta.get("outcome_policy"),
        "outcome_source": meta.get("outcome_source"),
        "hp_mission_outcome": meta.get("hp_mission_outcome"),
        "explainer_mission_outcome": meta.get("explainer_mission_outcome"),
    }


def _rows_by_scenario(suite: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for row in suite.get("rows") or []:
        name = row.get("scenario")
        if name is None:
            continue
        out[str(name)] = dict(row)
    return out


def _attach_outcome_to_suite(suite: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(suite)
    rows = []
    for row in suite.get("rows") or []:
        updated = dict(row)
        artifacts = row.get("source_artifacts") or row.get("artifacts_dir")
        updated.update(outcome_from_dir(Path(artifacts) if artifacts else None))
        if updated.get("btrace_outcome") is None:
            updated["btrace_outcome"] = updated.get("mission_outcome")
        if updated.get("hp_mission_outcome") is None:
            updated["hp_mission_outcome"] = updated.get("btrace_outcome")
        if updated.get("explainer_mission_outcome") is None:
            updated["explainer_mission_outcome"] = updated.get("mission_outcome")
        rows.append(updated)
    out["rows"] = rows
    return out


def harvest_phase2(
    *,
    tier2_dir: Path,
    fault_suite_dir: Path,
    phase6_dir: Path,
) -> Dict[str, Any]:
    harvest = harvest_phase1(
        tier2_dir=tier2_dir,
        fault_suite_dir=fault_suite_dir,
        phase6_dir=phase6_dir,
    )
    suites = harvest.get("suites") or {}
    return {
        "baseline_id": "btrace-phase2",
        "policy": "canonical_mission_outcome_only",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "suites": {
            "tier2": _attach_outcome_to_suite(suites.get("tier2") or {}),
            "kios_fault_suite": _attach_outcome_to_suite(suites.get("kios_fault_suite") or {}),
            "phase6": _attach_outcome_to_suite(suites.get("phase6") or {}),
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
                    "explicit_root_used": right.get("explicit_root_used"),
                    "dag_used": right.get("dag_used"),
                    "find_root_cause_reachable": right.get("find_root_cause_reachable"),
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


def _hp_for_node(row: Mapping[str, Any], node_name: Optional[str]) -> Dict[str, Any]:
    details = row.get("causal_candidate_details") or []
    if node_name:
        matched = [d for d in details if d.get("node_name") == node_name]
        if matched:
            chosen = matched[0]
            return {
                "node_name": chosen.get("node_name"),
                "hp_ac1": chosen.get("ac1_passed"),
                "hp_ac2": chosen.get("ac2_passed"),
                "responsibility": chosen.get("responsibility"),
                "hp_source": "expected_or_selected",
            }
    selected = row.get("btrace_root_cause")
    if selected:
        matched = [d for d in details if d.get("node_name") == selected]
        if matched:
            chosen = matched[0]
            return {
                "node_name": chosen.get("node_name"),
                "hp_ac1": chosen.get("ac1_passed"),
                "hp_ac2": chosen.get("ac2_passed"),
                "responsibility": chosen.get("responsibility"),
                "hp_source": "selected_root_cause",
            }
    return {
        "node_name": selected,
        "hp_ac1": row.get("hp_ac1"),
        "hp_ac2": row.get("hp_ac2"),
        "responsibility": row.get("responsibility"),
        "hp_source": row.get("hp_source"),
    }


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
                }
            )
    return rows


def outcome_mismatches(harvest: Mapping[str, Any]) -> List[Dict[str, Any]]:
    mismatches: List[Dict[str, Any]] = []
    for suite_name, suite in (harvest.get("suites") or {}).items():
        for row in suite.get("rows") or []:
            runtime = row.get("runtime_outcome")
            btrace = row.get("btrace_outcome") or row.get("mission_outcome")
            if runtime is None or btrace is None:
                continue
            if runtime != btrace:
                mismatches.append(
                    {
                        "suite": suite_name,
                        "scenario": row.get("scenario"),
                        "runtime_outcome": runtime,
                        "btrace_outcome": btrace,
                        "outcome_policy": row.get("outcome_policy"),
                        "outcome_source": row.get("outcome_source"),
                    }
                )
    return mismatches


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
        "Phase 2 unifies mission-outcome φ. It does not redesign counterfactual intervention.",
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
                f"{left_label} resp | {right_label} resp | {left_label} cand | {right_label} cand | "
                f"runtime φ | btrace φ | aligned | HP φ | Explainer φ | changed |",
                "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
            ]
        )
        for row in suite.get("comparisons") or []:
            lines.append(
                "| {scenario} | {lrc} | {rrc} | {lac1} | {rac1} | {lac2} | {rac2} | "
                "{lresp} | {rresp} | {lcand} | {rcand} | {runtime} | {btrace} | "
                "{aligned} | {hp} | {expl} | {changed} |".format(
                    scenario=row.get("scenario"),
                    lrc=row.get(f"{left_label}_root_cause"),
                    rrc=row.get(f"{right_label}_root_cause"),
                    lac1=row.get(f"{left_label}_hp_ac1"),
                    rac1=row.get(f"{right_label}_hp_ac1"),
                    lac2=row.get(f"{left_label}_hp_ac2"),
                    rac2=row.get(f"{right_label}_hp_ac2"),
                    lresp=row.get(f"{left_label}_responsibility"),
                    rresp=row.get(f"{right_label}_responsibility"),
                    lcand=row.get(f"{left_label}_candidate_count"),
                    rcand=row.get(f"{right_label}_candidate_count"),
                    runtime=row.get("runtime_outcome"),
                    btrace=row.get("btrace_outcome"),
                    aligned=row.get("outcome_alignment"),
                    hp=row.get("hp_mission_outcome"),
                    expl=row.get("explainer_mission_outcome"),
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
                "| suite | scenario | runtime | btrace | aligned | selected RC | "
                "probe node | AC1 | AC2 | resp | candidates |",
                "|---|---|---|---|---|---|---|---|---|---|---|",
            ]
        )
        for row in crit:
            lines.append(
                "| {suite} | {scenario} | {runtime_outcome} | {btrace_outcome} | "
                "{outcome_alignment} | {selected_root_cause} | {hp_probe_node} | "
                "{hp_ac1} | {hp_ac2} | {responsibility} | {candidate_count} |".format(**row)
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
        lines.append(
            "TIMEOUT/ABORT/ERROR are preserved as runtime evidence. Canonical φ maps "
            "those incomplete-run terminations to FAILURE when the root is not already "
            "SUCCESS or FAILURE."
        )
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
            "Phase 2 measured canonical mission-outcome semantics only. "
            "Empty selected root causes on block_* scenarios are expected until "
            "Phase 3 updates counterfactual control-flow state."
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


def write_phase2_comparisons(
    phase2_harvest: Mapping[str, Any],
    *,
    v1_path: Path = BASELINE_JSON,
    phase1_path: Path = PHASE1_JSON,
    vs_v1_json: Path = PHASE2_VS_V1_JSON,
    vs_v1_md: Path = PHASE2_VS_V1_MD,
    vs_phase1_json: Path = PHASE2_VS_PHASE1_JSON,
    vs_phase1_md: Path = PHASE2_VS_PHASE1_MD,
) -> Dict[str, Any]:
    v1 = _load_json(v1_path)
    phase1 = _load_json(phase1_path)
    vs_v1 = _write_pair(
        left=v1,
        right=phase2_harvest,
        json_path=vs_v1_json,
        md_path=vs_v1_md,
        baseline_id="phase2-vs-v1",
        title="Phase 2 vs BTRACE-v1",
        left_label="v1",
        right_label="phase2",
        left_path=v1_path,
    )
    vs_phase1 = _write_pair(
        left=phase1,
        right=phase2_harvest,
        json_path=vs_phase1_json,
        md_path=vs_phase1_md,
        baseline_id="phase2-vs-phase1",
        title="Phase 2 vs Phase 1",
        left_label="phase1",
        right_label="phase2",
        left_path=phase1_path,
    )
    return {"vs_v1": vs_v1, "vs_phase1": vs_phase1}
