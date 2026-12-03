"""
Backward-compatible entry for the Phase 5 planner demo.

The goal-free generic runner is ``main_BT_runtime_btrace.py``.
The full VirtualHome planner demo (goal_str, key_objects, hbtp) lives in
``main_VH_runtime_btrace_demo.py``.
"""
from __future__ import annotations

import sys

from main_VH_runtime_btrace_demo import main

if __name__ == "__main__":
    print(
        "[main_VH_runtime_btrace] Redirecting to planner demo. "
        "For goal-free runs use: python main_BT_runtime_btrace.py --help",
        file=sys.stderr,
    )
    raise SystemExit(main())
