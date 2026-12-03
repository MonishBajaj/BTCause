"""Phase-7 vs Phase-6 causal identity. Qualification is observational."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from btrace.integrations.evaluation.phase4_compare import causal_identity
from btrace.integrations.evaluation.phase5_compare import diagnostic_table, harvest_phase5
from btrace.integrations.evaluation.phase6_compare import PHASE6_VS_PHASE5_JSON
from btrace.integrations.evaluation.v1_baseline import _load_json

PHASE7_VS_PHASE6_JSON = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase7_vs_phase6.json"
)
PHASE7_VS_PHASE6_MD = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase7_vs_phase6.md"
)

_PLANTED_SCHEMA = {
    "delete_change_tool_branch": "change_tool",
    "wrong_gripper_param": "change_tool",
    "null_effect_screw": "screw",
    "block_change_tool": "change_tool",
    "block_pick_up": "pick_up",
    "block_screw": "screw",
    "wrong_action_place_for_screw": "screw",
    "remove_hold_default_t0": None,
}


def _gap_dir(row: Mapping[str, Any]) -> Optional[Path]:
    artifacts = row.get("source_artifacts") or row.get("artifacts_dir")
    return Path(artifacts) if artifacts else None


def recall_rows(harvest: Mapping[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for suite_name, suite in (harvest.get("suites") or {}).items():
        for row in suite.get("rows") or []:
            name = row.get("scenario")
            planted = _PLANTED_SCHEMA.get(str(name))
            if not planted:
                continue
            path = _gap_dir(row)
            payload = {}
            if path is not None:
                gap_path = Path(path) / "step9_causal_gaps.json"
                if gap_path.is_file():
                    payload = _load_json(gap_path)
            raw = set()
            qualified = set()
            rejected = set()
            for gap in payload.get("gaps") or []:
                for rec in gap.get("evidence", {}).get("producer_candidate_records") or []:
                    raw.add(rec.get("behavior") or rec.get("schema_id"))
                for rec in gap.get("evidence", {}).get("qualified_domain_producers") or []:
                    qualified.add(rec.get("behavior_schema"))
                for rec in gap.get("evidence", {}).get("rejected_producers") or []:
                    rejected.add(rec.get("behavior_schema"))
            out.append(
                {
                    "suite": suite_name,
                    "scenario": name,
                    "planted_schema": planted,
                    "raw": sorted(x for x in raw if x),
                    "qualified": sorted(x for x in qualified if x),
                    "rejected": sorted(x for x in rejected if x),
                    "candidate_recall_raw": planted in raw if raw else None,
                    "candidate_recall_qualified": planted in qualified if (raw or qualified) else None,
                    "qualification_metrics": payload.get("qualification_metrics"),
                }
            )
    return out


_CHARACTERIZE = (
    "delete_change_tool_branch",
    "wrong_gripper_param",
    "null_effect_screw",
    "block_change_tool",
    "block_pick_up",
    "block_screw",
)


def _load_gaps(row: Mapping[str, Any]) -> Dict[str, Any]:
    path = _gap_dir(row)
    if path is None:
        return {}
    gap_path = Path(path) / "step9_causal_gaps.json"
    if not gap_path.is_file():
        return {}
    return _load_json(gap_path)


def _producer_rows(gap: Mapping[str, Any]) -> List[Dict[str, Any]]:
    evidence = gap.get("evidence") or {}
    raw = list(evidence.get("producer_candidate_records") or [])
    qualified = {r.get("behavior_schema"): r for r in evidence.get("qualified_domain_producers") or []}
    rejected = {r.get("behavior_schema"): r for r in evidence.get("rejected_producers") or []}
    out: List[Dict[str, Any]] = []
    seen = set()
    for rec in raw:
        name = rec.get("schema_id") or rec.get("behavior")
        q = qualified.get(name) or rejected.get(name) or {}
        seen.add(name)
        out.append(
            {
                "schema": name,
                "binding": q.get("binding") or rec.get("parameter_binding"),
                "unbound_parameters": q.get("unbound_parameters") or rec.get("unbound_parameters"),
                "type_status": q.get("type_status"),
                "role_status": q.get("role_status"),
                "grounding_status": q.get("grounding_status") or rec.get("parameter_grounding_status"),
                "feasibility_status": q.get("feasibility_status"),
                "qualification": q.get("qualification"),
                "in_current_tree": rec.get("in_current_tree"),
                "executed_in_trace": rec.get("executed_in_trace"),
                "in_domain_catalogue": rec.get("in_domain_catalogue"),
            }
        )
    for name, q in {**qualified, **rejected}.items():
        if name in seen:
            continue
        out.append(
            {
                "schema": name,
                "binding": q.get("binding"),
                "unbound_parameters": q.get("unbound_parameters"),
                "type_status": q.get("type_status"),
                "role_status": q.get("role_status"),
                "grounding_status": q.get("grounding_status"),
                "feasibility_status": q.get("feasibility_status"),
                "qualification": q.get("qualification"),
                "in_current_tree": q.get("in_current_tree"),
                "executed_in_trace": q.get("executed_in_trace"),
                "in_domain_catalogue": q.get("in_domain_catalogue"),
            }
        )
    return out


def characterize_kios(harvest: Mapping[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for suite_name, suite in (harvest.get("suites") or {}).items():
        for row in suite.get("rows") or []:
            name = str(row.get("scenario") or "")
            if name not in _CHARACTERIZE:
                continue
            payload = _load_gaps(row)
            gaps = list(payload.get("gaps") or [])
            record: Dict[str, Any] = {
                "suite": suite_name,
                "scenario": name,
                "gap_types": sorted({g.get("gap_type") for g in gaps if g.get("gap_type")}),
                "qualification_metrics": payload.get("qualification_metrics"),
                "gaps": [],
            }
            for gap in gaps:
                pred = (gap.get("state_predicate") or {}).get("key")
                entry = {
                    "gap_type": gap.get("gap_type"),
                    "status": gap.get("status"),
                    "consumer": gap.get("consumer_behavior"),
                    "producer": gap.get("producer_behavior"),
                    "required_predicate": pred,
                    "producers": _producer_rows(gap),
                    "mismatch": (gap.get("evidence") or {}).get("mismatch"),
                    "qualified_producer": (gap.get("evidence") or {}).get("qualified_producer"),
                    "note": (gap.get("evidence") or {}).get("note"),
                }
                record["gaps"].append(entry)
            key = f"{suite_name}/{name}"
            out[key] = record
    return out


def write_phase7_vs_phase6(
    phase7_harvest: Mapping[str, Any],
    *,
    phase6_path: Path = PHASE6_VS_PHASE5_JSON,
    json_path: Path = PHASE7_VS_PHASE6_JSON,
    md_path: Path = PHASE7_VS_PHASE6_MD,
) -> Dict[str, Any]:
    phase6 = _load_json(phase6_path)
    left = {"suites": phase6.get("phase6_harvest_suites") or phase6.get("suites") or {}}
    identity = causal_identity(left, phase7_harvest)
    table = diagnostic_table(phase7_harvest)
    recall = recall_rows(phase7_harvest)
    characterization = characterize_kios(phase7_harvest)
    payload = {
        "baseline_id": "phase7-vs-phase6",
        "policy": "causal_identity_expected",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "phase6_baseline": str(phase6_path),
        "do_not_overwrite_phase6": True,
        "identical": identity["identical"],
        "mismatches": identity["mismatches"],
        "suites": identity["suites"],
        "diagnostic_table": table,
        "candidate_recall": recall,
        "characterization": characterization,
        "phase7_harvest_suites": phase7_harvest.get("suites"),
        "note": (
            "Phase 7 qualifies catalogue producers. "
            "HP AC1/AC2/responsibility/root cause must match Phase 6. "
            "Qualified producers are not actual causes."
        ),
    }
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    md_path.write_text(_format_md(payload), encoding="utf-8")
    return payload


def _format_md(payload: Mapping[str, Any]) -> str:
    lines = [
        "# Phase 7 vs Phase 6",
        "",
        "Causal identity check. Producer qualification is observational.",
        "",
        f"generated_at_utc: {payload.get('generated_at_utc')}",
        "",
        f"identical: {payload.get('identical')}",
        "",
    ]
    for suite_name, suite in (payload.get("suites") or {}).items():
        lines.extend(
            [
                f"## {suite_name}",
                "",
                f"identical {suite.get('n_identical')}/{suite.get('n_scenarios')}",
                "",
                "| scenario | phase6 RC | phase7 RC | p6 AC1 | p7 AC1 | p6 AC2 | p7 AC2 | identical |",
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
    lines.extend(
        [
            "## Candidate recall (planted schema in raw vs qualified)",
            "",
            "| suite | scenario | planted | recall_raw | recall_qualified |",
            "|---|---|---|---|---|",
        ]
    )
    for row in payload.get("candidate_recall") or []:
        lines.append(
            "| {suite} | {scenario} | {planted_schema} | {candidate_recall_raw} | {candidate_recall_qualified} |".format(
                **row
            )
        )
    lines.append("")
    lines.extend(["## Characterization", ""])
    for key, rec in (payload.get("characterization") or {}).items():
        lines.append(f"### {key}")
        lines.append("")
        lines.append(f"gap_types: {rec.get('gap_types')}")
        lines.append("")
        metrics = rec.get("qualification_metrics") or {}
        if metrics:
            lines.append(
                "metrics: raw={raw_domain_producer_count} qualified={qualified_producer_count} "
                "hard_rejected={hard_rejected_count} reduction={reduction}".format(
                    raw_domain_producer_count=metrics.get("raw_domain_producer_count"),
                    qualified_producer_count=metrics.get("qualified_producer_count"),
                    hard_rejected_count=metrics.get("hard_rejected_count"),
                    reduction=metrics.get("reduction"),
                )
            )
            lines.append("")
        for gap in rec.get("gaps") or []:
            if gap.get("gap_type") not in {
                "UNESTABLISHED_REQUIRED_STATE",
                "PRODUCER_GROUNDING_MISMATCH",
                "EXPECTED_EFFECT_MISSING",
                "PRODUCER_EXECUTED_NO_EFFECT",
            }:
                continue
            lines.append(
                f"- {gap.get('gap_type')} status={gap.get('status')} "
                f"required={gap.get('required_predicate')} consumer={gap.get('consumer')}"
            )
            if gap.get("mismatch"):
                lines.append(f"  mismatch: {gap.get('mismatch')}")
            for prod in gap.get("producers") or []:
                lines.append(
                    "  schema={schema} bind={binding} type={type_status} role={role_status} "
                    "ground={grounding_status} feas={feasibility_status} "
                    "qual={qualification} tree={in_current_tree} exec={executed_in_trace}".format(
                        **{k: prod.get(k) for k in prod}
                    )
                )
        lines.append("")
    mismatches = payload.get("mismatches") or []
    lines.extend(["## HP mismatches", ""])
    if not mismatches:
        lines.append("None. AC1 / AC2 / selected root cause / responsibility match Phase 6.")
    else:
        for row in mismatches:
            lines.append(f"- {row.get('suite')} / {row.get('scenario')}: {row.get('changed_fields')}")
    lines.append("")
    return "\n".join(lines) + "\n"
