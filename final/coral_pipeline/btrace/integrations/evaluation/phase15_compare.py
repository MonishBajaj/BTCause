"""Phase-15 vs Phase-14: evaluation-only coverage; causal fingerprints must match."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from btrace.integrations.evaluation.causal_coverage import (
    ANALYZE_SCENARIOS,
    PHASE15_OUT,
    analyze_all,
)
from btrace.integrations.evaluation.same_benchmark_v2 import OUT_ROOT as SAME_BENCHMARK_ROOT
from btrace.integrations.evaluation.v1_baseline import _load_json

PHASE15_VS_PHASE14_JSON = PHASE15_OUT / "phase15_vs_phase14.json"
PHASE15_VS_PHASE14_MD = PHASE15_OUT / "phase15_vs_phase14.md"

_LEDGER_FIELDS = (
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
)


def _dir(suite: str, scenario: str, root: Path) -> Path:
    if suite == "tier2":
        nested = root / "tier2" / scenario / "btrace"
        return nested if nested.is_dir() else root / "tier2" / scenario
    return root / "phase6" / scenario


def _fp_diagnosis(path: Path) -> Any:
    if not path.is_file():
        return None
    payload = _load_json(path)
    return {
        "primary_root_cause_v2": payload.get("primary_root_cause_v2"),
        "display": payload.get("primary_root_cause_v2_display"),
        "validation_class": payload.get("validation_class"),
        "cause_type": payload.get("cause_type"),
    }


def _fp_ac(path: Path) -> Any:
    if not path.is_file():
        return None
    payload = _load_json(path)
    rows = []
    for r in payload.get("results") or []:
        rows.append(
            {
                "hypothesis_id": r.get("hypothesis_id"),
                "is_actual_cause": r.get("is_actual_cause"),
                "ac1_passed": r.get("ac1_passed"),
                "ac2_passed": r.get("ac2_passed"),
                "ac3_passed": r.get("ac3_passed"),
                "causal_status": r.get("causal_status"),
            }
        )
    return sorted(rows, key=lambda x: str(x.get("hypothesis_id")))


def _fp_hyp(path: Path) -> Any:
    if not path.is_file():
        return None
    payload = _load_json(path)
    rows = [
        {"hypothesis_id": h.get("hypothesis_id"), "hypothesis_type": h.get("hypothesis_type")}
        for h in payload.get("hypotheses") or []
    ]
    return sorted(rows, key=lambda x: str(x.get("hypothesis_id")))


def _fp_cf(path: Path) -> Any:
    if not path.is_file():
        return None
    payload = _load_json(path)
    rows = [
        {
            "hypothesis_id": r.get("hypothesis_id"),
            "counterfactual_outcome": r.get("counterfactual_outcome"),
            "counterfactual_validation": r.get("counterfactual_validation"),
            "intervention_type": r.get("intervention_type"),
        }
        for r in payload.get("results") or []
    ]
    return sorted(rows, key=lambda x: str(x.get("hypothesis_id")))


def _fp_ledger(path: Path) -> Any:
    if not path.is_file():
        return None
    payload = _load_json(path)
    rows = [{f: e.get(f) for f in _LEDGER_FIELDS} for e in payload.get("entries") or []]
    return sorted(rows, key=lambda x: str(x.get("cause_id")))


def _fp_replay(path: Path) -> Any:
    if not path.is_file():
        return None
    payload = _load_json(path)
    rows = [
        {
            "cause_id": r.get("cause_id"),
            "replay_validation": r.get("replay_validation"),
            "mission_outcome": r.get("mission_outcome"),
            "symbolic_replay_conflict": r.get("symbolic_replay_conflict"),
        }
        for r in payload.get("results") or []
    ]
    return sorted(rows, key=lambda x: str(x.get("cause_id")))


def compare_same_benchmark_to_phase14_scratch(
    *,
    same_root: Path = SAME_BENCHMARK_ROOT,
    phase14_tier2: Path,
    phase14_phase6: Path,
) -> Dict[str, Any]:
    """Compare overlapping scenarios' causal fingerprints (eval-only identity)."""
    mismatches: List[Dict[str, Any]] = []
    comparisons: List[Dict[str, Any]] = []
    identical = True
    mapping = {
        "tier2": phase14_tier2,
        "phase6": phase14_phase6,
    }
    for suite, scenario in ANALYZE_SCENARIOS:
        left = _dir(suite, scenario, same_root)
        right_root = mapping[suite]
        right = _dir(suite, scenario, right_root) if suite == "tier2" else (right_root / scenario)
        if suite == "tier2":
            # scratch_phase14_tier2 uses tier2/<scen>/btrace
            right = right_root / scenario / "btrace"
            if not right.is_dir():
                right = right_root / scenario
        checks = {
            "hypotheses": (_fp_hyp(left / "step11_semantic_hypotheses.json"), _fp_hyp(right / "step11_semantic_hypotheses.json")),
            "counterfactuals": (_fp_cf(left / "step12_semantic_counterfactuals.json"), _fp_cf(right / "step12_semantic_counterfactuals.json")),
            "actual_causes": (_fp_ac(left / "step13_semantic_actual_causes.json"), _fp_ac(right / "step13_semantic_actual_causes.json")),
            "ledger": (_fp_ledger(left / "step14_causal_evidence_ledger.json"), _fp_ledger(right / "step14_causal_evidence_ledger.json")),
            "replay": (_fp_replay(left / "step15_executable_replay.json"), _fp_replay(right / "step15_executable_replay.json")),
            "diagnosis": (
                _fp_diagnosis(left / "step16_final_causal_diagnosis.json"),
                _fp_diagnosis(right / "step16_final_causal_diagnosis.json"),
            ),
        }
        changed = [name for name, (a, b) in checks.items() if a != b]
        ok = not changed
        identical = identical and ok
        comparisons.append({"suite": suite, "scenario": scenario, "identical": ok, "changed": changed})
        if not ok:
            mismatches.append({"suite": suite, "scenario": scenario, "changed_fields": changed})
    return {
        "identical": identical,
        "mismatches": mismatches,
        "comparisons": comparisons,
        "note": (
            "Phase 15 is evaluation-only. Fingerprints compare frozen same-benchmark "
            "artifacts to Phase-14 scratch reruns. Differences may reflect non-determinism "
            "across captures; production code must not be changed by Phase 15."
        ),
    }


