"""Safety helpers for same-benchmark evaluation output directories.

Evaluation infrastructure only — does not alter diagnosis algorithms.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, List, Sequence, Union

PathLike = Union[str, Path]

_CORAL = Path(__file__).resolve().parents[3]
_BASELINES = _CORAL / "btrace_outputs" / "baselines"
_KIOS_OUT = _CORAL / "btrace_outputs" / "kios"

# Historical / frozen paths that must never be selected as a new OUT_ROOT.
PROTECTED_BENCHMARK_OUTPUTS: tuple[Path, ...] = (
    _BASELINES / "btrace_v1_baseline.json",
    _BASELINES / "btrace_v1_baseline.md",
    _BASELINES / "btrace_v2_same_benchmark",
    _BASELINES / "phase15_causal_coverage",
    _BASELINES / "phase16_same_benchmark",
    _BASELINES / "phase31_remove_node_same_benchmark",
    _BASELINES / "phase32_post_structural_coverage_analysis",
    _BASELINES / "phase33_corrected_benchmark_fidelity",
    _KIOS_OUT / "tier2",
    _KIOS_OUT / "fault_suite",
    _KIOS_OUT / "repair_stress",
)


class ProtectedOutputError(ValueError):
    """Raised when an evaluation run would write into a frozen artifact path."""


def _resolve(path: PathLike) -> Path:
    return Path(path).expanduser().resolve()


def is_protected_output_root(path: PathLike) -> bool:
    """True if path is equal to or inside a protected historical output."""
    candidate = _resolve(path)
    for protected in PROTECTED_BENCHMARK_OUTPUTS:
        try:
            prot = protected.resolve()
        except FileNotFoundError:
            prot = protected
        if candidate == prot:
            return True
        if prot.is_file() and candidate == prot.parent:
            # Selecting the baselines directory itself is too broad; handled below.
            continue
        try:
            candidate.relative_to(prot)
            return True
        except ValueError:
            pass
        # Also reject writing *as* a protected leaf by name under baselines.
        if candidate.name == prot.name and candidate.parent == prot.parent:
            return True
    # Reject selecting the baselines root itself as OUT_ROOT.
    try:
        if candidate == _BASELINES.resolve():
            return True
    except FileNotFoundError:
        if candidate == _BASELINES:
            return True
    return False


def validate_new_benchmark_out_dir(path: PathLike) -> Path:
    """Return a resolved Path suitable for a fresh same-benchmark run.

    Raises ProtectedOutputError if the path would overwrite frozen artifacts.
    """
    out = _resolve(path)
    if is_protected_output_root(out):
        raise ProtectedOutputError(
            f"refusing to write benchmark outputs into protected path: {out}"
        )
    return out


def protected_paths_for_snapshot(extra: Sequence[PathLike] | None = None) -> List[Path]:
    """Paths evaluation scripts should mtime-check after a run."""
    paths: List[Path] = list(PROTECTED_BENCHMARK_OUTPUTS)
    if extra:
        paths.extend(Path(p) for p in extra)
    return paths
