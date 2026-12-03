"""Phase-13 vs Phase-12: replay is additive. Causal truth values must not change."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping

from btrace.integrations.evaluation.phase4_compare import causal_identity
from btrace.integrations.evaluation.phase5_compare import CHARACTERIZE, diagnostic_table
from btrace.integrations.evaluation.phase9_compare import _EXPECTED_FAMILY, _HYP_CHARACTERIZE
from btrace.integrations.evaluation.phase12_compare import (
    PHASE12_VS_PHASE11_JSON,
    _load_step,
    semantic_identity,
)
from btrace.integrations.evaluation.v1_baseline import _load_json

PHASE13_VS_PHASE12_JSON = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase13_vs_phase12.json"
)
PHASE13_VS_PHASE12_MD = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase13_vs_phase12.md"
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
    "wrong_initial_hold",
    "persistent_remove_clamp_hold",
)

_LEDGER_CORE_FIELDS = (
    "cause_id",
    "source",
    "actual_cause",
    "ac1",
    "ac2",
    "ac3",
    "admissibility",
    "causal_position",
    "evidence_method",
    "ancestry",
    "descendants",
    "needs_stronger_validation",
)


def _ledger_fingerprint(payload: Mapping[str, Any]) -> Dict[str, Any]:
    entries = []
    for rec in payload.get("entries") or []:
        entries.append({field: rec.get(field) for field in _LEDGER_CORE_FIELDS})
    return {
        "entries": sorted(entries, key=lambda r: str(r.get("cause_id"))),
        "admissible": list(payload.get("admissible_actual_causes") or []),
        "excluded": list(payload.get("explanandum_excluded_actual_causes") or []),
        "upstream": list(payload.get("upstream_actual_causes") or []),
        "intermediate": list(payload.get("intermediate_actual_causes") or []),
        "proximate": list(payload.get("proximate_actual_causes") or []),
        "needs_replay": list(payload.get("needs_stronger_validation") or []),
    }


def ledger_identity(phase12_harvest: Mapping[str, Any], phase13_harvest: Mapping[str, Any]) -> Dict[str, Any]:
    left = phase12_harvest.get("suites") or {}
    right = phase13_harvest.get("suites") or {}
    mismatches = []
    suites: Dict[str, Any] = {}
    identical = True
    for suite_name in sorted(set(left) | set(right)):
        lrows = {str(r.get("scenario")): r for r in (left.get(suite_name) or {}).get("rows") or []}
        rrows = {str(r.get("scenario")): r for r in (right.get(suite_name) or {}).get("rows") or []}
        comps = []
        n_ok = 0
        for name in sorted(set(lrows) | set(rrows)):
            fp12 = _ledger_fingerprint(_load_step(lrows.get(name) or {}, "step14_causal_evidence_ledger.json"))
            fp13 = _ledger_fingerprint(_load_step(rrows.get(name) or {}, "step14_causal_evidence_ledger.json"))
            match = fp12 == fp13
            n_ok += int(match)
            comps.append({"scenario": name, "identical": match})
            if not match:
                identical = False
                mismatches.append(
                    {"suite": suite_name, "scenario": name, "changed_fields": ["phase12_ledger_core"]}
                )
        suites[suite_name] = {"n_identical": n_ok, "n_scenarios": len(comps), "comparisons": comps}
    return {"identical": identical, "mismatches": mismatches, "suites": suites}


def characterize_replay(harvest: Mapping[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    totals = {
        "replay_candidates": 0,
        "replay_supported": 0,
        "replay_confirmed": 0,
        "replay_contradicted": 0,
        "replay_inconclusive": 0,
        "replay_unsupported": 0,
        "symbolic_vs_replay_agreement": 0,
        "symbolic_vs_replay_conflict": 0,
        "structural_control_agreement": 0,
    }
    for suite_name, suite in (harvest.get("suites") or {}).items():
        for row in suite.get("rows") or []:
            name = str(row.get("scenario") or "")
            if name not in _CRITICAL and name not in _HYP_CHARACTERIZE and name not in CHARACTERIZE:
                continue
            payload = _load_step(row, "step15_executable_replay.json")
            ledger = _load_step(row, "step14_causal_evidence_ledger.json")
            causes = _load_step(row, "step13_semantic_actual_causes.json")
            explanation = _load_step(row, "step5_explanation.json")
            metrics = payload.get("metrics") or {}
            for key in totals:
                if isinstance(metrics.get(key), int):
                    totals[key] += metrics[key]
            results = []
            for rec in payload.get("results") or []:
                results.append(
                    {
                        "cause_id": rec.get("cause_id"),
                        "replay_validation": rec.get("replay_validation"),
                        "mission_outcome": rec.get("mission_outcome"),
                        "runtime_outcome": rec.get("runtime_outcome"),
                        "initial_state_equivalence": rec.get("initial_state_equivalence"),
                        "symbolic_evidence_method": rec.get("symbolic_evidence_method"),
                        "replay_evidence_method": rec.get("replay_evidence_method"),
                        "symbolic_replay_conflict": rec.get("symbolic_replay_conflict"),
                        "insertion_context": rec.get("insertion_context"),
                        "limitations": rec.get("limitations"),
                        "first_divergence_tick": rec.get("first_divergence_tick"),
                        "first_divergence_behavior": rec.get("first_divergence_behavior"),
                    }
                )
            ledger_replay = []
            for rec in ledger.get("entries") or []:
                if rec.get("replay_validation") or rec.get("symbolic_replay_conflict"):
                    ledger_replay.append(
                        {
                            "cause_id": rec.get("cause_id"),
                            "actual_cause": rec.get("actual_cause"),
                            "evidence_method": rec.get("evidence_method"),
                            "provenance": rec.get("provenance"),
                            "replay_validation": rec.get("replay_validation"),
                            "symbolic_replay_conflict": rec.get("symbolic_replay_conflict"),
                        }
                    )
            out[f"{suite_name}/{name}"] = {
                "metrics": metrics,
                "results": results,
                "ledger_replay": ledger_replay,
                "root_cause": (explanation.get("root_cause") if isinstance(explanation, dict) else None)
                or explanation.get("mission_explanation", {}).get("root_cause")
                if isinstance(explanation, dict)
                else None,
                "semantic_actual_causes": [
                    r.get("hypothesis_id")
                    for r in (causes.get("results") or [])
                    if r.get("is_actual_cause")
                ],
            }
    out["_totals"] = totals
    return out


def ground_truth_replay(harvest: Mapping[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for suite_name, suite in (harvest.get("suites") or {}).items():
        for row in suite.get("rows") or []:
            name = str(row.get("scenario") or "")
            if name not in CHARACTERIZE and name not in _HYP_CHARACTERIZE:
                continue
            payload = _load_step(row, "step15_executable_replay.json")
            expected = list(_EXPECTED_FAMILY.get(name) or [])
            confirmed = []
            contradicted = []
            for rec in payload.get("results") or []:
                hyp = ((rec.get("metadata") or {}).get("hypothesis_type"))
                if rec.get("replay_validation") == "CONFIRMS_SYMBOLIC_CAUSE":
                    confirmed.append({"cause_id": rec.get("cause_id"), "hypothesis_type": hyp})
                if rec.get("replay_validation") == "CONTRADICTS_SYMBOLIC_CAUSE":
                    contradicted.append({"cause_id": rec.get("cause_id"), "hypothesis_type": hyp})
            planted_confirmed = any(
                (c.get("hypothesis_type") in expected) for c in confirmed
            ) if expected else None
            rows.append(
                {
                    "suite": suite_name,
                    "scenario": name,
                    "expected_family": expected,
                    "planted_cause_replay_confirmation": planted_confirmed,
                    "confirmed": confirmed,
                    "contradicted": contradicted,
                    "note": (
                        "Planted labels are evaluation-only. Replay interventions were "
                        "constructed from independently inferred semantic causes."
                    ),
                }
            )
    return rows


def write_phase13_vs_phase12(
    phase13_harvest: Mapping[str, Any],
    *,
    phase12_path: Path = PHASE12_VS_PHASE11_JSON,
    json_path: Path = PHASE13_VS_PHASE12_JSON,
    md_path: Path = PHASE13_VS_PHASE12_MD,
) -> Dict[str, Any]:
    phase12 = _load_json(phase12_path)
    left = {"suites": phase12.get("phase12_harvest_suites") or phase12.get("suites") or {}}
    identity = causal_identity(left, phase13_harvest)
    sem_id = semantic_identity(left, phase13_harvest)
    led_id = ledger_identity(left, phase13_harvest)
    table = diagnostic_table(phase13_harvest)
    replay = characterize_replay(phase13_harvest)
    gt = ground_truth_replay(phase13_harvest)
    identical = bool(identity["identical"] and sem_id["identical"] and led_id["identical"])
    payload = {
        "baseline_id": "phase13-vs-phase12",
        "policy": "causal_identity_expected",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "phase12_baseline": str(phase12_path),
        "do_not_overwrite_phase12": True,
        "identical": identical,
        "hp_identical": identity["identical"],
        "semantic_identical": sem_id["identical"],
        "ledger_identical": led_id["identical"],
        "mismatches": (identity["mismatches"] or [])
        + (sem_id["mismatches"] or [])
        + (led_id["mismatches"] or []),
        "suites": identity["suites"],
        "semantic_identity_suites": sem_id["suites"],
        "ledger_identity_suites": led_id["suites"],
        "diagnostic_table": table,
        "replay": replay,
        "ground_truth_eval": gt,
        "phase13_harvest_suites": phase13_harvest.get("suites"),
        "note": (
            "Phase 13 adds executable replay evidence. Legacy HP, Phase-11 semantic "
            "actual-cause truth, Phase-12 admissibility/ancestry, and "
            "MissionExplanation.root_cause must match Phase 12. Replay does not "
            "select a final root cause."
        ),
    }
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    md_path.write_text(_format_md(payload), encoding="utf-8")
    return payload


def _format_md(payload: Mapping[str, Any]) -> str:
    lines = [
        "# Phase 13 vs Phase 12",
        "",
        "Legacy HP, Phase-11 semantic truth, and Phase-12 ledger core must be identical.",
        "Executable replay is a new additive evidence layer.",
        "",
        f"generated_at_utc: {payload.get('generated_at_utc')}",
        "",
        f"identical: {payload.get('identical')}",
        f"hp_identical: {payload.get('hp_identical')}",
        f"semantic_identical: {payload.get('semantic_identical')}",
        f"ledger_identical: {payload.get('ledger_identical')}",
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
            ]
        )
    totals = ((payload.get("replay") or {}).get("_totals") or {})
    lines.extend(
        [
            "## Replay totals",
            "",
            f"candidates: {totals.get('replay_candidates')}",
            f"confirmed: {totals.get('replay_confirmed')}",
            f"contradicted: {totals.get('replay_contradicted')}",
            f"inconclusive: {totals.get('replay_inconclusive')}",
            f"unsupported: {totals.get('replay_unsupported')}",
            f"symbolic/replay conflict: {totals.get('symbolic_vs_replay_conflict')}",
            f"structural control agreement: {totals.get('structural_control_agreement')}",
            "",
            "## Replay characterization",
            "",
        ]
    )
    for key, rec in (payload.get("replay") or {}).items():
        if key == "_totals":
            continue
        lines.append(f"### {key}")
        lines.append(f"metrics: {rec.get('metrics')}")
        for row in rec.get("results") or []:
            lines.append(
                "  {cause_id} val={replay_validation} mission={mission_outcome} "
                "init={initial_state_equivalence} conflict={symbolic_replay_conflict} "
                "insert={insertion_context} lim={limitations}".format(**row)
            )
        lines.append("")
    lines.extend(["## Ground-truth (evaluation only)", ""])
    lines.append("| suite | scenario | planted_replay_confirmed | n_confirmed | n_contradicted |")
    lines.append("|---|---|---|---|---|")
    for row in payload.get("ground_truth_eval") or []:
        lines.append(
            "| {suite} | {scenario} | {planted_cause_replay_confirmation} | {n_c} | {n_x} |".format(
                n_c=len(row.get("confirmed") or []),
                n_x=len(row.get("contradicted") or []),
                **row,
            )
        )
    lines.append("")
    mismatches = payload.get("mismatches") or []
    lines.extend(["## Mismatches", ""])
    if not mismatches:
        lines.append("None. HP, semantic AC, and Phase-12 ledger core match.")
    else:
        for row in mismatches:
            lines.append(f"- {row.get('suite')} / {row.get('scenario')}: {row.get('changed_fields')}")
    lines.append("")
    lines.append("Final root-cause ranking has not been performed.")
    lines.append("")
    return "\n".join(lines) + "\n"
