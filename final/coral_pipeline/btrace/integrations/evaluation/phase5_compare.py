"""Phase-5 vs Phase-4 causal identity plus gap harvest.

Gaps are diagnostic only. HP fields must match Phase 4.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from btrace.integrations.evaluation.phase3_compare import harvest_phase3
from btrace.integrations.evaluation.phase4_compare import PHASE4_VS_PHASE3_JSON, causal_identity
from btrace.integrations.evaluation.v1_baseline import _load_json

PHASE5_VS_PHASE4_JSON = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase5_vs_phase4.json"
)
PHASE5_VS_PHASE4_MD = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase5_vs_phase4.md"
)

CHARACTERIZE = (
    "block_change_tool",
    "block_pick_up",
    "block_screw",
    "null_effect_screw",
    "remove_hold_default_t0",
    "remove_hold_bulb_t8",
    "persistent_remove_clamp_hold",
    "delete_change_tool_branch",
    "wrong_gripper_param",
    "wrong_action_place_for_screw",
    "wrong_initial_hold",
)

_SIGNAL_BY_FAULT = {
    "block_action": [],
    "null_effect": ["EXPECTED_EFFECT_MISSING", "PRODUCER_EXECUTED_NO_EFFECT"],
    "remove_predicate": ["UNSATISFIED_REQUIREMENT", "UNESTABLISHED_REQUIRED_STATE"],
    "persistent_removal": ["UNSATISFIED_REQUIREMENT", "UNESTABLISHED_REQUIRED_STATE"],
    "tree_mutation": ["UNESTABLISHED_REQUIRED_STATE", "UNSATISFIED_REQUIREMENT"],
    "delete_subtree": ["UNESTABLISHED_REQUIRED_STATE"],
    "substitute_param": ["UNSATISFIED_REQUIREMENT", "UNESTABLISHED_REQUIRED_STATE"],
    "replace_action": ["EXPECTED_EFFECT_MISSING", "UNESTABLISHED_REQUIRED_STATE"],
    "wrong_initial_hold": ["UNSATISFIED_REQUIREMENT"],
    "world_mutation": ["UNSATISFIED_REQUIREMENT"],
}


def gaps_from_dir(scenario_dir: Optional[Path]) -> Dict[str, Any]:
    empty = {
        "gap_types": [],
        "gap_count": None,
        "metrics": None,
        "coverage": None,
        "analysis_available": None,
    }
    if scenario_dir is None:
        return empty
    path = Path(scenario_dir) / "step9_causal_gaps.json"
    if not path.is_file():
        return empty
    payload = _load_json(path)
    types = sorted({g.get("gap_type") for g in payload.get("gaps") or [] if g.get("gap_type")})
    return {
        "gap_types": types,
        "gap_count": (payload.get("metrics") or {}).get("gap_count"),
        "metrics": payload.get("metrics"),
        "coverage": payload.get("coverage"),
        "analysis_available": payload.get("analysis_available"),
        "structural_unknown": payload.get("structural_unknown") or [],
        "gaps": payload.get("gaps") or [],
    }


def _attach_gaps(harvest: Mapping[str, Any]) -> Dict[str, Any]:
    out = {
        "baseline_id": "btrace-phase5",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "suites": {},
    }
    for suite_name, suite in (harvest.get("suites") or {}).items():
        rows = []
        for row in suite.get("rows") or []:
            updated = dict(row)
            artifacts = updated.get("source_artifacts") or updated.get("artifacts_dir")
            updated.update(gaps_from_dir(Path(artifacts) if artifacts else None))
            rows.append(updated)
        copied = dict(suite)
        copied["rows"] = rows
        out["suites"][suite_name] = copied
    return out


def harvest_phase5(*, tier2_dir: Path, fault_suite_dir: Path, phase6_dir: Path) -> Dict[str, Any]:
    base = harvest_phase3(
        tier2_dir=tier2_dir, fault_suite_dir=fault_suite_dir, phase6_dir=phase6_dir
    )
    return _attach_gaps(base)


def diagnostic_table(harvest: Mapping[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for suite_name, suite in (harvest.get("suites") or {}).items():
        for row in suite.get("rows") or []:
            name = row.get("scenario")
            if name not in CHARACTERIZE:
                continue
            fault = row.get("fault_type") or ""
            expected = list(_SIGNAL_BY_FAULT.get(fault, []))
            if name == "null_effect_screw":
                expected = list(_SIGNAL_BY_FAULT["null_effect"])
            if name.startswith("remove_hold") or name.startswith("persistent_remove"):
                expected = list(_SIGNAL_BY_FAULT["remove_predicate"])
            if name == "delete_change_tool_branch":
                expected = list(_SIGNAL_BY_FAULT["delete_subtree"])
            if name == "wrong_gripper_param":
                expected = list(_SIGNAL_BY_FAULT["substitute_param"])
            if name == "wrong_action_place_for_screw":
                expected = list(_SIGNAL_BY_FAULT["replace_action"])
            if name == "wrong_initial_hold":
                expected = list(_SIGNAL_BY_FAULT["wrong_initial_hold"])
            detected = list(row.get("gap_types") or [])
            signal = bool(expected) and any(item in detected for item in expected)
            if not expected and name.startswith("block_"):
                signal = None
            rows.append(
                {
                    "suite": suite_name,
                    "scenario": name,
                    "planted_fault_class": fault,
                    "detected_gap_types": detected,
                    "expected_semantic_signal": expected,
                    "signal_detected": signal,
                    "gap_count": row.get("gap_count"),
                    "metrics": row.get("metrics"),
                }
            )
    return rows


def write_phase5_vs_phase4(
    phase5_harvest: Mapping[str, Any],
    *,
    phase4_path: Path = PHASE4_VS_PHASE3_JSON,
    json_path: Path = PHASE5_VS_PHASE4_JSON,
    md_path: Path = PHASE5_VS_PHASE4_MD,
) -> Dict[str, Any]:
    phase4 = _load_json(phase4_path)
    left = {"suites": phase4.get("phase4_harvest_suites") or phase4.get("suites") or {}}
    identity = causal_identity(left, phase5_harvest)
    table = diagnostic_table(phase5_harvest)
    payload = {
        "baseline_id": "phase5-vs-phase4",
        "policy": "causal_identity_expected",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "phase4_baseline": str(phase4_path),
        "do_not_overwrite_phase4": True,
        "identical": identity["identical"],
        "mismatches": identity["mismatches"],
        "suites": identity["suites"],
        "diagnostic_table": table,
        "phase5_harvest_suites": phase5_harvest.get("suites"),
        "note": (
            "Phase 5 adds observational causal-gap analysis. "
            "HP AC1/AC2/responsibility/root cause must match Phase 4. "
            "Gaps are not actual causes."
        ),
    }
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    md_path.write_text(_format_md(payload), encoding="utf-8")
    return payload


def _format_md(payload: Mapping[str, Any]) -> str:
    lines = [
        "# Phase 5 vs Phase 4",
        "",
        "Causal identity check. Gap analysis is observational only.",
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
                "| scenario | phase4 RC | phase5 RC | p4 AC1 | p5 AC1 | p4 AC2 | p5 AC2 | identical |",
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
    lines.extend(["## Diagnostic evaluation (not root-cause match)", "", 
                  "| suite | scenario | planted fault | detected gap types | hypothesized signal | signal detected? | gaps |",
                  "|---|---|---|---|---|---|---|"])
    for row in payload.get("diagnostic_table") or []:
        lines.append(
            "| {suite} | {scenario} | {planted_fault_class} | {detected} | {expected} | {signal_detected} | {gap_count} |".format(
                detected=", ".join(row.get("detected_gap_types") or []),
                expected=", ".join(row.get("expected_semantic_signal") or []),
                **row,
            )
        )
    lines.append("")
    mismatches = payload.get("mismatches") or []
    lines.extend(["## HP mismatches", ""])
    if not mismatches:
        lines.append("None. AC1 / AC2 / selected root cause / responsibility match Phase 4.")
    else:
        for row in mismatches:
            lines.append(f"- {row.get('suite')} / {row.get('scenario')}: {row.get('changed_fields')}")
    lines.append("")
    return "\n".join(lines) + "\n"
