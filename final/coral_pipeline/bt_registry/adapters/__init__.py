"""Adapters package — lazy export to avoid hard BTPG import at package load."""

from __future__ import annotations

from typing import Any

__all__ = ["register_vh_tree"]


def __getattr__(name: str) -> Any:
    if name == "register_vh_tree":
        from bt_registry.adapters.vh_symbolic_adapter import register_vh_tree

        return register_vh_tree
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
