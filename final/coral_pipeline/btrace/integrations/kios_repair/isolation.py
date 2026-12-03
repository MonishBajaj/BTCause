"""Static isolation checks: no repair→BTRACE feedback APIs; dependency direction."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import List, Tuple

FORBIDDEN_API_NAMES = frozenset(
    {
        "mark_confirmed_from_repair_success",
        "update_btrace_from_kios",
        "promote_possible_to_confirmed",
        "set_final_status_from_repair",
        "overwrite_diagnosis_from_repair",
    }
)

KIOS_REPAIR_DIR = Path(__file__).resolve().parent
BTRACE_SHARED = Path(__file__).resolve().parents[2] / "shared"
KIOS_MAIN_PKG = Path(__file__).resolve().parents[4] / "kios-main" / "kios_bt_planning"


def scan_forbidden_feedback_apis(root: Path = KIOS_REPAIR_DIR) -> List[str]:
    """Return list of violations: forbidden API names defined/imported in kios_repair."""
    hits: List[str] = []
    for path in root.rglob("*.py"):
        if path.name.startswith("test_"):
            continue
        src = path.read_text(encoding="utf-8")
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name in FORBIDDEN_API_NAMES:
                hits.append(f"{path.name}: def {node.name}")
            if isinstance(node, ast.AsyncFunctionDef) and node.name in FORBIDDEN_API_NAMES:
                hits.append(f"{path.name}: async def {node.name}")
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    if alias.name in FORBIDDEN_API_NAMES:
                        hits.append(f"{path.name}: import {alias.name}")
    return hits


def assert_no_repair_feedback_apis() -> None:
    hits = scan_forbidden_feedback_apis()
    if hits:
        raise AssertionError("Forbidden repair→diagnosis APIs found: " + "; ".join(hits))


def kios_main_imports_btrace() -> List[str]:
    """kios-main core must not import BTRACE."""
    hits: List[str] = []
    if not KIOS_MAIN_PKG.is_dir():
        return hits
    for path in KIOS_MAIN_PKG.rglob("*.py"):
        if ".venv" in path.parts:
            continue
        try:
            src = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if "btrace" in src or "coral_pipeline" in src:
            # crude but effective for K1 audit
            for i, line in enumerate(src.splitlines(), 1):
                if ("import btrace" in line or "from btrace" in line or "coral_pipeline" in line) and not line.strip().startswith("#"):
                    hits.append(f"{path.relative_to(KIOS_MAIN_PKG)}:{i}: {line.strip()}")
    return hits


def shared_causal_imports_kios_repair() -> List[str]:
    """Frozen BTRACE shared causal core must not import kios_repair."""
    hits: List[str] = []
    if not BTRACE_SHARED.is_dir():
        return hits
    for path in BTRACE_SHARED.rglob("*.py"):
        try:
            src = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if "kios_repair" in src:
            for i, line in enumerate(src.splitlines(), 1):
                if "kios_repair" in line and not line.strip().startswith("#"):
                    hits.append(f"{path.name}:{i}: {line.strip()}")
    return hits
