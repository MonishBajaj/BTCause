"""Phase-14 vs Phase-13: final diagnosis is additive; causal truth must not change."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set

from btrace.integrations.evaluation.phase4_compare import causal_identity
from btrace.integrations.evaluation.phase5_compare import CHARACTERIZE, diagnostic_table
from btrace.integrations.evaluation.phase9_compare import _EXPECTED_FAMILY, _HYP_CHARACTERIZE
from btrace.integrations.evaluation.phase12_compare import semantic_identity
from btrace.integrations.evaluation.phase13_compare import (
    PHASE13_VS_PHASE12_JSON,
    characterize_replay,
    ledger_identity,
)
from btrace.integrations.evaluation.v1_baseline import _load_json

PHASE14_VS_PHASE13_JSON = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase14_vs_phase13.json"
)
PHASE14_VS_PHASE13_MD = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase14_vs_phase13.md"
)

_CRITICAL = (
    "block_change_tool",
    "block_pick_up",
    "block_screw",
    "null_effect_screw",
    "remove_hold_default_t0",
    "remove_hold_bulb_t8",
    "persistent_remove_clamp_hold",
    "delete_change_tool_branch",
    "insert_blocking_precondition",
    "wrong_gripper_param",
    "wrong_action_place_for_screw",
    "wrong_initial_hold",
)

# Evaluation-only planted family map. Never imported by diagnosis synthesis.
_PLANTED_FAMILY = dict(_EXPECTED_FAMILY)
_PLANTED_FAMILY.update(
    {
        "insert_blocking_precondition": ["STATE_REQUIREMENT_FAILURE", "MISSING_BEHAVIOR_CANDIDATE"],
        "remove_hold_bulb_t8": ["STATE_REQUIREMENT_FAILURE", "ENVIRONMENTAL_STATE_FAILURE"],
    }
)

_CAUSE_TYPE_TO_FAMILY = {
    "BT_STRUCTURE": ["MISSING_BEHAVIOR_CANDIDATE"],
    "BT_CONTROL_FLOW": ["MISSING_BEHAVIOR_CANDIDATE", "BEHAVIOR_EXECUTION_FAILURE"],
    "BEHAVIOR_EXECUTION": ["BEHAVIOR_EXECUTION_FAILURE"],
    "BEHAVIOR_EFFECT": ["BEHAVIOR_EFFECT_FAILURE"],
    "STATE": ["STATE_REQUIREMENT_FAILURE", "ENVIRONMENTAL_STATE_FAILURE"],
    "PARAMETER": ["PARAMETER_GROUNDING_MISMATCH"],
    "ENVIRONMENT": ["ENVIRONMENTAL_STATE_FAILURE", "STATE_REQUIREMENT_FAILURE"],
    "RUNTIME": ["UNMODELED_CAUSE"],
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


def _root_cause_fingerprint(payload: Mapping[str, Any]) -> Any:
    if not payload:
        return None
    rc = payload.get("root_cause")
    if rc is None and isinstance(payload.get("mission_explanation"), Mapping):
        rc = payload["mission_explanation"].get("root_cause")
    if isinstance(rc, Mapping):
        return {
            "node_name": rc.get("node_name"),
            "node_id": rc.get("node_id"),
            "responsibility": rc.get("responsibility"),
            "is_root_cause": rc.get("is_root_cause"),
        }
    return rc


def root_cause_identity(
    phase13_harvest: Mapping[str, Any], phase14_harvest: Mapping[str, Any]
) -> Dict[str, Any]:
    left = phase13_harvest.get("suites") or {}
    right = phase14_harvest.get("suites") or {}
    mismatches = []
    suites: Dict[str, Any] = {}
    identical = True
    for suite_name in sorted(set(left) | set(right)):
        lrows = {str(r.get("scenario")): r for r in (left.get(suite_name) or {}).get("rows") or []}
        rrows = {str(r.get("scenario")): r for r in (right.get(suite_name) or {}).get("rows") or []}
        comps = []
        n_ok = 0
        for name in sorted(set(lrows) | set(rrows)):
            fp13 = _root_cause_fingerprint(_load_step(lrows.get(name) or {}, "step5_explanation.json"))
            fp14 = _root_cause_fingerprint(_load_step(rrows.get(name) or {}, "step5_explanation.json"))
            match = fp13 == fp14
            n_ok += int(match)
            comps.append({"scenario": name, "identical": match})
            if not match:
                identical = False
                mismatches.append(
                    {"suite": suite_name, "scenario": name, "changed_fields": ["legacy_root_cause"]}
                )
        suites[suite_name] = {"n_identical": n_ok, "n_scenarios": len(comps), "comparisons": comps}
    return {"identical": identical, "mismatches": mismatches, "suites": suites}


def _replay_fingerprint(payload: Mapping[str, Any]) -> List[Dict[str, Any]]:
    rows = []
    for rec in payload.get("results") or []:
        rows.append(
            {
                "cause_id": rec.get("cause_id"),
                "replay_validation": rec.get("replay_validation"),
                "mission_outcome": rec.get("mission_outcome"),
                "initial_state_equivalence": rec.get("initial_state_equivalence"),
                "symbolic_replay_conflict": rec.get("symbolic_replay_conflict"),
            }
        )
    return sorted(rows, key=lambda r: str(r.get("cause_id")))


def replay_identity(
    phase13_harvest: Mapping[str, Any], phase14_harvest: Mapping[str, Any]
) -> Dict[str, Any]:
    left = phase13_harvest.get("suites") or {}
    right = phase14_harvest.get("suites") or {}
    mismatches = []
    suites: Dict[str, Any] = {}
    identical = True
    for suite_name in sorted(set(left) | set(right)):
        lrows = {str(r.get("scenario")): r for r in (left.get(suite_name) or {}).get("rows") or []}
        rrows = {str(r.get("scenario")): r for r in (right.get(suite_name) or {}).get("rows") or []}
        comps = []
        n_ok = 0
        for name in sorted(set(lrows) | set(rrows)):
            fp13 = _replay_fingerprint(_load_step(lrows.get(name) or {}, "step15_executable_replay.json"))
            fp14 = _replay_fingerprint(_load_step(rrows.get(name) or {}, "step15_executable_replay.json"))
            match = fp13 == fp14
            n_ok += int(match)
            comps.append({"scenario": name, "identical": match})
            if not match:
                identical = False
                mismatches.append(
                    {"suite": suite_name, "scenario": name, "changed_fields": ["executable_replay"]}
                )
        suites[suite_name] = {"n_identical": n_ok, "n_scenarios": len(comps), "comparisons": comps}
    return {"identical": identical, "mismatches": mismatches, "suites": suites}


def _families_from_diagnosis(diag: Mapping[str, Any]) -> Set[str]:
    families: Set[str] = set()
    primary = diag.get("primary_root_cause") or {}
    blobs: List[Mapping[str, Any]] = []
    if isinstance(primary, Mapping) and primary.get("cause_id") not in {
        None,
        "UNKNOWN",
        "MULTIPLE",
        "NO_REPLAY_CONFIRMED_ROOT",
    }:
        blobs.append(primary)
    for key in ("co_root_causes", "upstream_causes", "proximate_causes", "intermediate_causes"):
        for item in diag.get(key) or []:
            if isinstance(item, Mapping):
                blobs.append(item)
    for item in blobs:
        meta = item.get("metadata") or {}
        cause_id = str(item.get("cause_id") or "")
        hid = str(meta.get("hypothesis_id") or "")
        for blob in (cause_id, hid):
            for token in (
                "MISSING_BEHAVIOR_CANDIDATE",
                "BEHAVIOR_EXECUTION_FAILURE",
                "BEHAVIOR_EFFECT_FAILURE",
                "STATE_REQUIREMENT_FAILURE",
                "ENVIRONMENTAL_STATE_FAILURE",
                "PARAMETER_GROUNDING_MISMATCH",
            ):
                if token in blob:
                    families.add(token)
        for fam in _CAUSE_TYPE_TO_FAMILY.get(str(item.get("cause_type") or ""), []):
            families.add(fam)
        display = str(item.get("display") or item.get("actual_proposition") or "")
        if display.startswith("Present("):
            families.add("MISSING_BEHAVIOR_CANDIDATE")
        if display.startswith("BehaviorOutcome("):
            families.add("BEHAVIOR_EXECUTION_FAILURE")
        if display.startswith("State("):
            families.add("STATE_REQUIREMENT_FAILURE")
        if display.startswith("Parameter("):
            families.add("PARAMETER_GROUNDING_MISMATCH")
        if display.startswith("EnvironmentState("):
            families.add("ENVIRONMENTAL_STATE_FAILURE")
    return families


def _legacy_correct(row: Mapping[str, Any], expected: Sequence[str]) -> Optional[bool]:
    if not expected:
        return None
    explanation = _load_step(row, "step5_explanation.json")
    rc = _root_cause_fingerprint(explanation)
    if not rc or (isinstance(rc, Mapping) and not rc.get("node_name")):
        return False
    # Legacy BTRACE rarely exposes semantic family; treat non-empty root as
    # "available" and compare via planted node when present.
    expected_node = row.get("expected_root_cause") or row.get("ground_truth_node")
    if expected_node and isinstance(rc, Mapping):
        node = str(rc.get("node_name") or "")
        return expected_node in node or node in str(expected_node)
    return True


def characterize_diagnosis(harvest: Mapping[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for suite_name, suite in (harvest.get("suites") or {}).items():
        for row in suite.get("rows") or []:
            name = str(row.get("scenario") or "")
            if name not in _CRITICAL and name not in _HYP_CHARACTERIZE and name not in CHARACTERIZE:
                continue
            diag = _load_step(row, "step16_final_causal_diagnosis.json")
            explanation = _load_step(row, "step5_explanation.json")
            out[f"{suite_name}/{name}"] = {
                "legacy_root_cause": _root_cause_fingerprint(explanation),
                "primary_root_cause_v2": diag.get("primary_root_cause_v2"),
                "primary_root_cause_v2_display": diag.get("primary_root_cause_v2_display"),
                "cause_type": diag.get("cause_type"),
                "validation_class": diag.get("validation_class"),
                "upstream": [c.get("display") for c in (diag.get("upstream_causes") or [])],
                "intermediate": [c.get("display") for c in (diag.get("intermediate_causes") or [])],
                "proximate": [c.get("display") for c in (diag.get("proximate_causes") or [])],
                "alternatives": [c.get("display") for c in (diag.get("alternative_actual_causes") or [])],
                "explanandum_excluded": [
                    c.get("display") for c in (diag.get("explanandum_excluded") or [])
                ],
                "replay_contradicted": [
                    c.get("display") for c in (diag.get("replay_contradicted") or [])
                ],
                "co_roots": [c.get("display") for c in (diag.get("co_root_causes") or [])],
                "causal_chain": diag.get("causal_chain"),
                "selection_trace_primary": [
                    t
                    for t in (diag.get("selection_trace") or [])
                    if isinstance(t, Mapping) and t.get("decision") == "primary"
                ],
                "evidence_summary": diag.get("evidence_summary"),
            }
    return out


def evaluate_diagnosis(harvest: Mapping[str, Any]) -> Dict[str, Any]:
    rows: List[Dict[str, Any]] = []
    totals = {
        "n": 0,
        "primary_root_available": 0,
        "primary_root_match": 0,
        "root_family_match": 0,
        "upstream_cause_recall": 0,
        "proximate_cause_recall": 0,
        "unknown_rate_num": 0,
        "multiple_root_rate_num": 0,
        "replay_confirmed_primary": 0,
        "symbolic_only_primary": 0,
        "replay_contradicted_exclusion": 0,
        "replay_contradicted_scenarios": 0,
        "outcome_exclusion_accuracy": 0,
        "outcome_exclusion_applicable": 0,
        "legacy_correct_v2_wrong": 0,
        "legacy_wrong_v2_correct": 0,
        "both_correct": 0,
        "both_wrong": 0,
    }
    for suite_name, suite in (harvest.get("suites") or {}).items():
        for row in suite.get("rows") or []:
            name = str(row.get("scenario") or "")
            if name not in _PLANTED_FAMILY and name not in _CRITICAL:
                continue
            expected = list(_PLANTED_FAMILY.get(name) or [])
            diag = _load_step(row, "step16_final_causal_diagnosis.json")
            if not diag:
                continue
            totals["n"] += 1
            primary = diag.get("primary_root_cause_v2")
            available = primary not in {None, "UNKNOWN", "NO_REPLAY_CONFIRMED_ROOT"}
            totals["primary_root_available"] += int(available)
            if primary == "UNKNOWN" or primary == "NO_REPLAY_CONFIRMED_ROOT":
                totals["unknown_rate_num"] += 1
            if primary == "MULTIPLE":
                totals["multiple_root_rate_num"] += 1
            families = _families_from_diagnosis(diag)
            family_hit = bool(expected) and any(f in families for f in expected)
            totals["root_family_match"] += int(family_hit)
            # primary_root_match: primary/co-root family hits planted family
            primary_families = set()
            if primary == "MULTIPLE":
                primary_families = _families_from_diagnosis(
                    {
                        "primary_root_cause": None,
                        "co_root_causes": diag.get("co_root_causes") or [],
                    }
                )
            elif available:
                primary_families = _families_from_diagnosis(
                    {"primary_root_cause": diag.get("primary_root_cause") or {}}
                )
            primary_match = bool(expected) and any(f in primary_families for f in expected)
            totals["primary_root_match"] += int(primary_match)

            upstream_fams = set()
            for item in diag.get("upstream_causes") or []:
                upstream_fams |= _families_from_diagnosis({"primary_root_cause": item})
            proximate_fams = set()
            for item in diag.get("proximate_causes") or []:
                proximate_fams |= _families_from_diagnosis({"primary_root_cause": item})
            if expected:
                totals["upstream_cause_recall"] += int(any(f in upstream_fams | primary_families for f in expected))
                totals["proximate_cause_recall"] += int(
                    any(f in proximate_fams | primary_families for f in expected)
                )

            val = diag.get("validation_class")
            if available and val == "EXECUTABLE_REPLAY_CONFIRMED":
                totals["replay_confirmed_primary"] += 1
            if available and val in {
                "SYMBOLIC_CAUSAL_VALIDATED",
                "MULTI_STEP_SYMBOLIC_VALIDATED",
                "STRUCTURAL_COUNTERFACTUAL_VALIDATED",
            }:
                totals["symbolic_only_primary"] += 1

            contradicted = diag.get("replay_contradicted") or []
            if contradicted:
                totals["replay_contradicted_scenarios"] += 1
                primary_ids = {primary}
                for c in diag.get("co_root_causes") or []:
                    primary_ids.add(c.get("cause_id"))
                excluded_ok = all(c.get("cause_id") not in primary_ids for c in contradicted)
                totals["replay_contradicted_exclusion"] += int(excluded_ok)

            excluded = diag.get("explanandum_excluded") or []
            if excluded or any(
                (c.get("causal_position") == "OUTCOME")
                for c in (diag.get("selection_trace") or [])
                if isinstance(c, Mapping)
            ):
                totals["outcome_exclusion_applicable"] += 1
                # accuracy: no excluded cause appears as primary/co-root
                excluded_ids = {c.get("cause_id") for c in excluded}
                co_ids = {c.get("cause_id") for c in (diag.get("co_root_causes") or [])}
                ok = primary not in excluded_ids and excluded_ids.isdisjoint(co_ids)
                totals["outcome_exclusion_accuracy"] += int(ok)

            legacy_ok = _legacy_correct(row, expected)
            v2_ok = primary_match
            if legacy_ok is True and not v2_ok:
                totals["legacy_correct_v2_wrong"] += 1
            elif legacy_ok is False and v2_ok:
                totals["legacy_wrong_v2_correct"] += 1
            elif legacy_ok is True and v2_ok:
                totals["both_correct"] += 1
            else:
                totals["both_wrong"] += 1

            rows.append(
                {
                    "suite": suite_name,
                    "scenario": name,
                    "expected_family": expected,
                    "detected_families": sorted(families),
                    "primary_root_cause_v2": primary,
                    "primary_root_cause_v2_display": diag.get("primary_root_cause_v2_display"),
                    "cause_type": diag.get("cause_type"),
                    "validation_class": diag.get("validation_class"),
                    "primary_root_available": available,
                    "primary_root_match": primary_match,
                    "root_family_match": family_hit,
                    "legacy_correct": legacy_ok,
                    "v2_correct": v2_ok,
                    "replay_contradicted": [c.get("cause_id") for c in contradicted],
                    "explanandum_excluded": [c.get("cause_id") for c in excluded],
                }
            )

    n = max(totals["n"], 1)
    metrics = {
        "primary_root_available": totals["primary_root_available"] / n,
        "primary_root_match": totals["primary_root_match"] / n,
        "root_family_match": totals["root_family_match"] / n,
        "upstream_cause_recall": totals["upstream_cause_recall"] / n,
        "proximate_cause_recall": totals["proximate_cause_recall"] / n,
        "unknown_rate": totals["unknown_rate_num"] / n,
        "multiple_root_rate": totals["multiple_root_rate_num"] / n,
        "replay_confirmed_primary_rate": totals["replay_confirmed_primary"] / n,
        "symbolic_only_primary_rate": totals["symbolic_only_primary"] / n,
        "replay_contradicted_exclusion_rate": (
            totals["replay_contradicted_exclusion"] / totals["replay_contradicted_scenarios"]
            if totals["replay_contradicted_scenarios"]
            else None
        ),
        "outcome_exclusion_accuracy": (
            totals["outcome_exclusion_accuracy"] / totals["outcome_exclusion_applicable"]
            if totals["outcome_exclusion_applicable"]
            else None
        ),
        "legacy_vs_v2_improvement": {
            "legacy_correct_v2_wrong": totals["legacy_correct_v2_wrong"],
            "legacy_wrong_v2_correct": totals["legacy_wrong_v2_correct"],
            "both_correct": totals["both_correct"],
            "both_wrong": totals["both_wrong"],
            "net_v2_gain": totals["legacy_wrong_v2_correct"] - totals["legacy_correct_v2_wrong"],
        },
        "n_scenarios": totals["n"],
    }
    return {"metrics": metrics, "rows": rows}


def write_phase14_vs_phase13(
    phase14_harvest: Mapping[str, Any],
    *,
    phase13_path: Path = PHASE13_VS_PHASE12_JSON,
    json_path: Path = PHASE14_VS_PHASE13_JSON,
    md_path: Path = PHASE14_VS_PHASE13_MD,
) -> Dict[str, Any]:
    phase13 = _load_json(phase13_path)
    left = {"suites": phase13.get("phase13_harvest_suites") or phase13.get("suites") or {}}
    identity = causal_identity(left, phase14_harvest)
    sem_id = semantic_identity(left, phase14_harvest)
    led_id = ledger_identity(left, phase14_harvest)
    rc_id = root_cause_identity(left, phase14_harvest)
    rp_id = replay_identity(left, phase14_harvest)
    table = diagnostic_table(phase14_harvest)
    replay = characterize_replay(phase14_harvest)
    diagnosis = characterize_diagnosis(phase14_harvest)
    evaluation = evaluate_diagnosis(phase14_harvest)
    identical = bool(
        identity["identical"]
        and sem_id["identical"]
        and led_id["identical"]
        and rc_id["identical"]
        and rp_id["identical"]
    )
    payload = {
        "baseline_id": "phase14-vs-phase13",
        "policy": "causal_identity_expected_plus_additive_diagnosis",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "phase13_baseline": str(phase13_path),
        "do_not_overwrite_phase13": True,
        "identical": identical,
        "hp_identical": identity["identical"],
        "semantic_identical": sem_id["identical"],
        "ledger_identical": led_id["identical"],
        "legacy_root_cause_identical": rc_id["identical"],
        "replay_identical": rp_id["identical"],
        "mismatches": (identity["mismatches"] or [])
        + (sem_id["mismatches"] or [])
        + (led_id["mismatches"] or [])
        + (rc_id["mismatches"] or [])
        + (rp_id["mismatches"] or []),
        "suites": identity["suites"],
        "semantic_identity_suites": sem_id["suites"],
        "ledger_identity_suites": led_id["suites"],
        "legacy_root_cause_identity_suites": rc_id["suites"],
        "replay_identity_suites": rp_id["suites"],
        "diagnostic_table": table,
        "replay": replay,
        "final_diagnosis": diagnosis,
        "evaluation": evaluation,
        "phase14_harvest_suites": phase14_harvest.get("suites"),
        "note": (
            "Phase 14 adds FinalCausalDiagnosis / primary_root_cause_v2. "
            "Legacy HP, Phase-11 semantic truth, Phase-12 ledger core, Phase-13 "
            "replay fingerprints, and MissionExplanation.root_cause must match "
            "Phase 13. Diagnosis selection is topology-first with no numeric score."
        ),
    }
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    md_path.write_text(_format_md(payload), encoding="utf-8")
    return payload


def _format_md(payload: Mapping[str, Any]) -> str:
    lines = [
        "# Phase 14 vs Phase 13",
        "",
        "Legacy HP, semantic AC, ledger core, replay fingerprints, and",
        "`MissionExplanation.root_cause` must be identical.",
        "Final causal diagnosis (v2) is additive.",
        "",
        f"generated_at_utc: {payload.get('generated_at_utc')}",
        "",
        f"identical: {payload.get('identical')}",
        f"hp_identical: {payload.get('hp_identical')}",
        f"semantic_identical: {payload.get('semantic_identical')}",
        f"ledger_identical: {payload.get('ledger_identical')}",
        f"legacy_root_cause_identical: {payload.get('legacy_root_cause_identical')}",
        f"replay_identical: {payload.get('replay_identical')}",
        "",
        str(payload.get("note")),
        "",
        "## Evaluation metrics",
        "",
    ]
    metrics = ((payload.get("evaluation") or {}).get("metrics") or {})
    for key, value in metrics.items():
        lines.append(f"- {key}: {value}")
    lines.extend(["", "## Scenario diagnosis (critical)", ""])
    for key, rec in (payload.get("final_diagnosis") or {}).items():
        lines.extend(
            [
                f"### {key}",
                "",
                f"- Legacy BTRACE: {rec.get('legacy_root_cause')}",
                f"- Primary root v2: {rec.get('primary_root_cause_v2_display') or rec.get('primary_root_cause_v2')}",
                f"- Cause type: {rec.get('cause_type')}",
                f"- Validation: {rec.get('validation_class')}",
                f"- Intermediate: {rec.get('intermediate')}",
                f"- Proximate: {rec.get('proximate')}",
                f"- Alternatives: {rec.get('alternatives')}",
                f"- Excluded outcome causes: {rec.get('explanandum_excluded')}",
                f"- Replay contradicted: {rec.get('replay_contradicted')}",
                f"- Why selected: {rec.get('selection_trace_primary')}",
                "",
            ]
        )
    lines.extend(["## Mismatches", ""])
    mismatches = payload.get("mismatches") or []
    if not mismatches:
        lines.append(
            "None. HP, semantic AC, ledger core, replay, and legacy root_cause match Phase 13."
        )
    else:
        for row in mismatches:
            lines.append(f"- {row.get('suite')} / {row.get('scenario')}: {row.get('changed_fields')}")
    lines.append("")
    return "\n".join(lines) + "\n"
