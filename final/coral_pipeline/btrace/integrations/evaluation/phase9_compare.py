"""Phase-9 vs Phase-8 causal identity. Semantic hypotheses are observational."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from btrace.integrations.evaluation.phase4_compare import causal_identity
from btrace.integrations.evaluation.phase5_compare import CHARACTERIZE, diagnostic_table, harvest_phase5
from btrace.integrations.evaluation.phase8_compare import PHASE8_VS_PHASE7_JSON
from btrace.integrations.evaluation.v1_baseline import _load_json

PHASE9_VS_PHASE8_JSON = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase9_vs_phase8.json"
)
PHASE9_VS_PHASE8_MD = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase9_vs_phase8.md"
)

_HYP_CHARACTERIZE = (
    "block_change_tool",
    "block_pick_up",
    "block_screw",
    "null_effect_screw",
    "remove_hold_default_t0",
    "delete_change_tool_branch",
    "wrong_gripper_param",
    "wrong_action_place_for_screw",
    "wrong_initial_hold",
    "persistent_remove_clamp_hold",
)

_EXPECTED_FAMILY = {
    "block_change_tool": ["BEHAVIOR_EXECUTION_FAILURE"],
    "block_pick_up": ["BEHAVIOR_EXECUTION_FAILURE"],
    "block_screw": ["BEHAVIOR_EXECUTION_FAILURE"],
    "null_effect_screw": ["BEHAVIOR_EFFECT_FAILURE"],
    "delete_change_tool_branch": ["MISSING_BEHAVIOR_CANDIDATE"],
    "wrong_gripper_param": ["PARAMETER_GROUNDING_MISMATCH"],
    "remove_hold_default_t0": ["STATE_REQUIREMENT_FAILURE", "ENVIRONMENTAL_STATE_FAILURE"],
    "persistent_remove_clamp_hold": ["STATE_REQUIREMENT_FAILURE", "ENVIRONMENTAL_STATE_FAILURE"],
    "wrong_initial_hold": ["STATE_REQUIREMENT_FAILURE", "ENVIRONMENTAL_STATE_FAILURE"],
    "wrong_action_place_for_screw": ["BEHAVIOR_EFFECT_FAILURE", "PARAMETER_GROUNDING_MISMATCH", "MISSING_BEHAVIOR_CANDIDATE"],
}

_FAMILY_BY_PLANTED = {
    "block_action": ["BEHAVIOR_EXECUTION_FAILURE"],
    "null_effect": ["BEHAVIOR_EFFECT_FAILURE"],
    "delete_subtree": ["MISSING_BEHAVIOR_CANDIDATE"],
    "substitute_param": ["PARAMETER_GROUNDING_MISMATCH"],
    "remove_predicate": ["STATE_REQUIREMENT_FAILURE", "ENVIRONMENTAL_STATE_FAILURE"],
}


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


def _hyp_types(payload: Mapping[str, Any]) -> List[str]:
    return sorted({h.get("hypothesis_type") for h in payload.get("hypotheses") or [] if h.get("hypothesis_type")})


def characterize_hypotheses(harvest: Mapping[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for suite_name, suite in (harvest.get("suites") or {}).items():
        for row in suite.get("rows") or []:
            name = str(row.get("scenario") or "")
            if name not in _HYP_CHARACTERIZE:
                continue
            hyp = _load_step(row, "step11_semantic_hypotheses.json")
            graph = _load_step(row, "step10_requirement_graph.json")
            hyps = hyp.get("hypotheses") or []
            missing = []
            for h in hyps:
                if h.get("hypothesis_type") != "MISSING_BEHAVIOR_CANDIDATE":
                    continue
                ev = h.get("evidence") or {}
                missing.append(
                    {
                        "related_behavior": h.get("related_behavior"),
                        "binding": h.get("proposed_binding"),
                        "evidence_class": h.get("evidence_class") or ev.get("evidence_class"),
                        "requirements_observed_satisfied": ev.get("requirements_observed_satisfied"),
                        "requirements_total": ev.get("requirements_total"),
                        "additional_behavior_count": ev.get("additional_behavior_count"),
                        "tree_membership": ev.get("tree_membership") or ev.get("in_current_tree"),
                        "causal_status": h.get("causal_status"),
                    }
                )
            params = []
            for h in hyps:
                if h.get("hypothesis_type") != "PARAMETER_GROUNDING_MISMATCH":
                    continue
                ev = h.get("evidence") or {}
                params.append(
                    {
                        "observed_binding": ev.get("observed_binding"),
                        "required_binding": ev.get("required_binding"),
                        "alternative_binding": ev.get("alternative_binding"),
                        "mismatched_parameters": ev.get("mismatched_parameters"),
                        "causal_status": h.get("causal_status"),
                    }
                )
            effects = []
            for h in hyps:
                if h.get("hypothesis_type") != "BEHAVIOR_EFFECT_FAILURE":
                    continue
                ev = h.get("evidence") or {}
                effects.append(
                    {
                        "related_behavior": h.get("related_behavior"),
                        "missing_effects": ev.get("missing_effects"),
                        "causal_status": h.get("causal_status"),
                    }
                )
            out[f"{suite_name}/{name}"] = {
                "hypothesis_types": _hyp_types(hyp),
                "metrics": hyp.get("metrics"),
                "consumed_by_hp": hyp.get("consumed_by_hp"),
                "graph_node_count": (graph.get("metrics") or {}).get("node_count"),
                "graph_truncated_count": (graph.get("metrics") or {}).get("truncated_count"),
                "missing_behavior_candidates": missing,
                "parameter_mismatches": params,
                "effect_failures": effects,
                "diagnostic_objectives": hyp.get("diagnostic_objectives"),
            }
    return out


def hypothesis_coverage(harvest: Mapping[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for suite_name, suite in (harvest.get("suites") or {}).items():
        for row in suite.get("rows") or []:
            name = str(row.get("scenario") or "")
            if name not in CHARACTERIZE and name not in _HYP_CHARACTERIZE:
                continue
            hyp = _load_step(row, "step11_semantic_hypotheses.json")
            detected = _hyp_types(hyp)
            expected = list(_EXPECTED_FAMILY.get(name) or [])
            planted = str(row.get("fault_type") or "")
            if not expected:
                expected = list(_FAMILY_BY_PLANTED.get(planted) or [])
            hit = bool(expected) and any(item in detected for item in expected)
            rows.append(
                {
                    "suite": suite_name,
                    "scenario": name,
                    "planted_fault_class": planted,
                    "expected_hypothesis_family": expected,
                    "detected_hypothesis_families": detected,
                    "family_recall_hit": hit,
                    "metrics": (hyp or {}).get("metrics"),
                }
            )
    return rows


def graph_node_delta(harvest: Mapping[str, Any], phase8: Mapping[str, Any]) -> List[Dict[str, Any]]:
    prev = {}
    for key, rec in (phase8.get("characterization") or {}).items():
        prev[key] = (rec.get("metrics") or {}).get("node_count")
    rows: List[Dict[str, Any]] = []
    for suite_name, suite in (harvest.get("suites") or {}).items():
        for row in suite.get("rows") or []:
            name = str(row.get("scenario") or "")
            key = f"{suite_name}/{name}"
            graph = _load_step(row, "step10_requirement_graph.json")
            now = (graph.get("metrics") or {}).get("node_count")
            before = prev.get(key)
            if now is None and before is None:
                continue
            rows.append(
                {
                    "key": key,
                    "phase8_node_count": before,
                    "phase9_node_count": now,
                    "delta": None if now is None or before is None else now - before,
                }
            )
    return rows


def write_phase9_vs_phase8(
    phase9_harvest: Mapping[str, Any],
    *,
    phase8_path: Path = PHASE8_VS_PHASE7_JSON,
    json_path: Path = PHASE9_VS_PHASE8_JSON,
    md_path: Path = PHASE9_VS_PHASE8_MD,
) -> Dict[str, Any]:
    phase8 = _load_json(phase8_path)
    left = {"suites": phase8.get("phase8_harvest_suites") or phase8.get("suites") or {}}
    identity = causal_identity(left, phase9_harvest)
    table = diagnostic_table(phase9_harvest)
    characterization = characterize_hypotheses(phase9_harvest)
    coverage = hypothesis_coverage(phase9_harvest)
    node_delta = graph_node_delta(phase9_harvest, phase8)
    recalled = [r for r in coverage if r.get("expected_hypothesis_family")]
    hits = sum(1 for r in recalled if r.get("family_recall_hit"))
    payload = {
        "baseline_id": "phase9-vs-phase8",
        "policy": "causal_identity_expected",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "phase8_baseline": str(phase8_path),
        "do_not_overwrite_phase8": True,
        "identical": identity["identical"],
        "mismatches": identity["mismatches"],
        "suites": identity["suites"],
        "diagnostic_table": table,
        "characterization": characterization,
        "hypothesis_coverage": coverage,
        "hypothesis_family_recall": {
            "hits": hits,
            "eligible": len(recalled),
            "rate": None if not recalled else hits / len(recalled),
        },
        "requirement_graph_node_delta": node_delta,
        "phase9_harvest_suites": phase9_harvest.get("suites"),
        "note": (
            "Phase 9 emits SemanticFaultHypothesis records. "
            "HP AC1/AC2/responsibility/root cause must match Phase 8. "
            "Hypotheses are not actual causes and are not consumed by HP."
        ),
    }
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    md_path.write_text(_format_md(payload), encoding="utf-8")
    return payload


def _format_md(payload: Mapping[str, Any]) -> str:
    lines = [
        "# Phase 9 vs Phase 8",
        "",
        "Causal identity check. Semantic hypotheses are observational, not actual causes.",
        "",
        f"generated_at_utc: {payload.get('generated_at_utc')}",
        "",
        f"identical: {payload.get('identical')}",
        "",
        f"hypothesis_family_recall: {payload.get('hypothesis_family_recall')}",
        "",
    ]
    for suite_name, suite in (payload.get("suites") or {}).items():
        lines.extend(
            [
                f"## {suite_name}",
                "",
                f"identical {suite.get('n_identical')}/{suite.get('n_scenarios')}",
                "",
                "| scenario | phase8 RC | phase9 RC | p8 AC1 | p9 AC1 | p8 AC2 | p9 AC2 | identical |",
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
            "## Hypothesis families",
            "",
            "| suite | scenario | expected | detected | hit |",
            "|---|---|---|---|---|",
        ]
    )
    for row in payload.get("hypothesis_coverage") or []:
        lines.append(
            "| {suite} | {scenario} | {expected_hypothesis_family} | {detected_hypothesis_families} | {family_recall_hit} |".format(
                **row
            )
        )
    lines.append("")
    lines.extend(["## Requirement Graph node counts (outcome-role tightening)", ""])
    lines.append("| key | phase8 | phase9 | delta |")
    lines.append("|---|---|---|---|")
    for row in payload.get("requirement_graph_node_delta") or []:
        lines.append(
            "| {key} | {phase8_node_count} | {phase9_node_count} | {delta} |".format(**row)
        )
    lines.append("")
    lines.extend(["## Characterization", ""])
    for key, rec in (payload.get("characterization") or {}).items():
        lines.append(f"### {key}")
        lines.append("")
        lines.append(f"types: {rec.get('hypothesis_types')}")
        lines.append(f"graph_node_count: {rec.get('graph_node_count')}")
        lines.append(f"consumed_by_hp: {rec.get('consumed_by_hp')}")
        for miss in rec.get("missing_behavior_candidates") or []:
            lines.append(
                "  MISSING_BEHAVIOR_CANDIDATE schema={related_behavior} bind={binding} "
                "class={evidence_class} sat={requirements_observed_satisfied}/{requirements_total} "
                "extra={additional_behavior_count} tree={tree_membership} cause={causal_status}".format(
                    **miss
                )
            )
        for par in rec.get("parameter_mismatches") or []:
            lines.append(
                "  PARAMETER_GROUNDING_MISMATCH observed={observed_binding} required={required_binding} "
                "alt={alternative_binding} params={mismatched_parameters}".format(**par)
            )
        for eff in rec.get("effect_failures") or []:
            lines.append(
                "  BEHAVIOR_EFFECT_FAILURE behavior={related_behavior} missing={missing_effects}".format(
                    **eff
                )
            )
        lines.append("")
    mismatches = payload.get("mismatches") or []
    lines.extend(["## HP mismatches", ""])
    if not mismatches:
        lines.append("None. AC1 / AC2 / selected root cause / responsibility match Phase 8.")
    else:
        for row in mismatches:
            lines.append(f"- {row.get('suite')} / {row.get('scenario')}: {row.get('changed_fields')}")
    lines.append("")
    return "\n".join(lines) + "\n"
