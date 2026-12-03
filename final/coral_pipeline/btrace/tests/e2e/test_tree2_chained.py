"""
Tree 2 — ChainedDependency
==========================
ReadSensor fails, ValidateData depends on sensor_data, and ComputeResult is blocked.
Most important fix-validation tree for upstream recursion and provenance edges.

FAILURE DIAGNOSIS:
  If root_cause == 'ValidateData' instead of 'ReadSensor':
    Fix 1 (upstream recursion) is broken.
  If provenance_edge_count == 0:
    Fix 2 (tick-precise BB edges) is broken.
  If concurrent_causes is wrong:
    This tree should not produce concurrent causes.

Run:
    python -m btrace.tests.e2e.test_tree2_chained
"""
from __future__ import annotations

import sys

from btrace.tests.e2e.assertions import assert_pipeline_result
from btrace.tests.e2e.bt_definitions import make_tree2
from btrace.tests.e2e.pipeline_runner import run_full_pipeline


def main() -> None:
    tree_def = make_tree2()
    print("=" * 64)
    print(f"TREE 2: {tree_def.name}")
    print(f"DESC:   {tree_def.description}")
    print(f"EXPECTED ROOT:  {tree_def.known_root_cause}")
    print(f"EXPECTED DEPTH: {tree_def.expected_recursion_depth}")
    if tree_def.expected_concurrent_causes:
        print(f"EXPECTED CONCURRENT: {tree_def.expected_concurrent_causes}")
    print("=" * 64)
    result = run_full_pipeline(tree_def)
    passed = assert_pipeline_result(tree_def, result)
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