def write_phase15_artifacts(payload: Mapping[str, Any], out_dir: Path = PHASE15_OUT) -> Dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: Dict[str, Path] = {}

    def dump(name: str, obj: Any) -> Path:
        path = out_dir / name
        path.write_text(json.dumps(obj, indent=2, default=str) + "\n", encoding="utf-8")
        paths[name] = path
        return path

    dump("causal_coverage.json", payload)
    dump("first_loss_matrix.json", {"rows": payload.get("first_loss_matrix")})
    dump("funnel_metrics.json", payload.get("funnel"))
    dump("replay_gating.json", payload.get("replay_gating"))
    unknown = {
        t.get("scenario"): (t.get("semantic_counterfactuals") or {}).get("unknown_frontier")
        for t in payload.get("traces") or []
    }
    dump("unknown_frontiers.json", unknown)
    dump("oracle_analysis.json", payload.get("oracle_analysis"))

    # Markdown summaries
    paths["causal_coverage.md"] = out_dir / "causal_coverage.md"
    paths["causal_coverage.md"].write_text(_coverage_md(payload), encoding="utf-8")
    paths["first_loss_matrix.md"] = out_dir / "first_loss_matrix.md"
    paths["first_loss_matrix.md"].write_text(_matrix_md(payload), encoding="utf-8")
    paths["paired_controls.md"] = out_dir / "paired_controls.md"
    paths["paired_controls.md"].write_text(_paired_md(payload), encoding="utf-8")
    paths["recommendations.md"] = out_dir / "recommendations.md"
    paths["recommendations.md"].write_text(_recommendations_md(payload), encoding="utf-8")
    return paths


