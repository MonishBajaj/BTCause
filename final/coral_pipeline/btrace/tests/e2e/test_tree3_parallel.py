"""
Tree 3 — ParallelWithChain
==========================
InitSystem drives failures across a parallel and sequence branch via system_ready.
Validates recursion/provenance and correct handling of non-parallel-sibling concurrency.

FAILURE DIAGNOSIS:
  If root_cause == 'OpAlpha' or 'CheckBeta' instead of 'InitSystem':
    Fix 1 (upstream recursion) is broken.
  If provenance_edge_count == 0:
    Fix 2 (tick-precise BB edges) is broken.
  If concurrent_causes is wrong:
    Verify tree-specific branch concurrency expectations for OpAlpha/CheckBeta.

Run:
    python -m btrace.tests.e2e.test_tree3_parallel
"""
from __future__ import annotations

import sys

from btrace.tests.e2e.assertions import assert_pipeline_result
from btrace.tests.e2e.bt_definitions import make_tree3
from btrace.tests.e2e.pipeline_runner import run_full_pipeline


def main() -> None:
    tree_def = make_tree3()
    print("=" * 64)
    print(f"TREE 3: {tree_def.name}")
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
