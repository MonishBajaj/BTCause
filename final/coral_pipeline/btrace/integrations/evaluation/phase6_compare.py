"""Phase-6 vs Phase-5 causal identity.

Catalogue and commit metadata may change. HP fields must match Phase 5.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping

from btrace.integrations.evaluation.phase4_compare import causal_identity
from btrace.integrations.evaluation.phase5_compare import (
    PHASE5_VS_PHASE4_JSON,
    diagnostic_table,
    harvest_phase5,
)
from btrace.integrations.evaluation.v1_baseline import _load_json

PHASE6_VS_PHASE5_JSON = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase6_vs_phase5.json"
)
PHASE6_VS_PHASE5_MD = (
    Path(__file__).resolve().parents[3] / "btrace_outputs" / "baselines" / "phase6_vs_phase5.md"
)


def write_phase6_vs_phase5(
    phase6_harvest: Mapping[str, Any],
    *,
    phase5_path: Path = PHASE5_VS_PHASE4_JSON,
    json_path: Path = PHASE6_VS_PHASE5_JSON,
    md_path: Path = PHASE6_VS_PHASE5_MD,
) -> Dict[str, Any]:
    phase5 = _load_json(phase5_path)
    left = {"suites": phase5.get("phase5_harvest_suites") or phase5.get("suites") or {}}
    identity = causal_identity(left, phase6_harvest)
    table = diagnostic_table(phase6_harvest)
    payload = {
        "baseline_id": "phase6-vs-phase5",
        "policy": "causal_identity_expected",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "phase5_baseline": str(phase5_path),
        "do_not_overwrite_phase5": True,
        "identical": identity["identical"],
        "mismatches": identity["mismatches"],
        "suites": identity["suites"],
        "diagnostic_table": table,
        "phase6_harvest_suites": phase6_harvest.get("suites"),
        "note": (
            "Phase 6 adds a domain catalogue and effect-commit semantics. "
            "HP AC1/AC2/responsibility/root cause must match Phase 5. "
            "Gap metadata may improve. Gaps are not actual causes."
        ),
    }
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    md_path.write_text(_format_md(payload), encoding="utf-8")
    return payload


def _format_md(payload: Mapping[str, Any]) -> str:
    lines = [
        "# Phase 6 vs Phase 5",
        "",
        "Causal identity check. Catalogue and commit metadata are observational.",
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
                "| scenario | phase5 RC | phase6 RC | p5 AC1 | p6 AC1 | p5 AC2 | p6 AC2 | identical |",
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
            "## Diagnostic evaluation (not root-cause match)",
            "",
            "| suite | scenario | planted fault | detected gap types | hypothesized signal | signal detected? | gaps |",
            "|---|---|---|---|---|---|---|",
        ]
    )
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
        lines.append("None. AC1 / AC2 / selected root cause / responsibility match Phase 5.")
    else:
        for row in mismatches:
            lines.append(f"- {row.get('suite')} / {row.get('scenario')}: {row.get('changed_fields')}")
    lines.append("")
    return "\n".join(lines) + "\n"