def _coverage_md(payload: Mapping[str, Any]) -> str:
    funnel = payload.get("funnel") or {}
    lines = [
        "# Phase 15 — Causal coverage",
        "",
        f"generated_at_utc: {payload.get('generated_at_utc')}",
        "",
        "## Frozen performance (unchanged)",
        "",
        str(payload.get("frozen_performance_unchanged")),
        "",
        "## Funnel",
        "",
    ]
    for key, val in funnel.items():
        if key in {"drops", "largest_drop"}:
            continue
        if isinstance(val, dict) and "count" in val:
            lines.append(f"- {key}: {val['count']}/{val['of']}")
    lines.extend(["", f"Largest drop: {funnel.get('largest_drop')}", ""])
    lines.extend(["## Taxonomy", "", str(payload.get("taxonomy_counts")), ""])
    lines.extend(["## Verdict support", "", str(payload.get("verdict_counts")), ""])
    return "\n".join(lines) + "\n"


def _matrix_md(payload: Mapping[str, Any]) -> str:
    lines = [
        "# First-loss matrix",
        "",
        "| scenario | family | hyp | P10 | AC1 | AC2 | AC3 | replay | final | first_loss | class |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in payload.get("first_loss_matrix") or []:
        lines.append(
            "| {scenario} | {expected_family} | {hypothesis_present} | {phase10_outcome} | {ac1} | {ac2} | {ac3} | "
            "{replay_result} | {final_result} | {first_loss_stage} | {failure_class} |".format(**r)
        )
    lines.append("")
    return "\n".join(lines) + "\n"


def _paired_md(payload: Mapping[str, Any]) -> str:
    by = {t.get("scenario"): t for t in payload.get("traces") or []}
    lines = ["# Paired control comparisons", ""]

    def block(a: str, b: str, title: str) -> None:
        lines.append(f"## {title}")
        lines.append("")
        for name in (a, b):
            t = by.get(name) or {}
            lines.append(
                f"- **{name}**: hyp={(t.get('semantic_hypotheses') or {}).get('present')} "
                f"ac2={(t.get('semantic_actual_causes') or {}).get('ac2')} "
                f"actual={(t.get('semantic_actual_causes') or {}).get('is_actual_cause')} "
                f"replay={(t.get('executable_replay') or {}).get('result')} "
                f"final={(t.get('final_diagnosis') or {}).get('primary_root_cause_v2')} "
                f"first_loss={t.get('first_loss_stage')} class={t.get('failure_class')}"
            )
        lines.append("")

    block("block_change_tool", "block_pick_up", "block_change_tool vs block_pick_up")
    block("wrong_initial_hold", "remove_hold_default_t0", "wrong_initial_hold vs remove_hold_default_t0")
    block("wrong_initial_hold", "persistent_remove_clamp_hold", "wrong_initial_hold vs persistent_remove_clamp_hold")
    block("delete_change_tool_branch", "wrong_action_place_for_screw", "delete vs wrong_action_place")
    return "\n".join(lines) + "\n"


def _recommendations_md(payload: Mapping[str, Any]) -> str:
    oracle = payload.get("oracle_analysis") or {}
    verdict = payload.get("verdict_counts") or {}
    lines = [
        "# Phase 15 recommendations (do not implement)",
        "",
        f"Primary limitation (counts): {verdict.get('primary_limitation')}",
        "",
        "## Oracle potential recoverability",
        "",
        json.dumps(oracle, indent=2),
        "",
        "## Prioritized next implementation phase (recommendation only)",
        "",
        "See final report: Phase 16 candidate = counterfactual continuation / "
        "executable-first validation for UNKNOWN frontiers, preserving abstention "
        "on replay contradiction.",
        "",
    ]
    return "\n".join(lines) + "\n"


def write_phase15_vs_phase14(identity: Mapping[str, Any], out_dir: Path = PHASE15_OUT) -> Dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "baseline_id": "phase15-vs-phase14",
        "policy": "evaluation_only_causal_identity_expected",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "causal_identical": identity.get("identical"),
        **identity,
    }
    PHASE15_VS_PHASE14_JSON.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    PHASE15_VS_PHASE14_MD.write_text(
        "# Phase 15 vs Phase 14\n\n"
        f"causal_identical: {payload.get('causal_identical')}\n\n"
        f"mismatches: {len(payload.get('mismatches') or [])}\n\n"
        f"{payload.get('note')}\n",
        encoding="utf-8",
    )
    return payload
