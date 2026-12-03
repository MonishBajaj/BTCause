#!/usr/bin/env python3
"""
Validate BTPG symbolic → BTrace name coverage (Phase 3.5).

Runs ``BTPG/test_examples/main_RH.py`` with ``BTPG_BTRACE_ADAPTER=1`` and checks
stdout for ``[symbol_table] structure_map coverage`` (written by the adapter).

Usage (from repo machine)::

    python coral_pipeline/btrace/integrations/scripts/validate_btpg_symbolic_names.py

Or from ``BTPG/`` after installing coral deps::

    PYTHONPATH=/path/to/coral_pipeline:/path/to/BTPG \\
        BTPG_BTRACE_ADAPTER=1 python test_examples/main_RH.py
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    here = Path(__file__).resolve()
    coral = here.parents[3]
    btpg = coral.parent / "BTPG"
    main_rh = btpg / "test_examples" / "main_RH.py"
    if not main_rh.is_file():
        print("Expected BTPG at", btpg, "- adjust paths if layout differs.")
        return 2

    env = os.environ.copy()
    env["BTPG_BTRACE_ADAPTER"] = "1"
    env["PYTHONPATH"] = os.pathsep.join(
        [str(btpg), str(coral), env.get("PYTHONPATH", "")]
    ).strip(os.pathsep)

    proc = subprocess.run(
        [sys.executable, str(main_rh)],
        cwd=str(btpg),
        env=env,
        capture_output=True,
        text=True,
        timeout=300,
    )
    out = proc.stdout + proc.stderr
    if "[symbol_table] structure_map coverage" in out:
        for line in out.splitlines():
            if "[symbol_table]" in line or "[BTPGSymbolicTickAdapter] name alignment" in line:
                print(line)
        return proc.returncode
    print(out[-4000:] if len(out) > 4000 else out)
    print("---")
    print("No coverage line found; exit code:", proc.returncode)
    return proc.returncode or 1


if __name__ == "__main__":
    raise SystemExit(main())
