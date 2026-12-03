#!/usr/bin/env python3
"""Materialize an existing lamp catalogue fault as a pipeline input JSON."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CORAL = REPO / "coral_pipeline"
KIOS = REPO / "kios-main"
for path in (CORAL, KIOS / "kios_bt_planning"):
    sys.path.insert(0, str(path))

from experiments.kios_repair.catalogue import load_catalogue, materialize

CATALOGUE = CORAL / "experiments" / "kios_repair" / "catalogue" / "lamp_phase1.json"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("scenario_id")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    scenarios = {scenario.id: scenario for scenario in load_catalogue(CATALOGUE)}
    if args.scenario_id not in scenarios:
        parser.error(
            f"unknown scenario {args.scenario_id!r}; available: {', '.join(sorted(scenarios))}"
        )
    tree, world, metadata, target = materialize(scenarios[args.scenario_id])
    payload = {
        "scenario_id": args.scenario_id,
        "behavior_tree": tree,
        "initial_world_state": world,
        "target": target,
        "catalogue_metadata": metadata,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
