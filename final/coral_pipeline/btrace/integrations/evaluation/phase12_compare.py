"""Phase-12 vs Phase-11 causal identity. Ledger is reconciliation only."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from btrace.integrations.evaluation.phase4_compare import causal_identity
from btrace.integrations.evaluation.phase5_compare import CHARACTERIZE, diagnostic_table
from btrace.integrations.evaluation.phase9_compare import _EXPECTED_FAMILY, _HYP_CHARACTERIZE
from btrace.integrations.evaluation.phase11_compare import PHASE11_VS_PHASE10_JSON
from btrace.integrations.evaluation.v1_baseline import _load_json

PHASE12_VS_PHASE11_JSON = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase12_vs_phase11.json"
)
PHASE12_VS_PHASE11_MD = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase12_vs_phase11.md"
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


def _semantic_fingerprint(payload: Mapping[str, Any]) -> List[Dict[str, Any]]:
    rows = []
    for rec in payload.get("results") or []:
        rows.append(
            {
                "hypothesis_id": rec.get("hypothesis_id"),
                "is_actual_cause": rec.get("is_actual_cause"),
                "ac1_passed": rec.get("ac1_passed"),
                "ac2_passed": rec.get("ac2_passed"),
                "ac3_passed": rec.get("ac3_passed"),
                "causal_status": rec.get("causal_status"),
            }
        )
    return sorted(rows, key=lambda r: str(r.get("hypothesis_id")))


def semantic_identity(phase11_harvest: Mapping[str, Any], phase12_harvest: Mapping[str, Any]) -> Dict[str, Any]:
    left = phase11_harvest.get("suites") or {}
    right = phase12_harvest.get("suites") or {}
    mismatches = []
    suites: Dict[str, Any] = {}
    identical = True
    for suite_name in sorted(set(left) | set(right)):
        lrows = {str(r.get("scenario")): r for r in (left.get(suite_name) or {}).get("rows") or []}
        rrows = {str(r.get("scenario")): r for r in (right.get(suite_name) or {}).get("rows") or []}
        comps = []
        n_ok = 0
        for name in sorted(set(lrows) | set(rrows)):
            fp11 = _semantic_fingerprint(_load_step(lrows.get(name) or {}, "step13_semantic_actual_causes.json"))
            fp12 = _semantic_fingerprint(_load_step(rrows.get(name) or {}, "step13_semantic_actual_causes.json"))
            match = fp11 == fp12
            n_ok += int(match)
            comps.append({"scenario": name, "identical": match})
            if not match:
                identical = False
                mismatches.append({"suite": suite_name, "scenario": name, "changed_fields": ["semantic_actual_causes"]})
        suites[suite_name] = {"n_identical": n_ok, "n_scenarios": len(comps), "comparisons": comps}
    return {"identical": identical, "mismatches": mismatches, "suites": suites}


def characterize_ledger(harvest: Mapping[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for suite_name, suite in (harvest.get("suites") or {}).items():
        for row in suite.get("rows") or []:
            name = str(row.get("scenario") or "")
            if name not in _CRITICAL and name not in _HYP_CHARACTERIZE:
                continue
            payload = _load_step(row, "step14_causal_evidence_ledger.json")
            entries = []
            for rec in payload.get("entries") or []:
                if not rec.get("actual_cause") and rec.get("source") != "LEGACY_HP":
                    continue
                if rec.get("actual_cause") or rec.get("admissibility") == "EXPLANANDUM_EXCLUDED":
                    entries.append(
                        {
                            "cause_id": rec.get("cause_id"),
                            "source": rec.get("source"),
                            "role": rec.get("semantic_role"),
                            "position": rec.get("causal_position"),
                            "admissibility": rec.get("admissibility"),
                            "actual_cause": rec.get("actual_cause"),
                            "evidence_method": rec.get("evidence_method"),
                            "needs_stronger_validation": rec.get("needs_stronger_validation"),
                            "ancestry": rec.get("ancestry"),
                            "variables": [v.get("variable_id") for v in rec.get("causal_variables") or []],
                        }
                    )
            out[f"{suite_name}/{name}"] = {
                "metrics": payload.get("metrics"),
                "pools": {
                    "admissible": payload.get("admissible_actual_causes"),
                    "excluded": payload.get("explanandum_excluded_actual_causes"),
                    "upstream": payload.get("upstream_actual_causes"),
                    "intermediate": payload.get("intermediate_actual_causes"),
                    "proximate": payload.get("proximate_actual_causes"),
                    "needs_replay": payload.get("needs_stronger_validation"),
                },
                "reconciliation": payload.get("reconciliation"),
                "relations": payload.get("relations"),
                "minimal_sets": payload.get("minimal_sets"),
                "inconclusive_count": len(payload.get("inconclusive") or []),
                "entries": entries,
            }
    return out


def ground_truth_eval(harvest: Mapping[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for suite_name, suite in (harvest.get("suites") or {}).items():
        for row in suite.get("rows") or []:
            name = str(row.get("scenario") or "")
            if name not in CHARACTERIZE and name not in _HYP_CHARACTERIZE:
                continue
            payload = _load_step(row, "step14_causal_evidence_ledger.json")
            expected = list(_EXPECTED_FAMILY.get(name) or [])
            admissible = []
            excluded_outcome = []
            accidental_exclude = []
            for rec in payload.get("entries") or []:
                if rec.get("admissibility") == "EXPLANANDUM_EXCLUDED" and rec.get("actual_cause"):
                    excluded_outcome.append(rec.get("cause_id"))
                if rec.get("admissibility") not in {"ADMISSIBLE"} and rec.get("actual_cause"):
                    if rec.get("semantic_role") not in {"OUTCOME"}:
                        accidental_exclude.append(
                            {"id": rec.get("cause_id"), "role": rec.get("semantic_role"), "adm": rec.get("admissibility")}
                        )
                if rec.get("cause_id") in (payload.get("admissible_actual_causes") or []):
                    admissible.append(rec)
            hyp_types = {
                (rec.get("metadata") or {}).get("hypothesis_type") or rec.get("semantic_role")
                for rec in admissible
            }
            planted_in_admissible = any(
                (rec.get("metadata") or {}).get("hypothesis_type") in expected for rec in admissible
            )
            planted_in_upstream = any(
                rec.get("cause_id") in (payload.get("upstream_actual_causes") or [])
                and (rec.get("metadata") or {}).get("hypothesis_type") in expected
                for rec in payload.get("entries") or []
            )
            rows.append(
                {
                    "suite": suite_name,
                    "scenario": name,
                    "expected_family": expected,
                    "planted_in_admissible": planted_in_admissible,
                    "planted_in_upstream": planted_in_upstream,
                    "legacy_outcome_excluded": excluded_outcome,
                    "non_outcome_excluded": accidental_exclude,
                    "admissible_roles": sorted({r.get("semantic_role") for r in admissible}),
                }
            )
            _ = hyp_types
    return rows


def write_phase12_vs_phase11(
    phase12_harvest: Mapping[str, Any],
    *,
    phase11_path: Path = PHASE11_VS_PHASE10_JSON,
    json_path: Path = PHASE12_VS_PHASE11_JSON,
    md_path: Path = PHASE12_VS_PHASE11_MD,
) -> Dict[str, Any]:
    phase11 = _load_json(phase11_path)
    left = {"suites": phase11.get("phase11_harvest_suites") or phase11.get("suites") or {}}
    identity = causal_identity(left, phase12_harvest)
    sem_id = semantic_identity(left, phase12_harvest)
    table = diagnostic_table(phase12_harvest)
    characterization = characterize_ledger(phase12_harvest)
    gt = ground_truth_eval(phase12_harvest)
    payload = {
        "baseline_id": "phase12-vs-phase11",
        "policy": "causal_identity_expected",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "phase11_baseline": str(phase11_path),
        "do_not_overwrite_phase11": True,
        "identical": bool(identity["identical"] and sem_id["identical"]),
        "hp_identical": identity["identical"],
        "semantic_identical": sem_id["identical"],
        "mismatches": (identity["mismatches"] or []) + (sem_id["mismatches"] or []),
        "suites": identity["suites"],
        "semantic_identity_suites": sem_id["suites"],
        "diagnostic_table": table,
        "characterization": characterization,
        "ground_truth_eval": gt,
        "phase12_harvest_suites": phase12_harvest.get("suites"),
        "note": (
            "Phase 12 adds a causal evidence ledger. Legacy HP AC1/AC2/responsibility/"
            "root_cause and Phase-11 semantic actual-cause truth values must match Phase 11. "
            "The ledger does not select MissionExplanation.root_cause."
        ),
    }
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    md_path.write_text(_format_md(payload), encoding="utf-8")
    return payload


def _format_md(payload: Mapping[str, Any]) -> str:
    lines = [
        "# Phase 12 vs Phase 11",
        "",
        "Legacy HP and Phase-11 semantic truth values must be identical.",
        "The causal evidence ledger is a new parallel output.",
        "",
        f"generated_at_utc: {payload.get('generated_at_utc')}",
        "",
        f"identical: {payload.get('identical')}",
        f"hp_identical: {payload.get('hp_identical')}",
        f"semantic_identical: {payload.get('semantic_identical')}",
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
    lines.extend(["## Ledger characterization", ""])
    for key, rec in (payload.get("characterization") or {}).items():
        lines.append(f"### {key}")
        lines.append(f"metrics: {rec.get('metrics')}")
        lines.append(f"pools: {rec.get('pools')}")
        for row in rec.get("entries") or []:
            lines.append(
                "  {source} {cause_id} role={role} pos={position} adm={admissibility} "
                "cause={actual_cause} ev={evidence_method} replay={needs_stronger_validation} "
                "vars={variables} anc={ancestry}".format(**row)
            )
        lines.append("")
    lines.extend(["## Ground-truth (evaluation only)", ""])
    lines.append("| suite | scenario | planted_admissible | planted_upstream | outcome_excluded | accidental_exclude |")
    lines.append("|---|---|---|---|---|---|")
    for row in payload.get("ground_truth_eval") or []:
        lines.append(
            "| {suite} | {scenario} | {planted_in_admissible} | {planted_in_upstream} | "
            "{n_out} | {n_acc} |".format(
                n_out=len(row.get("legacy_outcome_excluded") or []),
                n_acc=len(row.get("non_outcome_excluded") or []),
                **row,
            )
        )
    lines.append("")
    mismatches = payload.get("mismatches") or []
    lines.extend(["## Mismatches", ""])
    if not mismatches:
        lines.append("None. HP and Phase-11 semantic actual-cause truth values match.")
    else:
        for row in mismatches:
            lines.append(f"- {row.get('suite')} / {row.get('scenario')}: {row.get('changed_fields')}")
    lines.append("")
    return "\n".join(lines) + "\n"
