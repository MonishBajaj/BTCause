"""
Tree 5 — DeepCascade
====================
Deep sequence-selector cascade with ReadGPS as true upstream root and dual downstream readers.
Validates recursion, provenance, and non-parallel concurrency expectations in the deepest tree.

FAILURE DIAGNOSIS for Tree 5:

  If root_cause == "CheckGPS" or "VerifyGPS" instead of "ReadGPS":
    Fix 1 (upstream recursion) is broken.
    find_root_cause() is stopping at CheckGPS/VerifyGPS (proximate)
    instead of walking back to ReadGPS.

  If provenance_edge_count == 0:
    Fix 2 (tick-precise BB edges) is broken.
    build_provenance_edges() is not emitting ReadGPS→CheckGPS
    or ReadGPS→VerifyGPS edges.

  If concurrent_causes contains "CheckGPS" and "VerifyGPS" but they
  came from parallel_arbitrator (Fix 3) rather than find_root_cause:
    Fix 3 is firing incorrectly. CheckGPS parent=NominalTask (Sequence),
    VerifyGPS parent=SafetyTask (Sequence). Neither is Parallel.
    _are_parallel_siblings() must return False for them.
    Check graph_builder._are_parallel_siblings() logic.

  If recursion_depth == 0:
    The DAG has no edges from ReadGPS to CheckGPS/VerifyGPS.
    Fix 2 provenance edges are missing. Check structure_map
    has correct blackboard_reads for CheckGPS and VerifyGPS.

Run:
    python -m btrace.tests.e2e.test_tree5_deep
"""
from __future__ import annotations

import sys

from btrace.tests.e2e.assertions import assert_pipeline_result
from btrace.tests.e2e.bt_definitions import make_tree5
from btrace.tests.e2e.pipeline_runner import run_full_pipeline


def main() -> None:
    tree_def = make_tree5()
    print("=" * 64)
    print(f"TREE 5: {tree_def.name}")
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
