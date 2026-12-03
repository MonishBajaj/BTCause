"""
Compare a BTRACE result payload against the frozen v1 baseline.

This is behavioral comparison, not a correctness oracle.

Modes
-----
strict-freeze
    Phase 0 reproduction check. Any field change on a frozen scenario is a
    mismatch. Missing scenarios fail. Newly added scenarios are warnings.

compare
    Later-phase diff. Missing scenarios still fail. Field changes are reported
    as differences (including improvements such as null → a named action).
    Differences are not automatically labelled regressions.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Sequence

from btrace.integrations.evaluation.v1_baseline import ROW_FIELDS

MODE_STRICT_FREEZE = "strict-freeze"
MODE_COMPARE = "compare"
VALID_MODES = (MODE_STRICT_FREEZE, MODE_COMPARE)

SUITE_KEYS = ("tier2", "kios_fault_suite", "phase6")


def _rows_by_scenario(suite: Mapping[str, Any]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for row in suite.get("rows") or []:
        name = row.get("scenario")
        if name is None:
            continue
        out[str(name)] = dict(row)
    return out


def _eq(left: Any, right: Any) -> bool:
    if left is None and right is None:
        return True
    if isinstance(left, list) and isinstance(right, list):
        return list(left) == list(right)
    try:
        return left == right
    except Exception:
        return False


def compare_baselines(
    baseline: Mapping[str, Any],
    current: Mapping[str, Any],
    *,
    mode: str = MODE_COMPARE,
    fields: Sequence[str] = ROW_FIELDS,
) -> Dict[str, Any]:
    if mode not in VALID_MODES:
        raise ValueError(f"mode must be one of {VALID_MODES}, got {mode!r}")

    missing: List[Dict[str, str]] = []
    added: List[Dict[str, str]] = []
    changed: List[Dict[str, Any]] = []
    warnings: List[str] = []
    failures: List[str] = []

    base_suites = baseline.get("suites") or {}
    cur_suites = current.get("suites") or {}

    for suite_name in SUITE_KEYS:
        base_suite = base_suites.get(suite_name) or {}
        cur_suite = cur_suites.get(suite_name) or {}
        base_rows = _rows_by_scenario(base_suite)
        cur_rows = _rows_by_scenario(cur_suite)

        for scenario in base_rows:
            if scenario not in cur_rows:
                missing.append({"suite": suite_name, "scenario": scenario})
                failures.append(
                    f"missing scenario {suite_name}/{scenario} "
                    "(present in v1 baseline, absent in current)"
                )
                continue
            _diff_row(
                suite_name,
                scenario,
                base_rows[scenario],
                cur_rows[scenario],
                fields,
                changed,
            )

        for scenario in cur_rows:
            if scenario not in base_rows:
                added.append({"suite": suite_name, "scenario": scenario})
                warnings.append(
                    f"new scenario {suite_name}/{scenario} "
                    "(not in v1; warning only)"
                )

    for item in changed:
        if mode == MODE_STRICT_FREEZE:
            failures.append(
                "freeze mismatch {suite}/{scenario}.{field}: "
                "v1={baseline!r} current={current!r}".format(**item)
            )
        else:
            item["kind"] = "difference"
            item["note"] = (
                "Behavioral difference vs BTRACE-v1. "
                "Not labelled a regression; v1 is not a correctness oracle."
            )

    ok = not failures
    return {
        "mode": mode,
        "ok": ok,
        "missing": missing,
        "added": added,
        "changed": changed,
        "warnings": warnings,
        "failures": failures,
        "summary": {
            "n_missing": len(missing),
            "n_added": len(added),
            "n_changed": len(changed),
            "n_failures": len(failures),
            "n_warnings": len(warnings),
        },
    }


def _diff_row(
    suite: str,
    scenario: str,
    baseline_row: Mapping[str, Any],
    current_row: Mapping[str, Any],
    fields: Sequence[str],
    changed: List[Dict[str, Any]],
) -> None:
    for field in fields:
        left = baseline_row.get(field)
        right = current_row.get(field)
        if not _eq(left, right):
            changed.append(
                {
                    "suite": suite,
                    "scenario": scenario,
                    "field": field,
                    "baseline": left,
                    "current": right,
                }
            )


def format_comparison(result: Mapping[str, Any]) -> str:
    lines = [
        f"BTRACE-v1 comparison mode={result.get('mode')} ok={result.get('ok')}",
        f"missing={result.get('summary', {}).get('n_missing')} "
        f"changed={result.get('summary', {}).get('n_changed')} "
        f"added={result.get('summary', {}).get('n_added')}",
    ]
    for miss in result.get("missing") or []:
        lines.append(f"  MISSING {miss['suite']}/{miss['scenario']}")
    for ch in result.get("changed") or []:
        lines.append(
            "  DIFF {suite}/{scenario}.{field}: v1={baseline!r} → {current!r}".format(
                **ch
            )
        )
    for add in result.get("added") or []:
        lines.append(f"  NEW {add['suite']}/{add['scenario']} (warning)")
    for fail in result.get("failures") or []:
        lines.append(f"  FAIL {fail}")
    return "\n".join(lines)
