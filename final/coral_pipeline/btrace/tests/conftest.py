"""Ensure `coral_pipeline` is on sys.path so `btrace` imports resolve."""

from __future__ import annotations

import sys
from pathlib import Path

_CORAL_PIPELINE_ROOT = Path(__file__).resolve().parents[2]
if str(_CORAL_PIPELINE_ROOT) not in sys.path:
    sys.path.insert(0, str(_CORAL_PIPELINE_ROOT))
