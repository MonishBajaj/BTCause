"""BTRACE_REGISTRY_MODE: OFF vs PASSIVE (R0).

OFF
    Registry must not be consulted by BTRACE causal evaluation.

PASSIVE
    Registry may initialize / load cards for side-channel checks, but MUST NOT
    influence gaps, hypotheses, interventions, admissibility, symbolic AC,
    replay, AC1/2/3, or final diagnosis.

ACTIVE / semantic integration modes are intentionally undefined in R0.
"""

from __future__ import annotations

import os
from enum import Enum
from typing import Optional


class RegistryMode(str, Enum):
    OFF = "OFF"
    PASSIVE = "PASSIVE"


MODE_OFF = RegistryMode.OFF
MODE_PASSIVE = RegistryMode.PASSIVE

_ENV_KEY = "BTRACE_REGISTRY_MODE"


def get_registry_mode(default: RegistryMode = RegistryMode.OFF) -> RegistryMode:
    raw = (os.environ.get(_ENV_KEY) or "").strip().upper()
    if not raw:
        return default
    try:
        return RegistryMode(raw)
    except ValueError as exc:
        raise ValueError(
            f"invalid {_ENV_KEY}={raw!r}; allowed: OFF, PASSIVE (R0)"
        ) from exc


def require_passive_or_off(mode: Optional[RegistryMode] = None) -> RegistryMode:
    """R0 hard gate: only OFF/PASSIVE are defined."""
    resolved = mode if mode is not None else get_registry_mode()
    if resolved not in (RegistryMode.OFF, RegistryMode.PASSIVE):
        raise ValueError(f"R0 forbids mode {resolved}; use OFF or PASSIVE only")
    return resolved


def set_registry_mode(mode: RegistryMode) -> None:
    os.environ[_ENV_KEY] = mode.value
