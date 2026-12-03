"""Phase 4A — post-run experiment matrix and observability comparison (read-only on BTRACE outputs)."""

from btrace.integrations.evaluation.baseline_matrix import build_baseline_row
from btrace.integrations.evaluation.export import (
    write_comparison_json,
    write_matrix_csv,
    write_matrix_json,
)
from btrace.integrations.evaluation.fault_suite import build_fault_suite_summary
from btrace.integrations.evaluation.observability import compare_runs
from btrace.integrations.evaluation.regression import compare_baselines
from btrace.integrations.evaluation.v1_baseline import harvest_all, render_markdown

__all__ = [
    "build_baseline_row",
    "build_fault_suite_summary",
    "compare_baselines",
    "compare_runs",
    "harvest_all",
    "render_markdown",
    "write_matrix_json",
    "write_matrix_csv",
    "write_comparison_json",
]
