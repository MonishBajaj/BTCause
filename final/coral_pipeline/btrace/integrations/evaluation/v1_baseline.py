"""
BTRACE-v1 regression baseline — harvest and serialize current behavior.

Read-only on historical BTRACE outputs. Does not invoke the causal engine.
Incorrect, empty, and target-blame root causes are frozen observations,
not assertions of scientific correctness.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

BASELINE_ID = "btrace-v1"
BASELINE_POLICY = "freeze_current_behavior_including_failures"
DO_NOT_OVERWRITE = [
    "kios/tier2",
    "kios/fault_suite",
    "kios/repair_stress",
]

ROW_FIELDS: Tuple[str, ...] = (
    "scenario",
    "fault_type",
    "expected_root_cause",
    "btrace_root_cause",
    "btrace_available",
    "btrace_match",
    "tip_root_cause",
    "tip_match",
    "mission_outcome",
    "hp_ac1",
    "hp_ac2",
    "responsibility",
    "causal_candidates",
    "tick_count",
    "failure_node_count",
    "causal_edge_count",
)

# Extra fields kept for HP provenance; not required for freeze identity.
_HP_META_FIELDS = ("hp_source", "causal_candidate_details")

_CORAL = Path(__file__).resolve().parents[3]
_HISTORICAL = _CORAL / "btrace_outputs" / "kios"
TIER2_DIR = _HISTORICAL / "tier2"
FAULT_SUITE_DIR = _HISTORICAL / "fault_suite"
REPAIR_STRESS_DIR = _HISTORICAL / "repair_stress"
PHASE6_REPORT = REPAIR_STRESS_DIR / "phase6_report.json"
PHASE5_BTRACE = REPAIR_STRESS_DIR / "phase5_btrace"
CATALOGUE_PHASE1 = _CORAL / "experiments" / "kios_repair" / "catalogue" / "lamp_phase1.json"
BASELINES_DIR = _CORAL / "btrace_outputs" / "baselines"
BASELINE_JSON = BASELINES_DIR / "btrace_v1_baseline.json"
BASELINE_MD = BASELINES_DIR / "btrace_v1_baseline.md"


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _node_name(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, dict):
        name = value.get("node_name") or value.get("name")
        return str(name) if name else None
    text = str(value).strip()
    return text or None


def _hp_from_step4(
    step4: Optional[Mapping[str, Any]],
    selected_root: Optional[str],
) -> Dict[str, Any]:
    """
    HP rule:
      - selected BTRACE root cause → that candidate's AC1/AC2/responsibility
      - null root cause and exactly one candidate → that candidate
      - otherwise do not invent a single HP triple
    """
    results = list((step4 or {}).get("causality_results") or [])
    details: List[Dict[str, Any]] = []
    for item in results:
        details.append(
            {
                "node_name": item.get("node_name"),
                "tick": item.get("tick"),
                "is_actual_cause": item.get("is_actual_cause"),
                "ac1_passed": item.get("ac1_passed"),
                "ac2_passed": item.get("ac2_passed"),
                "responsibility": item.get("responsibility"),
                "counterfactual_method": item.get("counterfactual_method"),
                "counterfactual_root_status": item.get("counterfactual_root_status"),
                "counterfactual_outcome": item.get("counterfactual_outcome"),
                "intervention_taxonomy": item.get("intervention_taxonomy"),
                "observed_status": item.get("observed_status"),
                "intervened_status": item.get("intervened_status"),
                "unknown_node_count": item.get("unknown_node_count"),
                "newly_reachable_count": item.get("newly_reachable_count"),
            }
        )
    names = [d["node_name"] for d in details]

    hp_ac1: Optional[bool] = None
    hp_ac2: Optional[bool] = None
    responsibility: Optional[float] = None
    hp_source: Optional[str] = None

    if selected_root:
        matched = [d for d in details if d.get("node_name") == selected_root]
        if matched:
            chosen = matched[0]
            hp_ac1 = chosen.get("ac1_passed")
            hp_ac2 = chosen.get("ac2_passed")
            responsibility = chosen.get("responsibility")
            hp_source = "selected_root_cause"
    elif len(details) == 1:
        chosen = details[0]
        hp_ac1 = chosen.get("ac1_passed")
        hp_ac2 = chosen.get("ac2_passed")
        responsibility = chosen.get("responsibility")
        hp_source = "sole_candidate"

    return {
        "hp_ac1": hp_ac1,
        "hp_ac2": hp_ac2,
        "responsibility": responsibility,
        "causal_candidates": names,
        "hp_source": hp_source,
        "causal_candidate_details": details,
    }


def _step_paths(scenario_dir: Path) -> Tuple[Optional[Path], Optional[Path]]:
    step3 = scenario_dir / "step3_causal_graph.json"
    step4 = scenario_dir / "step4_causality_testing.json"
    return (
        step3 if step3.is_file() else None,
        step4 if step4.is_file() else None,
    )


def _graph_counts(step3_path: Optional[Path]) -> Tuple[Optional[int], Optional[int]]:
    if step3_path is None:
        return None, None
    payload = _load_json(step3_path)
    failures = payload.get("failure_nodes") or []
    edges = payload.get("graph_edges") or []
    return len(failures), len(edges)


def empty_row(scenario: str, **overrides: Any) -> Dict[str, Any]:
    row: Dict[str, Any] = {
        "scenario": scenario,
        "fault_type": None,
        "expected_root_cause": None,
        "btrace_root_cause": None,
        "btrace_available": False,
        "btrace_match": None,
        "tip_root_cause": None,
        "tip_match": None,
        "mission_outcome": None,
        "hp_ac1": None,
        "hp_ac2": None,
        "responsibility": None,
        "causal_candidates": [],
        "tick_count": None,
        "failure_node_count": None,
        "causal_edge_count": None,
        "hp_source": None,
        "causal_candidate_details": [],
    }
    row.update(overrides)
    return row


def harvest_tier2(tier2_dir: Path = TIER2_DIR) -> Dict[str, Any]:
    matrix = _load_json(tier2_dir / "tier2_matrix.json")
    rows: List[Dict[str, Any]] = []
    for raw in matrix.get("rows") or []:
        scenario = raw.get("scenario_id") or raw.get("scenario")
        btrace_root = _node_name(raw.get("btrace_root_cause"))
        artifacts_dir = raw.get("artifacts_dir")
        step3_path = step4_path = None
        if artifacts_dir:
            step3_path, step4_path = _step_paths(Path(artifacts_dir))
        step4 = _load_json(step4_path) if step4_path else None
        fail_n, edge_n = _graph_counts(step3_path)
        hp = _hp_from_step4(step4, btrace_root)
        kios_result = raw.get("kios_result")
        mission = raw.get("btrace_mission_outcome")
        if mission is None and kios_result == "success":
            mission = "SUCCESS"
        elif mission is None and kios_result:
            mission = "FAILURE"
        rows.append(
            empty_row(
                scenario,
                fault_type=raw.get("fault_kind"),
                expected_root_cause=raw.get("expected_root_cause"),
                btrace_root_cause=btrace_root,
                btrace_available=bool(raw.get("btrace_available")),
                btrace_match=raw.get("btrace_matches_expected"),
                tip_root_cause=_node_name(raw.get("tip_name")),
                tip_match=raw.get("tip_matches_expected"),
                mission_outcome=mission,
                tick_count=raw.get("tick_count"),
                failure_node_count=fail_n if fail_n is not None else 0,
                causal_edge_count=edge_n if edge_n is not None else 0,
                judgment=raw.get("judgment"),
                source_artifacts=artifacts_dir,
                **hp,
            )
        )
    summary = matrix.get("summary") or _tier2_summary(rows)
    return {
        "targets_excluded": True,
        "source": str((tier2_dir / "tier2_matrix.json").resolve()),
        "generated_at_utc": matrix.get("generated_at_utc"),
        "harvested": True,
        "rows": rows,
        "summary": summary,
        "note": (
            "Targets excluded. Empty root causes (block_change_tool, "
            "block_pick_up) and incorrect hold attribution are frozen."
        ),
    }


def _tier2_summary(rows: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    faults = [r for r in rows if r.get("scenario") != "baseline"]
    return {
        "n_scenarios": len(rows),
        "n_fault_scenarios": len(faults),
        "btrace_available": sum(1 for r in faults if r.get("btrace_available")),
        "btrace_matches_expected": sum(1 for r in faults if r.get("btrace_match")),
        "tip_matches_expected": sum(1 for r in faults if r.get("tip_match")),
        "btrace_beats_tip": sum(
            1 for r in faults if r.get("btrace_match") and not r.get("tip_match")
        ),
    }


def harvest_kios_fault_suite(suite_dir: Path = FAULT_SUITE_DIR) -> Dict[str, Any]:
    matrix = _load_json(suite_dir / "fault_suite_matrix.json")
    summary_file = suite_dir / "fault_suite_summary.json"
    disk_summary = _load_json(summary_file) if summary_file.is_file() else {}
    rows: List[Dict[str, Any]] = []
    for raw in matrix.get("rows") or []:
        scenario = raw.get("scenario_name") or raw.get("scenario")
        btrace_root = _node_name(raw.get("root_cause"))
        artifacts_dir = raw.get("artifacts_dir")
        step3_path = step4_path = None
        if artifacts_dir:
            step3_path, step4_path = _step_paths(Path(artifacts_dir))
        step4 = _load_json(step4_path) if step4_path else None
        fail_n, edge_n = _graph_counts(step3_path)
        hp = _hp_from_step4(step4, btrace_root)
        expected = raw.get("expected_root_cause")
        tip = _node_name(raw.get("kios_final_node"))
        rows.append(
            empty_row(
                scenario,
                fault_type=raw.get("fault_type"),
                expected_root_cause=expected,
                btrace_root_cause=btrace_root,
                btrace_available=btrace_root is not None,
                btrace_match=raw.get("root_cause_match"),
                tip_root_cause=tip,
                tip_match=_name_match(tip, expected) if expected else None,
                mission_outcome=raw.get("mission_outcome"),
                tick_count=raw.get("tick_count"),
                failure_node_count=fail_n,
                causal_edge_count=raw.get("causal_edge_count", edge_n),
                source_artifacts=artifacts_dir,
                **hp,
            )
        )
    scored = [r for r in rows if r.get("expected_root_cause")]
    matches = sum(1 for r in scored if r.get("btrace_match") is True)
    target_blame = [
        r["scenario"]
        for r in rows
        if isinstance(r.get("btrace_root_cause"), str)
        and r["btrace_root_cause"].startswith("target:")
    ]
    return {
        "targets_excluded": False,
        "source": str((suite_dir / "fault_suite_matrix.json").resolve()),
        "harvested": True,
        "root_cause_matches": disk_summary.get("root_cause_matches", f"{matches}/{len(scored)}"),
        "rows": rows,
        "summary": {
            "n_scenarios": len(rows),
            "root_cause_matches": f"{matches}/{len(scored)}",
            "target_blame_scenarios": target_blame,
        },
        "note": (
            "Targets included (KIOS default). BTRACE selects "
            "target: is_screwed_to(...) on fault runs — frozen, not a fix target."
        ),
    }


def _name_match(actual: Optional[str], expected: Optional[str]) -> Optional[bool]:
    if not expected:
        return None
    if not actual:
        return False
    return actual == expected or expected in actual or actual in expected


def harvest_phase6(
    phase6_path: Path = PHASE6_REPORT,
    phase5_btrace: Path = PHASE5_BTRACE,
    catalogue_path: Path = CATALOGUE_PHASE1,
) -> Dict[str, Any]:
    report = _load_json(phase6_path)
    catalogue = {}
    if catalogue_path.is_file():
        cat = _load_json(catalogue_path)
        catalogue = {s["id"]: s for s in cat.get("scenarios") or []}

    rows: List[Dict[str, Any]] = []
    for raw in report.get("scenarios") or []:
        scenario = raw.get("scenario_id")
        cat = catalogue.get(scenario) or {}
        expected = cat.get("ground_truth_node")
        btrace_root = _node_name(raw.get("btrace_name"))
        attempt_dir = (
            phase5_btrace / scenario / "rep0" / "btrace" / "attempt_1"
        )
        step3_path, step4_path = _step_paths(attempt_dir)
        step4 = _load_json(step4_path) if step4_path else None
        fail_n, edge_n = _graph_counts(step3_path)
        hp = _hp_from_step4(step4, btrace_root)
        signal = cat.get("expected_signal")
        mission = "FAILURE" if signal in ("failure", "timeout") else signal
        tick_count = None
        if step4:
            tick_count = (step4.get("metadata") or {}).get("tick_records_count")
        elif step3_path:
            tick_count = (_load_json(step3_path).get("metadata") or {}).get(
                "tick_records_count"
            )
        rows.append(
            empty_row(
                scenario,
                fault_type=cat.get("class") or cat.get("operator"),
                expected_root_cause=expected,
                btrace_root_cause=btrace_root,
                btrace_available=bool(raw.get("btrace_available")),
                btrace_match=raw.get("btrace_matches_gt"),
                tip_root_cause=_node_name(raw.get("tip_name")),
                tip_match=raw.get("tip_matches_gt"),
                mission_outcome=mission,
                tick_count=tick_count,
                failure_node_count=fail_n,
                causal_edge_count=edge_n,
                source_artifacts=str(attempt_dir) if attempt_dir.is_dir() else None,
                **hp,
            )
        )
    scores = report.get("scores") or {}
    return {
        "backend": report.get("backend") or "oracle_blame",
        "reproducible": True,
        "source": str(phase6_path.resolve()),
        "harvested": True,
        "headline": report.get("headline"),
        "explainer_earns_place": report.get("explainer_earns_place"),
        "scores": scores,
        "rows": rows,
        "note": (
            "Oracle-blame Phase 6. Empty BTRACE blame and symptom attribution "
            "are frozen. Tip accuracy 0.4, BTRACE accuracy 0.4."
        ),
    }


def harvest_all() -> Dict[str, Any]:
    tier2 = harvest_tier2()
    fault = harvest_kios_fault_suite()
    phase6 = harvest_phase6()
    return {
        "baseline_id": BASELINE_ID,
        "policy": BASELINE_POLICY,
        "do_not_overwrite": list(DO_NOT_OVERWRITE),
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "harvest_note": (
            "Incorrect/empty/target-blame results are frozen observations. "
            "The comparator reports behavioral differences, not correctness."
        ),
        "pytest": {
            "unit": {},
            "e2e": {},
            "kios_integration": {},
        },
        "suites": {
            "tier2": tier2,
            "kios_fault_suite": fault,
            "phase6": phase6,
        },
    }


def attach_pytest(payload: Dict[str, Any], pytest_block: Mapping[str, Any]) -> Dict[str, Any]:
    out = dict(payload)
    out["pytest"] = dict(pytest_block)
    return out


def _cell(value: Any, width: int = 40) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        text = ", ".join(_cell(v, width=10**6) for v in value)
    else:
        text = str(value)
    if len(text) > width:
        return text[: width - 1] + "…"
    return text


def _md_table(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
    head = "| " + " | ".join(headers) + " |"
    sep = "|" + "|".join("---" for _ in headers) + "|"
    body = ["| " + " | ".join(_cell(c) for c in row) + " |" for row in rows]
    return "\n".join([head, sep, *body])


def render_markdown(payload: Mapping[str, Any]) -> str:
    suites = payload.get("suites") or {}
    tier2 = suites.get("tier2") or {}
    fault = suites.get("kios_fault_suite") or {}
    phase6 = suites.get("phase6") or {}
    pytest_block = payload.get("pytest") or {}
    t2_sum = tier2.get("summary") or {}
    p6_scores = phase6.get("scores") or {}

    lines: List[str] = [
        "# BTRACE-v1 regression baseline",
        "",
        f"_Generated {payload.get('generated_at_utc')}_",
        "",
        "**Policy:** freeze current behavior, including failures.",
        "",
        "Incorrect, empty, and target-blame root causes are **intentionally frozen**. "
        "They are observations of BTRACE-v1, not claims of scientific correctness. "
        "Later architectural work should be compared against these values, not silently "
        "rewritten into them.",
        "",
        "Historical directories `kios/tier2`, `kios/fault_suite`, and "
        "`kios/repair_stress` were harvested read-only and must not be overwritten.",
        "",
        "## Headline metrics",
        "",
        "### Tier-2 (targets excluded)",
        "",
        f"- BTRACE available = {t2_sum.get('btrace_available')}/"
        f"{t2_sum.get('n_fault_scenarios')}",
        f"- BTRACE match = {t2_sum.get('btrace_matches_expected')}/"
        f"{t2_sum.get('n_fault_scenarios')}",
        f"- tip match = {t2_sum.get('tip_matches_expected')}/"
        f"{t2_sum.get('n_fault_scenarios')}",
        f"- BTRACE beats tip = {t2_sum.get('btrace_beats_tip')}/"
        f"{t2_sum.get('n_fault_scenarios')}",
        "",
        "Frozen empty root causes: `block_change_tool`, `block_pick_up`.",
        "Frozen incorrect hold attribution: `remove_hold_bulb_t8`, "
        "`persistent_remove_clamp_hold`.",
        "",
        "### KIOS fault suite (targets included)",
        "",
        f"- root-cause matches vs expected = {fault.get('root_cause_matches')}",
        f"- target-blame scenarios = {', '.join((fault.get('summary') or {}).get('target_blame_scenarios') or [])}",
        "",
        "### Phase-6 (oracle_blame, reproducible)",
        "",
        f"- tip accuracy = {p6_scores.get('tip_success_rate')}",
        f"- BTRACE accuracy = {p6_scores.get('btrace_success_rate')}",
        f"- explainer earns place = {phase6.get('explainer_earns_place')}",
        "",
        "## Tier-2 table",
        "",
        tier2.get("note") or "",
        "",
        _suite_table(tier2.get("rows") or []),
        "",
        "## KIOS fault-suite table",
        "",
        fault.get("note") or "",
        "",
        _suite_table(fault.get("rows") or []),
        "",
        "## Phase-6 table",
        "",
        phase6.get("note") or "",
        "",
        _suite_table(phase6.get("rows") or []),
        "",
        "## Pytest summaries",
        "",
        _pytest_section(pytest_block),
        "",
    ]
    return "\n".join(lines).rstrip() + "\n"


def _suite_table(rows: Sequence[Mapping[str, Any]]) -> str:
    headers = [
        "scenario",
        "fault_type",
        "expected_root_cause",
        "btrace_root_cause",
        "btrace_available",
        "btrace_match",
        "tip_root_cause",
        "tip_match",
        "mission_outcome",
        "HP AC1",
        "HP AC2",
        "responsibility",
        "tick_count",
        "failure-node count",
        "causal-edge count",
    ]
    table_rows = []
    for r in rows:
        table_rows.append(
            [
                r.get("scenario"),
                r.get("fault_type"),
                r.get("expected_root_cause"),
                r.get("btrace_root_cause"),
                r.get("btrace_available"),
                r.get("btrace_match"),
                r.get("tip_root_cause"),
                r.get("tip_match"),
                r.get("mission_outcome"),
                r.get("hp_ac1"),
                r.get("hp_ac2"),
                r.get("responsibility"),
                r.get("tick_count"),
                r.get("failure_node_count"),
                r.get("causal_edge_count"),
            ]
        )
    return _md_table(headers, table_rows) if table_rows else "_no rows_"


def _pytest_section(pytest_block: Mapping[str, Any]) -> str:
    if not pytest_block:
        return "_pytest not captured yet_"
    parts = []
    for name in ("unit", "e2e", "kios_integration"):
        block = pytest_block.get(name) or {}
        parts.append(
            f"- **{name}**: passed={block.get('passed')} "
            f"failed={block.get('failed')} skipped={block.get('skipped')} "
            f"errors={block.get('errors')}"
        )
    return "\n".join(parts)


def write_baseline_artifacts(
    payload: Mapping[str, Any],
    *,
    json_path: Path = BASELINE_JSON,
    md_path: Path = BASELINE_MD,
) -> None:
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(
        json.dumps(payload, indent=2, default=str) + "\n",
        encoding="utf-8",
    )
    md_path.write_text(render_markdown(payload), encoding="utf-8")
