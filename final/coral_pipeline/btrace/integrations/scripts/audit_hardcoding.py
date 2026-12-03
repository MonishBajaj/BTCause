#!/usr/bin/env python3
"""
Phase 5F/5G — Scan integration modules for task-specific literals and planner coupling.

Usage::

    python -m btrace.integrations.scripts.audit_hardcoding
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Iterable, List, Tuple

# Task-specific literals to flag (lowercase match on word boundaries).
LITERALS = (
    "tv",
    "computer",
    "microwave",
    "cutlets",
    "fridge",
    "apple",
)

# Planner / explicit-goal coupling (must not appear in generic modules).
PLANNER_MARKERS = (
    "goal_str",
    "key_objects",
    "planner_algorithm",
)

UNSAFE_PATH_PARTS = (
    "generic_bt_semantics.py",
    "generic_outcome.py",
    "generic_runtime_report.py",
    "generic_runtime_pipeline.py",
    "domain_semantics.py",
    "domain_llm_context.py",
    "integrations/evaluation",
)

ALLOWED_PATH_PARTS = (
    "/tests/",
    "/test_",
    "fault",
    "example",
    "main_VH",
    "main_BT",
    "main_RH",
    "tree.btml",
    "btrace_outputs",
    "audit_hardcoding",
    "runtime_outcome.py",
    "goal_scoped_filter.py",
    "virtualhome_semantics.py",
    "runtime_report_overlay.py",
    "domain_aware_llm_report.py",
    "domain_llm_context.py",
)

ALLOWED_LINE_MARKERS = (
    "# audit:allow",
    "ALLOWED:",
    "example only",
    "never required",
    "optional metadata",
    "metadata.goal_str",
    "Explicit goal predicate",
    "Token from metadata",
)


def _integrations_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _is_allowed_path(path: Path) -> bool:
    s = str(path).replace("\\", "/")
    return any(p in s for p in ALLOWED_PATH_PARTS)


def _is_unsafe_path(path: Path) -> bool:
    if path.name in (
        "generic_bt_semantics.py",
        "generic_outcome.py",
        "generic_runtime_report.py",
        "generic_runtime_pipeline.py",
    ):
        return True
    rel = str(path.relative_to(_integrations_root())).replace("\\", "/")
    return any(part in rel for part in UNSAFE_PATH_PARTS)


def _scan_file(path: Path) -> List[Tuple[int, str, str, str]]:
    """Return (line_no, token, kind, status) hits."""
    hits: List[Tuple[int, str, str, str]] = []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return hits
    for i, line in enumerate(text.splitlines(), start=1):
        if any(m in line for m in ALLOWED_LINE_MARKERS):
            continue
        lower = line.lower()
        for lit in LITERALS:
            if re.search(rf"\b{re.escape(lit)}\b", lower):
                status = "unsafe" if _is_unsafe_path(path) else "allowed"
                hits.append((i, lit, "literal", status))
        if _is_unsafe_path(path):
            for marker in PLANNER_MARKERS:
                if marker not in line:
                    continue
                if any(m in line for m in ALLOWED_LINE_MARKERS):
                    continue
                if "metadata.get(" in line or "metadata[" in line:
                    continue
                hits.append((i, marker, "planner", "unsafe"))
    return hits


def scan_directory(root: Path) -> List[Tuple[Path, int, str, str, str]]:
    results: List[Tuple[Path, int, str, str, str]] = []
    for path in sorted(root.rglob("*.py")):
        if _is_allowed_path(path):
            for line_no, token, kind, status in _scan_file(path):
                results.append((path, line_no, token, kind, "allowed"))
            continue
        for line_no, token, kind, status in _scan_file(path):
            if _is_unsafe_path(path):
                status = "unsafe"
            results.append((path, line_no, token, kind, status))
    return results


def _scan_test_examples(root: Path) -> List[Tuple[Path, int, str, str, str]]:
    """Generic runner must not embed demo literals or planner args."""
    generic_runner = root / "BTPG" / "test_examples" / "main_BT_runtime_btrace.py"
    results: List[Tuple[Path, int, str, str, str]] = []
    if not generic_runner.is_file():
        return results
    text = generic_runner.read_text(encoding="utf-8")
    for i, line in enumerate(text.splitlines(), start=1):
        if any(m in line for m in ALLOWED_LINE_MARKERS):
            continue
        lower = line.lower()
        for lit in LITERALS:
            if re.search(rf"\b{re.escape(lit)}\b", lower):
                results.append((generic_runner, i, lit, "literal", "unsafe"))
        for marker in PLANNER_MARKERS:
            if marker not in line:
                continue
            if line.strip().startswith(('"', "'")) or "without" in line.lower():
                continue
            if "add_argument" in line or re.search(rf"\b{marker}\s*=", line):
                results.append((generic_runner, i, marker, "planner", "unsafe"))
    return results


def main(argv: Iterable[str] | None = None) -> int:
    del argv
    root = _integrations_root()
    repo_root = root.parent.parent.parent
    results = scan_directory(root)
    results.extend(_scan_test_examples(repo_root))
    unsafe = [r for r in results if r[4] == "unsafe"]
    print(f"Scanned integrations: {root}")
    print(f"Total matches: {len(results)} (unsafe: {len(unsafe)})")
    for path, line_no, token, kind, status in results:
        rel = path.relative_to(root) if path.is_relative_to(root) else path
        print(f"  [{status:16}] {rel}:{line_no}  {kind}={token!r}")
    if unsafe:
        print("\nFAILED: unsafe literals or planner coupling in generic modules.")
        return 1
    print("\nPASSED: no unsafe literals in generic modules.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
