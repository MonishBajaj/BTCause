#!/usr/bin/env python3
"""
Capture the BTRACE-v1 regression baseline.

Harvests historical KIOS/Tier-2/Phase-6 artifacts (read-only) and records
current unit, e2e, and KIOS integration test counts.

Writes only under coral_pipeline/btrace_outputs/baselines/.
Never writes to kios/tier2, kios/fault_suite, or kios/repair_stress.
"""

from __future__ import annotations

import json
import os
import sys
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path
from typing import Any, Dict, List, Optional

_CORAL = Path(__file__).resolve().parents[3]
_REPO = _CORAL.parent
if str(_CORAL) not in sys.path:
    sys.path.insert(0, str(_CORAL))

from btrace.integrations.evaluation.v1_baseline import (  # noqa: E402
    BASELINES_DIR,
    DO_NOT_OVERWRITE,
    attach_pytest,
    harvest_all,
    write_baseline_artifacts,
)

PROTECTED = [
    _CORAL / "btrace_outputs" / "kios" / "tier2",
    _CORAL / "btrace_outputs" / "kios" / "fault_suite",
    _CORAL / "btrace_outputs" / "kios" / "repair_stress",
]


class _PytestCounts:
    def __init__(self) -> None:
        self.passed = 0
        self.failed = 0
        self.skipped = 0
        self.errors = 0
        self.exit_code: Optional[int] = None
        self.nodeids: Dict[str, str] = {}

    def pytest_runtest_logreport(self, report: Any) -> None:  # noqa: ANN401
        nodeid = getattr(report, "nodeid", "")
        if report.when == "setup" and report.failed:
            self.errors += 1
            self.nodeids[nodeid] = "error"
        elif report.skipped and report.when in ("setup", "call"):
            if nodeid not in self.nodeids:
                self.skipped += 1
                self.nodeids[nodeid] = "skipped"
        elif report.when == "call":
            if report.passed:
                self.passed += 1
                self.nodeids[nodeid] = "passed"
            elif report.failed:
                self.failed += 1
                self.nodeids[nodeid] = "failed"
        elif report.when == "teardown" and report.failed:
            self.errors += 1

    def as_dict(self) -> Dict[str, Any]:
        return {
            "passed": self.passed,
            "failed": self.failed,
            "skipped": self.skipped,
            "errors": self.errors,
            "exit_code": self.exit_code,
            "collected": len(self.nodeids),
        }


def _run_pytest(args: List[str]) -> Dict[str, Any]:
    import pytest

    collector = _PytestCounts()
    env_keep = os.environ.get("OPENAI_API_KEY")
    os.environ.pop("OPENAI_API_KEY", None)
    try:
        collector.exit_code = pytest.main(args, plugins=[collector])
    finally:
        if env_keep is not None:
            os.environ["OPENAI_API_KEY"] = env_keep
    payload = collector.as_dict()
    payload["args"] = args
    return payload


def capture_unit_tests() -> Dict[str, Any]:
    args = [
        str(_CORAL / "btrace" / "tests"),
        "--ignore=" + str(_CORAL / "btrace" / "tests" / "e2e"),
        "--ignore=" + str(_CORAL / "btrace" / "tests" / "test_kios_integration.py"),
        "-q",
        "--tb=no",
    ]
    print("[capture] pytest unit (excluding e2e + kios integration)")
    return _run_pytest(args)


def capture_kios_integration() -> Dict[str, Any]:
    args = [
        str(_CORAL / "btrace" / "tests" / "test_kios_integration.py"),
        "-q",
        "--tb=no",
    ]
    print("[capture] pytest KIOS integration")
    return _run_pytest(args)


