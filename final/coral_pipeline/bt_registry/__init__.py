"""BT Registry package.

Public planning API is imported lazily so safety/matching modules can load
without requiring BTPG at import time (Registry R0).
"""

from __future__ import annotations

from typing import Any

__all__ = ["RetrievalResult", "get_or_plan_tree"]


def __getattr__(name: str) -> Any:
    if name in __all__:
        from bt_registry.retriever import RetrievalResult, get_or_plan_tree

        mapping = {
            "RetrievalResult": RetrievalResult,
            "get_or_plan_tree": get_or_plan_tree,
        }
        return mapping[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
