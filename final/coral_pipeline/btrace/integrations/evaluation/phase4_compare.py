"""Phase-4 vs Phase-3 causal identity check.

Contracts are representation only. Root cause / AC1 / AC2 / responsibility
must not change intentionally.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from btrace.integrations.evaluation.phase3_compare import (
    PHASE3_VS_V1_JSON,
)
from btrace.integrations.evaluation.v1_baseline import _load_json

PHASE4_VS_PHASE3_JSON = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase4_vs_phase3.json"
)
PHASE4_VS_PHASE3_MD = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase4_vs_phase3.md"
)

_CAUSAL_FIELDS = (
    "btrace_root_cause",
    "hp_ac1",
    "hp_ac2",
    "responsibility",
)


def _rows_by_scenario(suite: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for row in suite.get("rows") or []:
        name = row.get("scenario")
        if name is None:
            continue
        out[str(name)] = dict(row)
    return out


def causal_identity(
    left_payload: Mapping[str, Any],
    right_payload: Mapping[str, Any],
) -> Dict[str, Any]:
    suites: Dict[str, Any] = {}
    mismatches: List[Dict[str, Any]] = []
    for suite_name in ("tier2", "kios_fault_suite", "phase6"):
        left_rows = _rows_by_scenario((left_payload.get("suites") or {}).get(suite_name) or {})
        right_rows = _rows_by_scenario((right_payload.get("suites") or {}).get(suite_name) or {})
        comparisons = []
        for scenario, left in left_rows.items():
            right = right_rows.get(scenario) or {}
            changed = [field for field in _CAUSAL_FIELDS if left.get(field) != right.get(field)]
            row = {
                "scenario": scenario,
                "phase3_root_cause": left.get("btrace_root_cause"),
                "phase4_root_cause": right.get("btrace_root_cause"),
                "phase3_hp_ac1": left.get("hp_ac1"),
                "phase4_hp_ac1": right.get("hp_ac1"),
                "phase3_hp_ac2": left.get("hp_ac2"),
                "phase4_hp_ac2": right.get("hp_ac2"),
                "phase3_responsibility": left.get("responsibility"),
                "phase4_responsibility": right.get("responsibility"),
                "identical": not changed,
                "changed_fields": changed,
            }
            comparisons.append(row)
            if changed:
                mismatches.append({"suite": suite_name, **row})
        suites[suite_name] = {
            "comparisons": comparisons,
            "n_identical": sum(1 for c in comparisons if c["identical"]),
            "n_scenarios": len(comparisons),
        }
    return {
        "identical": not mismatches,
        "mismatches": mismatches,
        "suites": suites,
    }


def write_phase4_vs_phase3(
    phase4_harvest: Mapping[str, Any],
    *,
    phase3_path: Path = PHASE3_VS_V1_JSON,
    json_path: Path = PHASE4_VS_PHASE3_JSON,
    md_path: Path = PHASE4_VS_PHASE3_MD,
) -> Dict[str, Any]:
    phase3 = _load_json(phase3_path)
    identity = causal_identity(phase3, phase4_harvest)
    payload = {
        "baseline_id": "phase4-vs-phase3",
        "policy": "causal_identity_expected",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "phase3_baseline": str(phase3_path),
        "do_not_overwrite_phase3": True,
        "causal_fields": list(_CAUSAL_FIELDS),
        "identical": identity["identical"],
        "mismatches": identity["mismatches"],
        "suites": identity["suites"],
        "phase4_harvest_suites": phase4_harvest.get("suites"),
        "note": (
            "Phase 4 added BehaviorContract / state snapshots only. "
            "HP must not consume contracts. Causal identity with Phase 3 is required."
        ),
    }
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    md_path.write_text(_format_md(payload), encoding="utf-8")
    return payload


def _format_md(payload: Mapping[str, Any]) -> str:
    lines = [
        "# Phase 4 vs Phase 3",
        "",
        "Causal identity check. Contracts are representation only.",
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
                "| scenario | phase3 RC | phase4 RC | p3 AC1 | p4 AC1 | p3 AC2 | p4 AC2 | p3 resp | p4 resp | identical |",
                "|---|---|---|---|---|---|---|---|---|---|",
            ]
        )
        for row in suite.get("comparisons") or []:
            lines.append(
                "| {scenario} | {phase3_root_cause} | {phase4_root_cause} | "
                "{phase3_hp_ac1} | {phase4_hp_ac1} | {phase3_hp_ac2} | {phase4_hp_ac2} | "
                "{phase3_responsibility} | {phase4_responsibility} | {identical} |".format(**row)
            )
        lines.append("")
    mismatches = payload.get("mismatches") or []
    lines.extend(["## Mismatches", ""])
    if not mismatches:
        lines.append("None. AC1 / AC2 / selected root cause / responsibility match Phase 3.")
    else:
        for row in mismatches:
            lines.append(
                f"- {row.get('suite')} / {row.get('scenario')}: {row.get('changed_fields')}"
            )
    lines.append("")
    return "\n".join(lines) + "\n"
