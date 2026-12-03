"""
Minimal check: launch VirtualHome Unity player and reach comm.reset (HTTP 8080).

Run from this directory::

    python smoke_vh_unity.py
"""
from __future__ import annotations

import sys
from pathlib import Path

_BTPG_ROOT = Path(__file__).resolve().parent.parent
if str(_BTPG_ROOT) not in sys.path:
    sys.path.insert(0, str(_BTPG_ROOT))

from btpg.envs.virtualhome.envs.vh_env_test import VHEnvTest  # noqa: E402


def main() -> int:
    VHEnvTest.headless = False
    print("[smoke_vh_unity] headless=False, creating VHEnvTest() …")
    env = VHEnvTest()
    print("[smoke_vh_unity] simulator_path:", getattr(env, "simulator_path", "(n/a)"))
    print("[smoke_vh_unity] calling reset() (loads scenario + talks to Unity) …")
    env.reset()
    print("[smoke_vh_unity] reset OK — Unity HTTP API responded.")
    env.close()
    print("[smoke_vh_unity] done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
