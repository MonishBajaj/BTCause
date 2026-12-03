"""Harvest scenario causal fingerprints for OFF vs PASSIVE identity (R0)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple


def _load(path: Path) -> Any:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _hyp_families(step11: Any) -> List[str]:
    if not isinstance(step11, Mapping):
        return []
    fams = []
    for h in step11.get("hypotheses") or []:
        if not isinstance(h, Mapping):
            continue
        t = h.get("hypothesis_type") or h.get("hypothesis_id")
        if t:
            fams.append(str(t))
    return sorted(set(fams))


def _intervention_kinds(step12: Any, step15b: Any) -> List[str]:
    kinds: List[str] = []
    for payload in (step12, step15b):
        if not isinstance(payload, Mapping):
            continue
        for row in payload.get("results") or []:
            if not isinstance(row, Mapping):
                continue
            if row.get("intervention_kind"):
                kinds.append(str(row["intervention_kind"]))
            if row.get("intervention_type"):
                kinds.append(str(row["intervention_type"]))
            plan = row.get("intervention") or row.get("planned_intervention") or {}
            if isinstance(plan, Mapping) and plan.get("kind"):
                kinds.append(str(plan["kind"]))
            elig = row.get("eligibility") or {}
            for gate in elig.get("gates") or []:
                if not isinstance(gate, Mapping):
                    continue
                detail = str(gate.get("detail") or "")
                if detail.startswith("kind="):
                    kinds.append(detail.split("=", 1)[1].split()[0])
    return sorted(set(kinds))


def _replay_decision(step15: Any, step15b: Any, step16: Any) -> Dict[str, Any]:
    replay_status = None
    if isinstance(step16, Mapping):
        primary = step16.get("primary_root_cause") or {}
        if isinstance(primary, Mapping):
            replay_status = primary.get("replay_status")
    attempted = None
    if isinstance(step15, Mapping):
        attempted = step15.get("analysis_available")
        if replay_status is None:
            replay_status = step15.get("overall_status") or step15.get("status")
    escalation_count = 0
    if isinstance(step15b, Mapping):
        escalation_count = len(step15b.get("results") or [])
    return {
        "replay_status": replay_status,
        "step15_available": attempted,
        "escalation_result_count": escalation_count,
    }


def _ac_status(step13: Any, step16: Any) -> Dict[str, Any]:
    ac_rows = []
    if isinstance(step13, Mapping):
        for row in step13.get("actual_causes") or step13.get("results") or []:
            if not isinstance(row, Mapping):
                continue
            ac_rows.append(
                {
                    "hypothesis_id": row.get("hypothesis_id") or row.get("cause_id"),
                    "is_actual_cause": row.get("is_actual_cause"),
                    "ac1": row.get("ac1"),
                    "ac2": row.get("ac2"),
                    "ac3": row.get("ac3"),
                    "validation": row.get("validation") or row.get("symbolic_validation"),
                }
            )
    validation_class = None
    if isinstance(step16, Mapping):
        primary = step16.get("primary_root_cause") or {}
        if isinstance(primary, Mapping):
            validation_class = primary.get("validation_class")
    return {
        "validation_class": validation_class,
        "actual_cause_count": len(ac_rows),
        "actual_cause_ids": sorted(
            str(r["hypothesis_id"]) for r in ac_rows if r.get("hypothesis_id")
        ),
    }


def harvest_scenario_fingerprint(scenario_dir: Path) -> Dict[str, Any]:
    step11 = _load(scenario_dir / "step11_semantic_hypotheses.json")
    step12 = _load(scenario_dir / "step12_semantic_counterfactuals.json")
    step13 = _load(scenario_dir / "step13_semantic_actual_causes.json")
    step15 = _load(scenario_dir / "step15_executable_replay.json")
    step15b = _load(scenario_dir / "step15b_counterfactual_escalation.json")
    step16 = _load(scenario_dir / "step16_final_causal_diagnosis.json")

    primary = None
    primary_display = None
    cause_type = None
    if isinstance(step16, Mapping):
        primary = step16.get("primary_root_cause_v2")
        primary_display = step16.get("primary_root_cause_v2_display")
        pr = step16.get("primary_root_cause") or {}
        if isinstance(pr, Mapping):
            cause_type = pr.get("cause_type")
            if primary is None:
                primary = pr.get("cause_id")

    return {
        "scenario": scenario_dir.name,
        "hypothesis_families": _hyp_families(step11),
        "intervention_kinds": _intervention_kinds(step12, step15b),
        "replay": _replay_decision(step15, step15b, step16),
        "ac": _ac_status(step13, step16),
        "final_primary": primary,
        "final_primary_display": primary_display,
        "final_cause_type": cause_type,
    }


def iter_scenario_dirs(benchmark_root: Path) -> List[Path]:
    """Yield scenario artifact directories for tier2 + phase6.

    Layouts:
      phase6/<scenario>/step16_*.json
      tier2/<scenario>/btrace/step16_*.json
    """
    dirs: List[Path] = []
    seen: set[str] = set()

    def _add(scenario_dir: Path, scenario_name: str) -> None:
        key = scenario_name
        if key in seen:
            return
        if (scenario_dir / "step16_final_causal_diagnosis.json").is_file():
            dirs.append(scenario_dir)
            seen.add(key)

    for suite in ("tier2", "phase6"):
        suite_dir = benchmark_root / suite
        if not suite_dir.is_dir():
            continue
        for child in sorted(suite_dir.iterdir()):
            if not child.is_dir():
                continue
            # Direct layout (phase6)
            _add(child, child.name)
            # Nested btrace/ layout (tier2)
            nested = child / "btrace"
            if nested.is_dir():
                _add(nested, child.name)
                # Re-key fingerprint scenario name to parent scenario id
    return dirs


def harvest_benchmark_fingerprints(benchmark_root: Path) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for d in iter_scenario_dirs(benchmark_root):
        fp = harvest_scenario_fingerprint(d)
        # Prefer parent scenario name when artifacts live under .../<scenario>/btrace/
        name = fp["scenario"]
        if d.name == "btrace" and d.parent.name:
            name = d.parent.name
            fp = dict(fp)
            fp["scenario"] = name
        out[name] = fp
    return out


def compare_fingerprints(
    left: Mapping[str, Mapping[str, Any]],
    right: Mapping[str, Mapping[str, Any]],
) -> Dict[str, Any]:
    scenarios = sorted(set(left) | set(right))
    mismatches: List[Dict[str, Any]] = []
    comparisons: List[Dict[str, Any]] = []
    fields = (
        "hypothesis_families",
        "intervention_kinds",
        "replay",
        "ac",
        "final_primary",
    )
    for name in scenarios:
        l = left.get(name)
        r = right.get(name)
        if l is None or r is None:
            row = {
                "scenario": name,
                "identical": False,
                "changed_fields": ["missing_scenario"],
                "left_present": l is not None,
                "right_present": r is not None,
            }
            comparisons.append(row)
            mismatches.append(row)
            continue
        changed = [f for f in fields if l.get(f) != r.get(f)]
        row = {
            "scenario": name,
            "identical": not changed,
            "changed_fields": changed,
            "left_final_primary": l.get("final_primary"),
            "right_final_primary": r.get("final_primary"),
        }
        comparisons.append(row)
        if changed:
            mismatches.append(row)
    return {
        "identical": not mismatches,
        "n_scenarios": len(comparisons),
        "n_identical": sum(1 for c in comparisons if c["identical"]),
        "mismatches": mismatches,
        "comparisons": comparisons,
    }


def overall_headline_metrics(overall_json: Path) -> Dict[str, Any]:
    payload = _load(overall_json) or {}
    combined = payload.get("combined") or {}
    # Prefer metrics from suite rows when present
    v2 = combined.get("v2")
    return {
        "combined_v2": v2,
        "predicate_removal_fidelity": payload.get("predicate_removal_fidelity"),
        "eval_track": payload.get("eval_track"),
        "raw_combined": combined,
    }
