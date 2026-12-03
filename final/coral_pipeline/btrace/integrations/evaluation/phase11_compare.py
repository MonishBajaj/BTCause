"""Phase-11 vs Phase-10 causal identity. Semantic actual causes are parallel to HP."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from btrace.integrations.evaluation.phase4_compare import causal_identity
from btrace.integrations.evaluation.phase5_compare import CHARACTERIZE, diagnostic_table, harvest_phase5
from btrace.integrations.evaluation.phase9_compare import _EXPECTED_FAMILY, _HYP_CHARACTERIZE
from btrace.integrations.evaluation.phase10_compare import PHASE10_VS_PHASE9_JSON
from btrace.integrations.evaluation.v1_baseline import _load_json

PHASE11_VS_PHASE10_JSON = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase11_vs_phase10.json"
)
PHASE11_VS_PHASE10_MD = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase11_vs_phase10.md"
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


def _summarize_cause(row: Mapping[str, Any]) -> Dict[str, Any]:
    variables = row.get("causal_variables") or []
    return {
        "hypothesis_id": row.get("hypothesis_id"),
        "hypothesis_type": row.get("hypothesis_type"),
        "propositions": [
            {
                "id": v.get("variable_id"),
                "type": v.get("variable_type"),
                "actual": v.get("actual_value"),
                "counterfactual": v.get("counterfactual_value"),
            }
            for v in variables
        ],
        "ac1_passed": row.get("ac1_passed"),
        "ac2_passed": row.get("ac2_passed"),
        "ac3_passed": row.get("ac3_passed"),
        "is_actual_cause": row.get("is_actual_cause"),
        "causal_status": row.get("causal_status"),
        "minimal_cause_set": row.get("minimal_cause_set"),
        "responsibility": row.get("responsibility"),
        "evidence_method": row.get("evidence_method"),
        "evaluation_mode": row.get("evaluation_mode"),
        "assumptions": row.get("assumptions"),
        "search_complete": row.get("search_complete"),
        "eligibility": row.get("eligibility"),
        "ancestry": row.get("ancestry"),
        "but_for_cause": row.get("but_for_cause"),
    }


def characterize_causes(harvest: Mapping[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for suite_name, suite in (harvest.get("suites") or {}).items():
        for row in suite.get("rows") or []:
            name = str(row.get("scenario") or "")
            if name not in _CRITICAL and name not in _HYP_CHARACTERIZE:
                continue
            payload = _load_step(row, "step13_semantic_actual_causes.json")
            summarized = [_summarize_cause(r) for r in payload.get("results") or []]
            out[f"{suite_name}/{name}"] = {
                "metrics": payload.get("metrics"),
                "hp_definition": payload.get("hp_definition"),
                "consumed_by_hp": payload.get("consumed_by_hp"),
                "results": summarized,
            }
    return out


def ablation_table(harvest: Mapping[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for suite_name, suite in (harvest.get("suites") or {}).items():
        for row in suite.get("rows") or []:
            name = str(row.get("scenario") or "")
            if name not in CHARACTERIZE and name not in _HYP_CHARACTERIZE:
                continue
            hyp = _load_step(row, "step11_semantic_hypotheses.json")
            cf = _load_step(row, "step12_semantic_counterfactuals.json")
            causes = _load_step(row, "step13_semantic_actual_causes.json")
            expected = list(_EXPECTED_FAMILY.get(name) or [])
            types = {h.get("hypothesis_type") for h in hyp.get("hypotheses") or []}
            generated = [t for t in expected if t in types]
            prevents = []
            for rec in (cf.get("results") or []) + (cf.get("contract_simulation") or []):
                if rec.get("counterfactual_validation") == "PREVENTS_FAILURE":
                    prevents.append(
                        {
                            "id": rec.get("hypothesis_id"),
                            "type": rec.get("hypothesis_type"),
                            "mode": rec.get("evaluation_mode"),
                        }
                    )
            actual = [r for r in causes.get("results") or [] if r.get("is_actual_cause")]
            family_actual = [r for r in actual if r.get("hypothesis_type") in expected]
            alt_actual = [r for r in actual if r.get("hypothesis_type") not in expected]
            rows.append(
                {
                    "suite": suite_name,
                    "scenario": name,
                    "planted_fault_class": row.get("fault_type"),
                    "expected_family": expected,
                    "phase9_generated": bool(generated),
                    "phase9_types": sorted(generated),
                    "phase10_prevents_failure": bool(prevents),
                    "phase10_preventing": prevents,
                    "phase11_actual_cause": bool(family_actual),
                    "phase11_family_causes": [
                        {"id": r.get("hypothesis_id"), "type": r.get("hypothesis_type")}
                        for r in family_actual
                    ],
                    "phase11_alternative_sufficient_causes": [
                        {"id": r.get("hypothesis_id"), "type": r.get("hypothesis_type")}
                        for r in alt_actual
                    ],
                }
            )
    return rows


def cause_eval(harvest: Mapping[str, Any]) -> Dict[str, Any]:
    rows = ablation_table(harvest)
    eligible = [r for r in rows if r.get("expected_family")]
    recall_hits = sum(1 for r in eligible if r.get("phase11_actual_cause"))
    predicted = 0
    planted_match = 0
    alt_only = 0
    for r in eligible:
        fam = r.get("phase11_family_causes") or []
        alt = r.get("phase11_alternative_sufficient_causes") or []
        if fam or alt:
            predicted += 1
        if fam:
            planted_match += 1
        elif alt:
            alt_only += 1
    return {
        "rows": rows,
        "semantic_actual_cause_recall": None if not eligible else recall_hits / len(eligible),
        "semantic_actual_cause_precision_planted": None if not predicted else planted_match / predicted,
        "matches_planted_cause": planted_match,
        "valid_alternative_sufficient_cause_only": alt_only,
        "eligible": len(eligible),
    }


def critical_summary(harvest: Mapping[str, Any]) -> List[Dict[str, Any]]:
    char = characterize_causes(harvest)
    out: List[Dict[str, Any]] = []
    for key, rec in char.items():
        suite, _, name = key.partition("/")
        if name not in _CRITICAL:
            continue
        for row in rec.get("results") or []:
            out.append({"suite": suite, "scenario": name, **row})
    return out


def write_phase11_vs_phase10(
    phase11_harvest: Mapping[str, Any],
    *,
    phase10_path: Path = PHASE10_VS_PHASE9_JSON,
    json_path: Path = PHASE11_VS_PHASE10_JSON,
    md_path: Path = PHASE11_VS_PHASE10_MD,
) -> Dict[str, Any]:
    phase10 = _load_json(phase10_path)
    left = {"suites": phase10.get("phase10_harvest_suites") or phase10.get("suites") or {}}
    identity = causal_identity(left, phase11_harvest)
    table = diagnostic_table(phase11_harvest)
    characterization = characterize_causes(phase11_harvest)
    ablation = cause_eval(phase11_harvest)
    critical = critical_summary(phase11_harvest)
    payload = {
        "baseline_id": "phase11-vs-phase10",
        "policy": "causal_identity_expected",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "phase10_baseline": str(phase10_path),
        "do_not_overwrite_phase10": True,
        "identical": identity["identical"],
        "mismatches": identity["mismatches"],
        "suites": identity["suites"],
        "diagnostic_table": table,
        "characterization": characterization,
        "critical_summary": critical,
        "ablation_phase9_10_11": ablation,
        "phase11_harvest_suites": phase11_harvest.get("suites"),
        "hp_definition": "BTRACE_SEMANTIC_HP_2015_ADAPTED",
        "note": (
            "Phase-10 PREVENTS_FAILURE means a modeled repair is sufficient to avoid "
            "the observed failure under the selected symbolic counterfactual mode. "
            "Phase-11 ACTUAL_CAUSE additionally requires the actual causal proposition "
            "to hold and to satisfy configured HP AC1/AC2/AC3. Legacy HP AC1/AC2/"
            "responsibility/root_cause must match Phase 10."
        ),
    }
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    md_path.write_text(_format_md(payload), encoding="utf-8")
    return payload


def _format_md(payload: Mapping[str, Any]) -> str:
    lines = [
        "# Phase 11 vs Phase 10",
        "",
        "Legacy HP identity check. Semantic actual causes are a parallel output.",
        "",
        f"generated_at_utc: {payload.get('generated_at_utc')}",
        "",
        f"identical: {payload.get('identical')}",
        "",
        f"hp_definition: {payload.get('hp_definition')}",
        "",
        str(payload.get("note")),
        "",
    ]
    for suite_name, suite in (payload.get("suites") or {}).items():
        lines.extend(
            [
                f"## {suite_name}",
                "",
                f"identical {suite.get('n_identical')}/{suite.get('n_scenarios')}",
                "",
                "| scenario | phase10 RC | phase11 RC | p10 AC1 | p11 AC1 | p10 AC2 | p11 AC2 | identical |",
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
    lines.extend(["## Critical semantic causes", ""])
    lines.append(
        "| scenario | hypothesis | proposition | AC1 | AC2 | AC3 | actual cause | minimal | "
        "responsibility | evidence |"
    )
    lines.append("|---|---|---|---|---|---|---|---|---|---|")
    for row in payload.get("critical_summary") or []:
        props = ", ".join(p.get("id") or "" for p in row.get("propositions") or [])
        lines.append(
            "| {scenario} | {hypothesis_type} | {props} | {ac1_passed} | {ac2_passed} | "
            "{ac3_passed} | {is_actual_cause} | {minimal_cause_set} | {responsibility} | "
            "{evidence_method} |".format(props=props, **row)
        )
    lines.append("")
    lines.extend(["## Phase 9 → 10 → 11 ablation", ""])
    summary = payload.get("ablation_phase9_10_11") or {}
    lines.append(f"recall: {summary.get('semantic_actual_cause_recall')}")
    lines.append(f"precision_planted: {summary.get('semantic_actual_cause_precision_planted')}")
    lines.append(f"alternative_sufficient_only: {summary.get('valid_alternative_sufficient_cause_only')}")
    lines.append("")
    lines.append("| suite | scenario | P9 generated | P10 prevents | P11 actual | alts |")
    lines.append("|---|---|---|---|---|---|")
    for row in summary.get("rows") or []:
        lines.append(
            "| {suite} | {scenario} | {phase9_generated} | {phase10_prevents_failure} | "
            "{phase11_actual_cause} | {n_alt} |".format(
                n_alt=len(row.get("phase11_alternative_sufficient_causes") or []),
                **row,
            )
        )
    lines.append("")
    mismatches = payload.get("mismatches") or []
    lines.extend(["## HP mismatches", ""])
    if not mismatches:
        lines.append("None. AC1 / AC2 / selected root cause / responsibility match Phase 10.")
    else:
        for row in mismatches:
            lines.append(f"- {row.get('suite')} / {row.get('scenario')}: {row.get('changed_fields')}")
    lines.append("")
    return "\n".join(lines) + "\n"
