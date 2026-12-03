#!/usr/bin/env python3
"""Explicit launcher for the opt-in PyBullet MIOS backend."""

from __future__ import annotations

import argparse
import asyncio

if __package__:
    from .pybullet_server import PyBulletMiosServer
else:
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from coral_pipeline.mock_mios.pybullet_server import PyBulletMiosServer


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gui", action="store_true", help="open the PyBullet GUI")
    args = parser.parse_args()
    try:
        asyncio.run(PyBulletMiosServer(gui=args.gui).run_forever())
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
