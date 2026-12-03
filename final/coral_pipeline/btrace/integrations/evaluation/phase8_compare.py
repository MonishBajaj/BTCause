"""Phase-8 vs Phase-7 causal identity. Requirement Graph is observational."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from btrace.integrations.evaluation.phase4_compare import causal_identity
from btrace.integrations.evaluation.phase5_compare import diagnostic_table, harvest_phase5
from btrace.integrations.evaluation.phase7_compare import PHASE7_VS_PHASE6_JSON
from btrace.integrations.evaluation.v1_baseline import _load_json

PHASE8_VS_PHASE7_JSON = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase8_vs_phase7.json"
)
PHASE8_VS_PHASE7_MD = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase8_vs_phase7.md"
)

_PLANTED_SCHEMA = {
    "delete_change_tool_branch": "change_tool",
    "wrong_gripper_param": "change_tool",
    "null_effect_screw": "screw",
    "block_change_tool": "change_tool",
    "block_pick_up": "pick_up",
    "block_screw": "screw",
    "wrong_action_place_for_screw": "screw",
}

_CHARACTERIZE = (
    "delete_change_tool_branch",
    "wrong_gripper_param",
    "null_effect_screw",
    "block_change_tool",
    "block_pick_up",
    "block_screw",
)


def _gap_dir(row: Mapping[str, Any]) -> Optional[Path]:
    artifacts = row.get("source_artifacts") or row.get("artifacts_dir")
    return Path(artifacts) if artifacts else None


def _load_graph(row: Mapping[str, Any]) -> Dict[str, Any]:
    path = _gap_dir(row)
    if path is None:
        return {}
    graph_path = Path(path) / "step10_requirement_graph.json"
    if not graph_path.is_file():
        nested = Path(path) / "btrace" / "step10_requirement_graph.json"
        graph_path = nested if nested.is_file() else graph_path
    if not graph_path.is_file():
        return {}
    return _load_json(graph_path)


def _behavior_nodes(payload: Mapping[str, Any], schema: str) -> List[Dict[str, Any]]:
    return [
        n
        for n in payload.get("nodes") or []
        if n.get("node_type") == "BEHAVIOR" and n.get("behavior_schema") == schema
    ]


def planted_branch_rows(harvest: Mapping[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for suite_name, suite in (harvest.get("suites") or {}).items():
        for row in suite.get("rows") or []:
            name = str(row.get("scenario") or "")
            planted = _PLANTED_SCHEMA.get(name)
            if not planted:
                continue
            payload = _load_graph(row)
            nodes = _behavior_nodes(payload, planted)
            alts = {
                n.get("behavior_schema")
                for n in payload.get("nodes") or []
                if n.get("node_type") == "BEHAVIOR" and n.get("behavior_schema")
            }
            complete = any(not n.get("unbound_parameters") for n in nodes) if nodes else False
            out.append(
                {
                    "suite": suite_name,
                    "scenario": name,
                    "planted_schema": planted,
                    "planted_behavior_present_in_graph": bool(nodes),
                    "planted_behavior_depth": None
                    if not nodes
                    else (payload.get("metrics") or {}).get("max_depth"),
                    "alternative_behavior_count": len(alts - {planted}),
                    "planted_binding_complete": complete,
                    "no_requirement_gap": payload.get("no_requirement_gap"),
                    "metrics": payload.get("metrics"),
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
            payload = _load_graph(row)
            branches = []
            for desc in payload.get("branch_descriptors") or []:
                branches.append(desc)
            behaviors = []
            for n in payload.get("nodes") or []:
                if n.get("node_type") != "BEHAVIOR":
                    continue
                behaviors.append(
                    {
                        "schema": n.get("behavior_schema"),
                        "binding": n.get("binding"),
                        "unbound": n.get("unbound_parameters"),
                        "binding_status": n.get("binding_status"),
                        "grounding_status": n.get("grounding_status"),
                        "qualification": n.get("qualification"),
                        "membership": n.get("membership"),
                        "linked_gap_ids": n.get("linked_gap_ids"),
                    }
                )
            out[f"{suite_name}/{name}"] = {
                "no_requirement_gap": payload.get("no_requirement_gap"),
                "metrics": payload.get("metrics"),
                "root_gaps": payload.get("root_gaps"),
                "branches": branches,
                "behaviors": behaviors,
            }
    return out


def write_phase8_vs_phase7(
    phase8_harvest: Mapping[str, Any],
    *,
    phase7_path: Path = PHASE7_VS_PHASE6_JSON,
    json_path: Path = PHASE8_VS_PHASE7_JSON,
    md_path: Path = PHASE8_VS_PHASE7_MD,
) -> Dict[str, Any]:
    phase7 = _load_json(phase7_path)
    left = {"suites": phase7.get("phase7_harvest_suites") or phase7.get("suites") or {}}
    identity = causal_identity(left, phase8_harvest)
    table = diagnostic_table(phase8_harvest)
    planted = planted_branch_rows(phase8_harvest)
    characterization = characterize_kios(phase8_harvest)
    payload = {
        "baseline_id": "phase8-vs-phase7",
        "policy": "causal_identity_expected",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "phase7_baseline": str(phase7_path),
        "do_not_overwrite_phase7": True,
        "identical": identity["identical"],
        "mismatches": identity["mismatches"],
        "suites": identity["suites"],
        "diagnostic_table": table,
        "planted_branches": planted,
        "characterization": characterization,
        "phase8_harvest_suites": phase8_harvest.get("suites"),
        "note": (
            "Phase 8 builds a Requirement Graph. "
            "HP AC1/AC2/responsibility/root cause must match Phase 7. "
            "Graph paths are hypotheses, not actual causes."
        ),
    }
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    md_path.write_text(_format_md(payload), encoding="utf-8")
    return payload


def _format_md(payload: Mapping[str, Any]) -> str:
    lines = [
        "# Phase 8 vs Phase 7",
        "",
        "Causal identity check. Requirement Graph is observational.",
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
                "| scenario | phase7 RC | phase8 RC | p7 AC1 | p8 AC1 | p7 AC2 | p8 AC2 | identical |",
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
            "## Planted schema in Requirement Graph",
            "",
            "| suite | scenario | planted | present | binding_complete | alts | no_req_gap |",
            "|---|---|---|---|---|---|---|",
        ]
    )
    for row in payload.get("planted_branches") or []:
        lines.append(
            "| {suite} | {scenario} | {planted_schema} | {planted_behavior_present_in_graph} | "
            "{planted_binding_complete} | {alternative_behavior_count} | {no_requirement_gap} |".format(
                **row
            )
        )
    lines.append("")
    lines.extend(["## Characterization", ""])
    for key, rec in (payload.get("characterization") or {}).items():
        lines.append(f"### {key}")
        lines.append("")
        lines.append(f"no_requirement_gap: {rec.get('no_requirement_gap')}")
        lines.append(f"metrics: {rec.get('metrics')}")
        lines.append("")
        for beh in rec.get("behaviors") or []:
            lines.append(
                "  schema={schema} bind={binding} unbound={unbound} status={binding_status} "
                "ground={grounding_status} qual={qualification} mem={membership}".format(
                    schema=beh.get("schema"),
                    binding=beh.get("binding"),
                    unbound=beh.get("unbound"),
                    binding_status=beh.get("binding_status"),
                    grounding_status=beh.get("grounding_status"),
                    qualification=beh.get("qualification"),
                    membership=beh.get("membership"),
                )
            )
        lines.append("")
    mismatches = payload.get("mismatches") or []
    lines.extend(["## HP mismatches", ""])
    if not mismatches:
        lines.append("None. AC1 / AC2 / selected root cause / responsibility match Phase 7.")
    else:
        for row in mismatches:
            lines.append(f"- {row.get('suite')} / {row.get('scenario')}: {row.get('changed_fields')}")
    lines.append("")
    return "\n".join(lines) + "\n"
