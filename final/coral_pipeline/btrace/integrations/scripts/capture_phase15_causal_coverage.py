#!/usr/bin/env python3
"""Phase 15: causal coverage analysis over frozen same-benchmark artifacts.

Evaluation only — does not rerun BTRACE causal algorithms or overwrite baselines.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Dict, List

_CORAL = Path(__file__).resolve().parents[3]
_REPO = _CORAL.parent
if str(_CORAL) not in sys.path:
    sys.path.insert(0, str(_CORAL))

from btrace.integrations.evaluation.causal_coverage import (  # noqa: E402
    PHASE15_OUT,
    analyze_all,
)
from btrace.integrations.evaluation.phase15_compare import (  # noqa: E402
    compare_same_benchmark_to_phase14_scratch,
    write_phase15_artifacts,
    write_phase15_vs_phase14,
)
from btrace.integrations.evaluation.same_benchmark_v2 import OUT_ROOT as SAME_BENCHMARK_ROOT  # noqa: E402
from btrace.integrations.evaluation.v1_baseline import BASELINE_JSON  # noqa: E402

PROTECTED = [
    _CORAL / "btrace_outputs" / "kios" / "tier2",
    _CORAL / "btrace_outputs" / "kios" / "fault_suite",
    _CORAL / "btrace_outputs" / "kios" / "repair_stress",
    BASELINE_JSON,
    SAME_BENCHMARK_ROOT,
    _CORAL / "btrace_outputs" / "baselines" / "phase14_vs_phase13.json",
    _CORAL / "btrace_outputs" / "baselines" / "phase14_vs_phase13.md",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase14_tier2",
    _CORAL / "btrace_outputs" / "baselines" / "scratch_phase14_phase6",
]


def _snapshot(paths: List[Path]) -> Dict[Path, tuple]:
    out: Dict[Path, tuple] = {}
    for path in paths:
        if path.exists():
            st = path.stat()
            out[path] = (st.st_mtime_ns, st.st_size if path.is_file() else None)
    return out


def _assert_untouched(before: Dict[Path, tuple]) -> None:
    for path, stamp in before.items():
        if not path.exists():
            raise SystemExit(f"protected path disappeared: {path}")
        now = (path.stat().st_mtime_ns, path.stat().st_size if path.is_file() else None)
        if now != stamp:
            raise SystemExit(f"protected path was modified: {path}")


def main() -> int:
    if not SAME_BENCHMARK_ROOT.is_dir():
        raise SystemExit(f"missing same-benchmark root: {SAME_BENCHMARK_ROOT}")
    before = _snapshot(PROTECTED)

    payload = analyze_all(root=SAME_BENCHMARK_ROOT)
    write_phase15_artifacts(payload, PHASE15_OUT)

    identity = compare_same_benchmark_to_phase14_scratch(
        same_root=SAME_BENCHMARK_ROOT,
        phase14_tier2=_CORAL / "btrace_outputs" / "baselines" / "scratch_phase14_tier2",
        phase14_phase6=_CORAL / "btrace_outputs" / "baselines" / "scratch_phase14_phase6",
    )
    write_phase15_vs_phase14(identity, PHASE15_OUT)

    _assert_untouched(before)

    print(f"wrote {PHASE15_OUT}")
    print(f"causal_identical={identity.get('identical')}")
    print(f"verdict={payload.get('verdict_counts')}")
    print(f"funnel_largest_drop={((payload.get('funnel') or {}).get('largest_drop'))}")
    matrix = payload.get("first_loss_matrix") or []
    for row in matrix:
        if not row.get("final_match"):
            print(
                f"  MISS {row.get('scenario')}: first_loss={row.get('first_loss_stage')} "
                f"class={row.get('failure_class')} final={row.get('final_result')}"
            )
    return 0 if identity.get("identical") else 2


if __name__ == "__main__":
    raise SystemExit(main())