def capture_e2e_trees(*, log_path: Optional[Path] = None) -> Dict[str, Any]:
    from btrace.tests.e2e.assertions import assert_pipeline_result
    from btrace.tests.e2e.bt_definitions import (
        make_tree1,
        make_tree2,
        make_tree3,
        make_tree4,
        make_tree5,
    )
    from btrace.tests.e2e.pipeline_runner import run_full_pipeline

    makers = [
        ("SimpleSequence", "CheckPower", make_tree1),
        ("ChainedDependency", "ReadSensor", make_tree2),
        ("ParallelWithChain", "InitSystem", make_tree3),
        ("SelectorFallback", "AcquireLock", make_tree4),
        ("DeepCascade", "ReadGPS", make_tree5),
    ]
    trees: List[Dict[str, Any]] = []
    passed = failed = errors = 0
    env_keep = os.environ.get("OPENAI_API_KEY")
    os.environ.pop("OPENAI_API_KEY", None)
    buf = StringIO()
    print("[capture] e2e trees")
    try:
        with redirect_stdout(buf), redirect_stderr(buf):
            for name, expected, maker in makers:
                row: Dict[str, Any] = {
                    "scenario": name,
                    "fault_type": "synthetic_tree",
                    "expected_root_cause": expected,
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
                    "passed": False,
                    "error": None,
                }
                try:
                    tree_def = maker()
                    result = run_full_pipeline(tree_def)
                    ok = assert_pipeline_result(tree_def, result)
                    root = result.root_cause
                    hp_results = list(result.hp_results or [])
                    selected_hp = None
                    if root:
                        selected_hp = next(
                            (h for h in hp_results if getattr(h, "node_name", None) == root),
                            None,
                        )
                    elif len(hp_results) == 1:
                        selected_hp = hp_results[0]
                    row.update(
                        {
                            "btrace_root_cause": root,
                            "btrace_available": root is not None,
                            "btrace_match": (root == expected) if root or expected else None,
                            "mission_outcome": getattr(result.explanation, "mission_outcome", None)
                            if result.explanation
                            else None,
                            "hp_ac1": getattr(selected_hp, "ac1_passed", None) if selected_hp else None,
                            "hp_ac2": getattr(selected_hp, "ac2_passed", None) if selected_hp else None,
                            "responsibility": getattr(selected_hp, "responsibility", None)
                            if selected_hp
                            else None,
                            "causal_candidates": [
                                getattr(h, "node_name", None) for h in hp_results
                            ],
                            "tick_count": len(tree_def.tick_records),
                            "failure_node_count": len(result.dag_nodes or []),
                            "causal_edge_count": len(result.dag_edges or []),
                            "passed": bool(ok),
                            "hp_source": (
                                "selected_root_cause"
                                if root and selected_hp is not None
                                else ("sole_candidate" if selected_hp is not None and not root else None)
                            ),
                        }
                    )
                    if ok:
                        passed += 1
                    else:
                        failed += 1
                except Exception as exc:  # noqa: BLE001 — capture must not abort the suite
                    row["error"] = f"{type(exc).__name__}: {exc}"
                    errors += 1
                trees.append(row)
    finally:
        if env_keep is not None:
            os.environ["OPENAI_API_KEY"] = env_keep
        if log_path is not None:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            log_path.write_text(buf.getvalue(), encoding="utf-8")

    summary = {
        "passed": passed,
        "failed": failed,
        "skipped": 0,
        "errors": errors,
        "exit_code": 0 if failed == 0 and errors == 0 else 1,
        "collected": len(trees),
    }
    result: Dict[str, Any] = {"trees": trees, "summary": summary}
    if log_path is not None:
        result["log_path"] = str(log_path)
    return result


def _assert_historical_untouched() -> None:
    for path in PROTECTED:
        if not path.is_dir():
            raise SystemExit(f"historical directory missing (not overwritten, absent): {path}")


def main() -> int:
    _assert_historical_untouched()
    BASELINES_DIR.mkdir(parents=True, exist_ok=True)

    print("[capture] harvesting historical artifacts (read-only)")
    payload = harvest_all()
    # Write suite freeze first so the on-disk comparator test can pass.
    write_baseline_artifacts(payload)

    unit = capture_unit_tests()
    (BASELINES_DIR / "pytest_unit.json").write_text(
        json.dumps(unit, indent=2) + "\n", encoding="utf-8"
    )

    e2e = capture_e2e_trees()
    e2e_out = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "trees": e2e["trees"],
        "summary": e2e["summary"],
    }
    (BASELINES_DIR / "e2e_trees.json").write_text(
        json.dumps(e2e_out, indent=2, default=str) + "\n", encoding="utf-8"
    )

    kios = capture_kios_integration()
    (BASELINES_DIR / "pytest_kios_integration.json").write_text(
        json.dumps(kios, indent=2) + "\n", encoding="utf-8"
    )

    pytest_block = {
        "unit": {
            "passed": unit.get("passed"),
            "failed": unit.get("failed"),
            "skipped": unit.get("skipped"),
            "errors": unit.get("errors"),
            "exit_code": unit.get("exit_code"),
            "artifact": "pytest_unit.json",
        },
        "e2e": {
            "passed": e2e["summary"]["passed"],
            "failed": e2e["summary"]["failed"],
            "skipped": e2e["summary"]["skipped"],
            "errors": e2e["summary"]["errors"],
            "exit_code": e2e["summary"]["exit_code"],
            "artifact": "e2e_trees.json",
        },
        "kios_integration": {
            "passed": kios.get("passed"),
            "failed": kios.get("failed"),
            "skipped": kios.get("skipped"),
            "errors": kios.get("errors"),
            "exit_code": kios.get("exit_code"),
            "artifact": "pytest_kios_integration.json",
        },
    }
    payload = attach_pytest(payload, pytest_block)
    write_baseline_artifacts(payload)

    print()
    print(f"wrote {BASELINES_DIR / 'btrace_v1_baseline.json'}")
    print(f"wrote {BASELINES_DIR / 'btrace_v1_baseline.md'}")
    print(f"protected (untouched): {', '.join(DO_NOT_OVERWRITE)}")
    t2 = (payload.get("suites") or {}).get("tier2", {}).get("summary") or {}
    print(
        "tier2 freeze: "
        f"btrace_match={t2.get('btrace_matches_expected')}/{t2.get('n_fault_scenarios')} "
        f"tip_match={t2.get('tip_matches_expected')}/{t2.get('n_fault_scenarios')} "
        f"beats_tip={t2.get('btrace_beats_tip')}/{t2.get('n_fault_scenarios')} "
        f"available={t2.get('btrace_available')}/{t2.get('n_fault_scenarios')}"
    )
    print(
        f"pytest unit: {unit.get('passed')}p/{unit.get('failed')}f/"
        f"{unit.get('skipped')}s/{unit.get('errors')}e"
    )
    print(
        f"e2e: {e2e['summary']['passed']}p/{e2e['summary']['failed']}f/"
        f"{e2e['summary']['errors']}e"
    )
    print(
        f"kios integration: {kios.get('passed')}p/{kios.get('failed')}f/"
        f"{kios.get('skipped')}s/{kios.get('errors')}e"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
