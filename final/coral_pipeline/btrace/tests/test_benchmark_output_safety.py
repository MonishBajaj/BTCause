"""Evaluation-only: protected benchmark output paths must not be writable as OUT_ROOT."""

from __future__ import annotations

from pathlib import Path

import pytest

from btrace.integrations.evaluation.benchmark_output_safety import (
    ProtectedOutputError,
    is_protected_output_root,
    validate_new_benchmark_out_dir,
)

_CORAL = Path(__file__).resolve().parents[2]
_BASELINES = _CORAL / "btrace_outputs" / "baselines"


def test_phase16_same_benchmark_rejected() -> None:
    target = _BASELINES / "phase16_same_benchmark"
    assert is_protected_output_root(target)
    with pytest.raises(ProtectedOutputError):
        validate_new_benchmark_out_dir(target)


def test_v2_and_v1_baselines_rejected() -> None:
    assert is_protected_output_root(_BASELINES / "btrace_v2_same_benchmark")
    assert is_protected_output_root(_BASELINES / "btrace_v1_baseline.json")
    with pytest.raises(ProtectedOutputError):
        validate_new_benchmark_out_dir(_BASELINES / "btrace_v2_same_benchmark")


def test_fresh_phase_directory_accepted(tmp_path: Path) -> None:
    # Prefer a path under baselines with a new name, without writing into protected dirs.
    fresh = _BASELINES / "phase17_intervention_model_same_benchmark_PROBE"
    # Do not create under real baselines in unit test — use tmp then also check name logic.
    accepted = validate_new_benchmark_out_dir(tmp_path / "phase17_intervention_model_same_benchmark")
    assert accepted.name == "phase17_intervention_model_same_benchmark"
    # Name collision with protected leaf under baselines must still be rejected.
    with pytest.raises(ProtectedOutputError):
        validate_new_benchmark_out_dir(_BASELINES / "phase16_same_benchmark")
    # Unused new name under baselines is allowed by the guard (caller creates it later).
    ok = validate_new_benchmark_out_dir(fresh)
    assert ok == fresh.resolve()
