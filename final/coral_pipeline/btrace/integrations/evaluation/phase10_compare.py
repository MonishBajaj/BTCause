"""Phase-10 vs Phase-9 causal identity. Semantic counterfactuals are not HP."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from btrace.integrations.evaluation.phase4_compare import causal_identity
from btrace.integrations.evaluation.phase5_compare import CHARACTERIZE, diagnostic_table, harvest_phase5
from btrace.integrations.evaluation.phase9_compare import PHASE9_VS_PHASE8_JSON, _EXPECTED_FAMILY, _HYP_CHARACTERIZE
from btrace.integrations.evaluation.v1_baseline import _load_json

PHASE10_VS_PHASE9_JSON = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase10_vs_phase9.json"
)
PHASE10_VS_PHASE9_MD = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase10_vs_phase9.md"
)

_CRITICAL = (
    "block_change_tool",
    "block_pick_up",
    "block_screw",
    "null_effect_screw",
    "remove_hold_default_t0",
    "delete_change_tool_branch",
    "wrong_gripper_param",
    "wrong_action_place_for_screw",
)


def _artifact_dir(row: Mapping[str, Any]) -> Optional[Path]:
    artifacts = row.get("source_artifacts") or row.get("artifacts_dir")
    return Path(artifacts) if artifacts else None


def _load_step(row: Mapping[str, Any], name: str) -> Dict[str, Any]:
    path = _artifact_dir(row)
    if path is None:
        return {}
    candidate = Path(path) / name
    if not candidate.is_file():
        nested = Path(path) / "btrace" / name
        candidate = nested if nested.is_file() else candidate
    if not candidate.is_file():
        return {}
    return _load_json(candidate)


def _summarize_result(row: Mapping[str, Any]) -> Dict[str, Any]:
    return {
        "hypothesis_id": row.get("hypothesis_id"),
        "hypothesis_type": row.get("hypothesis_type"),
        "intervention_type": row.get("intervention_type"),
        "intervention_applied": row.get("intervention_applied"),
        "evaluation_mode": row.get("evaluation_mode"),
        "changed_state_variables": row.get("changed_state_variables"),
        "symbolically_executed": row.get("symbolically_executed"),
        "counterfactual_root_status": row.get("counterfactual_root_status"),
        "structural_root_status": row.get("structural_root_status"),
        "counterfactual_outcome": row.get("counterfactual_outcome"),
        "counterfactual_validation": row.get("counterfactual_validation"),
        "assumptions": row.get("assumptions"),
        "limitations": row.get("limitations"),
        "unknown_nodes": row.get("unknown_nodes"),
        "insertion_before": row.get("insertion_before"),
        "required_effect": row.get("required_effect"),
        "observed_binding": row.get("observed_binding"),
        "counterfactual_binding": row.get("counterfactual_binding"),
        "causal_status": row.get("causal_status"),
        "is_actual_cause": row.get("is_actual_cause"),
        "evidence_strength": row.get("evidence_strength"),
        "method": row.get("method"),
    }


def characterize_counterfactuals(harvest: Mapping[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for suite_name, suite in (harvest.get("suites") or {}).items():
        for row in suite.get("rows") or []:
            name = str(row.get("scenario") or "")
            if name not in _CRITICAL and name not in _HYP_CHARACTERIZE:
                continue
            payload = _load_step(row, "step12_semantic_counterfactuals.json")
            conservative = [_summarize_result(r) for r in payload.get("results") or []]
            simulated = [_summarize_result(r) for r in payload.get("contract_simulation") or []]
            validations = [r.get("counterfactual_validation") for r in conservative]
            out[f"{suite_name}/{name}"] = {
                "metrics": payload.get("metrics"),
                "consumed_by_hp": payload.get("consumed_by_hp"),
                "conservative": conservative,
                "contract_simulation": simulated,
                "discrimination": {
                    "prevents_failure": validations.count("PREVENTS_FAILURE"),
                    "does_not_prevent_failure": validations.count("DOES_NOT_PREVENT_FAILURE"),
                    "inconclusive": validations.count("INCONCLUSIVE"),
                    "unsupported": validations.count("UNSUPPORTED"),
                    "evaluated": len(validations),
                },
            }
    return out


def repair_recall(harvest: Mapping[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for suite_name, suite in (harvest.get("suites") or {}).items():
        for row in suite.get("rows") or []:
            name = str(row.get("scenario") or "")
            if name not in CHARACTERIZE and name not in _HYP_CHARACTERIZE:
                continue
            payload = _load_step(row, "step12_semantic_counterfactuals.json")
            expected = list(_EXPECTED_FAMILY.get(name) or [])
            planted = str(row.get("fault_type") or "")
            hits = []
            non_gt_prevents = []
            for rec in (payload.get("results") or []) + (payload.get("contract_simulation") or []):
                if rec.get("counterfactual_validation") != "PREVENTS_FAILURE":
                    continue
                typ = rec.get("hypothesis_type")
                if typ in expected:
                    hits.append(rec.get("hypothesis_id"))
                else:
                    non_gt_prevents.append({"id": rec.get("hypothesis_id"), "type": typ})
            rows.append(
                {
                    "suite": suite_name,
                    "scenario": name,
                    "planted_fault_class": planted,
                    "expected_family": expected,
                    "planted_family_prevents_failure": bool(hits),
                    "preventing_ids": hits,
                    "non_ground_truth_hypotheses_that_prevent_failure": non_gt_prevents,
                }
            )
    return rows


def write_phase10_vs_phase9(
    phase10_harvest: Mapping[str, Any],
    *,
    phase9_path: Path = PHASE9_VS_PHASE8_JSON,
    json_path: Path = PHASE10_VS_PHASE9_JSON,
    md_path: Path = PHASE10_VS_PHASE9_MD,
) -> Dict[str, Any]:
    phase9 = _load_json(phase9_path)
    left = {"suites": phase9.get("phase9_harvest_suites") or phase9.get("suites") or {}}
    identity = causal_identity(left, phase10_harvest)
    table = diagnostic_table(phase10_harvest)
    characterization = characterize_counterfactuals(phase10_harvest)
    coverage = repair_recall(phase10_harvest)
    eligible = [r for r in coverage if r.get("expected_family")]
    hits = sum(1 for r in eligible if r.get("planted_family_prevents_failure"))
    payload = {
        "baseline_id": "phase10-vs-phase9",
        "policy": "causal_identity_expected",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "phase9_baseline": str(phase9_path),
        "do_not_overwrite_phase9": True,
        "identical": identity["identical"],
        "mismatches": identity["mismatches"],
        "suites": identity["suites"],
        "diagnostic_table": table,
        "characterization": characterization,
        "counterfactual_repair_recall": coverage,
        "repair_recall_summary": {
            "hits": hits,
            "eligible": len(eligible),
            "rate": None if not eligible else hits / len(eligible),
        },
        "phase10_harvest_suites": phase10_harvest.get("suites"),
        "note": (
            "Phase 10 evaluates semantic hypotheses symbolically. "
            "HP AC1/AC2/responsibility/root cause must match Phase 9. "
            "PREVENTS_FAILURE is not an HP actual cause."
        ),
    }
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    md_path.write_text(_format_md(payload), encoding="utf-8")
    return payload


def _format_md(payload: Mapping[str, Any]) -> str:
    lines = [
        "# Phase 10 vs Phase 9",
        "",
        "Causal identity check. Semantic counterfactuals are observational.",
        "",
        f"generated_at_utc: {payload.get('generated_at_utc')}",
        "",
        f"identical: {payload.get('identical')}",
        "",
        f"counterfactual_repair_recall: {payload.get('repair_recall_summary')}",
        "",
    ]
    for suite_name, suite in (payload.get("suites") or {}).items():
        lines.extend(
            [
                f"## {suite_name}",
                "",
                f"identical {suite.get('n_identical')}/{suite.get('n_scenarios')}",
                "",
                "| scenario | phase9 RC | phase10 RC | p9 AC1 | p10 AC1 | p9 AC2 | p10 AC2 | identical |",
                "|---|---|---|---|---|---|---|---|",
            ]
        )
        for row in suite.get("comparisons") or []:
            lines.append(
                "| {scenario} | {phase3_root_cause} | {phase4_root_cause} | "
                "{phase3_hp_ac1} | {phase4_hp_ac1} | {phase3_hp_ac2} | {phase4_hp_ac2} | "
                "{identical} |".format(**row)
            )
        lines.append("")
    lines.extend(["## Characterization", ""])
    for key, rec in (payload.get("characterization") or {}).items():
        lines.append(f"### {key}")
        lines.append("")
        lines.append(f"discrimination: {rec.get('discrimination')}")
        lines.append(f"consumed_by_hp: {rec.get('consumed_by_hp')}")
        for row in rec.get("conservative") or []:
            lines.append(
                "  [{evaluation_mode}] {hypothesis_type} {hypothesis_id} applied={intervention_applied} "
                "root={counterfactual_root_status} phi={counterfactual_outcome} "
                "val={counterfactual_validation} exec={symbolically_executed} "
                "assume={assumptions} cause={causal_status}".format(**row)
            )
        for row in rec.get("contract_simulation") or []:
            if row.get("counterfactual_validation") == (rec.get("conservative") or [{}])[0].get(
                "counterfactual_validation"
            ):
                continue
            lines.append(
                "  [CONTRACT_SIMULATION] {hypothesis_type} {hypothesis_id} "
                "val={counterfactual_validation} phi={counterfactual_outcome} "
                "exec={symbolically_executed}".format(**row)
            )
        lines.append("")
    lines.extend(["## Repair recall", ""])
    lines.append("| suite | scenario | expected | planted_prevents | extra_prevents |")
    lines.append("|---|---|---|---|---|")
    for row in payload.get("counterfactual_repair_recall") or []:
        extra = len(row.get("non_ground_truth_hypotheses_that_prevent_failure") or [])
        lines.append(
            "| {suite} | {scenario} | {expected_family} | {planted_family_prevents_failure} | {extra} |".format(
                extra=extra, **row
            )
        )
    lines.append("")
    mismatches = payload.get("mismatches") or []
    lines.extend(["## HP mismatches", ""])
    if not mismatches:
        lines.append("None. AC1 / AC2 / selected root cause / responsibility match Phase 9.")
    else:
        for row in mismatches:
            lines.append(f"- {row.get('suite')} / {row.get('scenario')}: {row.get('changed_fields')}")
    lines.append("")
    return "\n".join(lines) + "\n"
