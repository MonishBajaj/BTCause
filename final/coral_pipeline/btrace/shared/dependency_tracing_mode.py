"""BTRACE_DEPENDENCY_TRACING_V2: OFF vs ACTIVE (Phase 1).

OFF
    V2 tracer must not run. No sidecar artifact. Downstream stages unchanged.

ACTIVE
    FailureDirectedDependencyTracer runs after Step 9 and emits an observational
    sidecar only. Must not mutate CausalGapAnalysis or alter Steps 10–16 inputs.
"""

from __future__ import annotations

import os
from enum import Enum
from typing import Optional


class DependencyTracingV2Mode(str, Enum):
    OFF = "OFF"
    ACTIVE = "ACTIVE"


MODE_OFF = DependencyTracingV2Mode.OFF
MODE_ACTIVE = DependencyTracingV2Mode.ACTIVE

_ENV_KEY = "BTRACE_DEPENDENCY_TRACING_V2"


def get_dependency_tracing_v2_mode(
    default: DependencyTracingV2Mode = DependencyTracingV2Mode.OFF,
) -> DependencyTracingV2Mode:
    raw = (os.environ.get(_ENV_KEY) or "").strip().upper()
    if not raw:
        return default
    try:
        return DependencyTracingV2Mode(raw)
    except ValueError as exc:
        raise ValueError(
            f"invalid {_ENV_KEY}={raw!r}; allowed: OFF, ACTIVE"
        ) from exc


def is_dependency_tracing_v2_active(
    mode: Optional[DependencyTracingV2Mode] = None,
) -> bool:
    resolved = mode if mode is not None else get_dependency_tracing_v2_mode()
    return resolved == DependencyTracingV2Mode.ACTIVE


def set_dependency_tracing_v2_mode(mode: DependencyTracingV2Mode) -> None:
    os.environ[_ENV_KEY] = mode.value
