from __future__ import annotations

from typing import List

from btrace.tests.e2e.bt_definitions import TreeDefinition
from btrace.tests.e2e.pipeline_runner import PipelineResult


def assert_pipeline_result(tree_def: TreeDefinition, result: PipelineResult) -> bool:
    failed_checks: List[str] = []
    passed_count = 0

    # CHECK 1 — Root cause match
    check1_pass = False
    if result.is_concurrent:
        check1_pass = tree_def.known_root_cause in result.concurrent_root_causes
        actual_root = result.concurrent_root_causes
    else:
        check1_pass = result.root_cause == tree_def.known_root_cause
        actual_root = result.root_cause
    if check1_pass:
        print("  CHECK 1 [Root cause match]     PASS")
        passed_count += 1
    else:
        print(
            "  CHECK 1 [Root cause match]     FAIL — "
            f"Root cause: got '{actual_root}', expected '{tree_def.known_root_cause}'"
        )
        failed_checks.append("root_cause_match")

    # CHECK 2 — Recursion depth
    if not check1_pass:
        print("  CHECK 2 [Recursion depth]      PASS — skipped (check 1 failed)")
        passed_count += 1
    elif result.recursion_depth == tree_def.expected_recursion_depth:
        print("  CHECK 2 [Recursion depth]      PASS")
        passed_count += 1
    else:
        print(
            "  CHECK 2 [Recursion depth]      FAIL — "
            f"Depth: got {result.recursion_depth}, expected {tree_def.expected_recursion_depth}"
        )
        failed_checks.append("recursion_depth")

    # CHECK 3 — Provenance edges
    if tree_def.expected_provenance_edge_count > 0:
        if result.provenance_edge_count >= tree_def.expected_provenance_edge_count:
            print("  CHECK 3 [Provenance edges]     PASS")
            passed_count += 1
        else:
            print(
                "  CHECK 3 [Provenance edges]     FAIL — "
                f"Provenance edges: got {result.provenance_edge_count}, "
                f"expected >= {tree_def.expected_provenance_edge_count}"
            )
            failed_checks.append("provenance_edges")
    else:
        print("  CHECK 3 [Provenance edges]     PASS — skipped")
        passed_count += 1

    # CHECK 4 — Concurrent causes
    if tree_def.expected_concurrent_causes:
        observed = set(result.concurrent_causes) | set(result.concurrent_root_causes)
        missing = [n for n in tree_def.expected_concurrent_causes if n not in observed]
        if not missing:
            print("  CHECK 4 [Concurrent causes]    PASS")
            passed_count += 1
        else:
            print(
                "  CHECK 4 [Concurrent causes]    FAIL — "
                f"Missing concurrent: {missing}"
            )
            failed_checks.append("concurrent_causes")
    else:
        print("  CHECK 4 [Concurrent causes]    PASS — skipped")
        passed_count += 1

    # CHECK 5 — Unresolvable predecessors (warn only)
    if result.unresolvable_predecessors:
        print(
            "  CHECK 5 [Unresolvable preds]   WARN — "
            f"{result.unresolvable_predecessors}"
        )
    else:
        print("  CHECK 5 [Unresolvable preds]   PASS")
    passed_count += 1

    # CHECK 6 — No critical crashes
    critical = [k for k in ("step1", "step3", "step4") if k in result.step_errors]
    non_critical = [
        k for k in ("step2", "step5a", "step5b", "step6") if k in result.step_errors
    ]
    if critical:
        print(
            "  CHECK 6 [No critical crashes]  FAIL — "
            f"critical steps failed: {critical}"
        )
        failed_checks.append("critical_crashes")
    elif non_critical:
        print(
            "  CHECK 6 [No critical crashes]  WARN — "
            f"non-critical step errors: {non_critical}"
        )
        passed_count += 1
    else:
        print("  CHECK 6 [No critical crashes]  PASS")
        passed_count += 1

    # CHECK 7 — Provenance in DAG
    if tree_def.expected_provenance_edge_count == 0:
        print("  CHECK 7 [Provenance in DAG]    PASS — skipped")
        passed_count += 1
    elif any(result.edge_provenance_flags.values()):
        print("  CHECK 7 [Provenance in DAG]    PASS")
        passed_count += 1
    else:
        print(
            "  CHECK 7 [Provenance in DAG]    FAIL — "
            "No provenance-based DAG edges found — Fix 2 may be broken"
        )
        failed_checks.append("provenance_in_dag")

    if failed_checks:
        print(
            f"CHECKS: {passed_count}/7 passed — FAILED: {failed_checks} ✗"
        )
        return False

    print("CHECKS: 7/7 passed — ALL CHECKS PASSED ✓")
    return True
