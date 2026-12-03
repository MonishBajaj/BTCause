#!/usr/bin/env python3
"""Capture Phase-16 vs Phase-15: rerun frozen benchmark + write comparison artifacts."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Dict, List

_CORAL = Path(__file__).resolve().parents[3]
_REPO = _CORAL.parent
if str(_CORAL) not in sys.path:
    sys.path.insert(0, str(_CORAL))

from btrace.integrations.evaluation.phase16_compare import (  # noqa: E402
    PHASE16_ROOT,
    PHASE16_VS_PHASE15_JSON,
    PHASE16_VS_PHASE15_MD,
    build_phase16_comparison,
    write_phase16_vs_phase15,
)
from btrace.integrations.evaluation.same_benchmark_v2 import OUT_ROOT as SAME_BENCHMARK_ROOT  # noqa: E402
from btrace.integrations.evaluation.v1_baseline import BASELINE_JSON  # noqa: E402

PROTECTED = [
    _CORAL / "btrace_outputs" / "kios" / "tier2",
    _CORAL / "btrace_outputs" / "kios" / "fault_suite",
    _CORAL / "btrace_outputs" / "kios" / "repair_stress",
    BASELINE_JSON,
    SAME_BENCHMARK_ROOT,
    _CORAL / "btrace_outputs" / "baselines" / "phase15_causal_coverage",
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
    before = _snapshot(PROTECTED)
    env = os.environ.copy()
    kios = _REPO / "kios-main" / "kios_bt_planning"
    env["PYTHONPATH"] = os.pathsep.join([str(_CORAL), str(kios), env.get("PYTHONPATH", "")])
    env.setdefault("KIOS_DATA_DIR", str(_REPO / "kios-main" / "data"))

    cmd = [
        sys.executable,
        str(_CORAL / "btrace" / "integrations" / "scripts" / "evaluate_phase16_same_benchmark.py"),
    ]
    print("+", " ".join(cmd), flush=True)
    subprocess.check_call(cmd, cwd=str(_REPO), env=env)

    payload = build_phase16_comparison(phase16_root=PHASE16_ROOT, phase14_root=SAME_BENCHMARK_ROOT)
    write_phase16_vs_phase15(payload, PHASE16_VS_PHASE15_JSON, PHASE16_VS_PHASE15_MD)

    _assert_untouched(before)
    print(f"wrote {PHASE16_VS_PHASE15_MD}")
    print(f"phase16_headline={payload.get('phase16_headline')}")
    print(f"safety={payload.get('safety')}")
    print(f"changed={payload.get('changed_scenarios')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
