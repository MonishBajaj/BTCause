#!/usr/bin/env python3
"""
Run a KIOS behavior tree symbolically and explain the run with BTrace.

This is the KIOS counterpart of ``BTPG/test_examples/main_RH.py``: plan/load a tree,
execute it, capture tick records, run the provenance-aware BTrace pipeline, and write
step0–step7 artifacts plus an evaluation matrix row.

Examples
--------
    python coral_pipeline/run_kios_btrace.py \
        --fixture kios-main/experiments/lamp/iterative_record/0/result.json

    python coral_pipeline/run_kios_btrace.py \
        --fixture kios-main/experiments/lamp/iterative_record/0/result.json \
        --block-action screw --expected-root-cause "action: screw(lampbulb, lampbase, clampgripper, left_hand)"

Fault options configure the *run* only.  BTrace never receives them; they are written
into artifact metadata after the pipeline finishes, matching the BTPG fault suite rule.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_CORAL_ROOT = Path(__file__).resolve().parent
_REPO_ROOT = _CORAL_ROOT.parent
if str(_CORAL_ROOT) not in sys.path:
    sys.path.insert(0, str(_CORAL_ROOT))

_KIOS_PACKAGE = _REPO_ROOT / "kios-main" / "kios_bt_planning"
if _KIOS_PACKAGE.is_dir() and str(_KIOS_PACKAGE) not in sys.path:
    sys.path.insert(0, str(_KIOS_PACKAGE))
os.environ.setdefault("KIOS_DATA_DIR", str(_REPO_ROOT / "kios-main" / "data"))

from btrace.integrations.kios import (  # noqa: E402
    goal_predicates_from_skeleton,
    run_btrace_on_kios_trace,
)
from btrace.integrations.kios.symbolic_runner import (  # noqa: E402
    BlockActionFault,
    RemovePredicateFault,
    run_kios_skeleton,
)

_OUTCOME_BY_KIOS_RESULT = {
    "success": "SUCCESS",
    "failure": "FAILURE",
    "timeout": "FAILURE",
    "invalid": "FAILURE",
    "error": "FAILURE",
}


def _load_inputs(args: argparse.Namespace) -> Tuple[Dict[str, Any], Dict[str, Any], str]:
    if args.fixture:
        fixture = json.loads(Path(args.fixture).read_text(encoding="utf-8"))
        skeleton = fixture["behavior_tree"]
        problem = fixture.get("problem") or {}
        world_state = problem.get("initial_world_state")
        if world_state is None:
            raise SystemExit("fixture has no problem.initial_world_state; pass --world")
        target = str(problem.get("target", "")) or "unspecified"
        return skeleton, world_state, target
    if not (args.skeleton and args.world):
        raise SystemExit("provide --fixture, or both --skeleton and --world")
    skeleton = json.loads(Path(args.skeleton).read_text(encoding="utf-8"))
    if "behavior_tree" in skeleton:
        skeleton = skeleton["behavior_tree"]
    world_state = json.loads(Path(args.world).read_text(encoding="utf-8"))
    return skeleton, world_state, args.target or "unspecified"


def _parse_remove_predicates(values: List[str]) -> List[RemovePredicateFault]:
    faults: List[RemovePredicateFault] = []
    for raw in values or []:
        if "@" not in raw:
            raise SystemExit(f"--remove-predicate expects KEY@TICK, got {raw!r}")
        key, _, tick = raw.rpartition("@")
        faults.append(RemovePredicateFault(key=key.strip(), at_tick=int(tick)))
    return faults


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fixture", help="KIOS result.json with behavior_tree + problem")
    parser.add_argument("--skeleton", help="KIOS behavior tree skeleton JSON")
    parser.add_argument("--world", help="KIOS world_state JSON")
    parser.add_argument("--target", help="goal description when not using --fixture")
    parser.add_argument("--scenario", help="scenario name for artifacts (default derived)")
    parser.add_argument("--out-dir", help="output directory (default coral_pipeline/btrace_outputs/kios/<scenario>)")
    parser.add_argument("--loop-max", type=int, default=100, help="max ticks (default 100)")
    parser.add_argument(
        "--include-composites",
        action="store_true",
        help="deprecated: composites are included by default",
    )
    parser.add_argument(
        "--leaves-only-structure-map",
        action="store_true",
        help="legacy leaves-only structure map (default includes composites)",
    )
    parser.add_argument(
        "--exclude-targets",
        action="store_true",
        help="drop target: nodes from the trace so root-cause selection favours the broken step",
    )
    parser.add_argument("--block-action", action="append", default=[], help="force an action to fail")
    parser.add_argument(
        "--remove-predicate",
        action="append",
        default=[],
        help="delete a world fact after a tick, as KEY@TICK",
    )
    parser.add_argument("--expected-root-cause", help="evaluation ground truth (scored after BTrace)")
    parser.add_argument("--no-llm", action="store_true", help="ignore OPENAI_API_KEY")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    skeleton, world_state, target = _load_inputs(args)

    block_actions = [BlockActionFault(action=a) for a in args.block_action]
    remove_predicates = _parse_remove_predicates(args.remove_predicate)
    fault_type = "none"
    if block_actions and remove_predicates:
        fault_type = "block_action+remove_predicate"
    elif block_actions:
        fault_type = "block_action"
    elif remove_predicates:
        fault_type = "remove_predicate"

    scenario = args.scenario or f"kios_symbolic_{fault_type}"
    out_dir = Path(args.out_dir) if args.out_dir else _CORAL_ROOT / "btrace_outputs" / "kios" / scenario

    run = run_kios_skeleton(
        skeleton,
        world_state,
        loop_max=args.loop_max,
        block_actions=block_actions,
        remove_predicates=remove_predicates,
        include_composites_in_structure_map=not args.leaves_only_structure_map,
        exclude_node_types=["target"] if args.exclude_targets else None,
    )

    print(f"[kios] execution result : {run.result}")
    print(f"[kios] ticks captured   : {run.tick_count}")
    print(f"[kios] final node       : {(run.final_node or {}).get('name')}")

    metadata: Dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "scenario": scenario,
        "domain": "kios_assembly",
        "runtime": "kios_symbolic",
        "target": target,
        "goal_predicates": goal_predicates_from_skeleton(skeleton),
        "loop_max": args.loop_max,
        "kios_tree_result": {
            "result": run.result,
            "summary": run.summary,
            "final_node": run.final_node,
        },
    }

    openai_key = None if args.no_llm else os.environ.get("OPENAI_API_KEY")
    artifacts = run_btrace_on_kios_trace(
        tick_records=run.tick_records,
        structure_map=run.structure_map,
        out_dir=out_dir,
        scenario_name=scenario,
        metadata=metadata,
        fault_type=fault_type,
        expected_root_cause=args.expected_root_cause,
        openai_api_key=openai_key,
    )

    # Ground truth is stamped only after BTrace has finished its analysis.
    expected_outcome = _OUTCOME_BY_KIOS_RESULT.get(run.result, "FAILURE")
    outcome_matches = artifacts.mission_outcome == expected_outcome
    stamp = {
        "fault_type": fault_type,
        "block_actions": [f.action for f in block_actions],
        "remove_predicates": [{"key": f.key, "at_tick": f.at_tick} for f in remove_predicates],
        "fault_applied": run.fault_applied,
        "expected_root_cause": args.expected_root_cause,
        "kios_result": run.result,
        "expected_mission_outcome": expected_outcome,
        "mission_outcome_matches_kios": outcome_matches,
    }
    step0 = artifacts.paths.get("step0_metadata")
    if step0 is not None:
        payload = json.loads(Path(step0).read_text(encoding="utf-8"))
        payload["kios_fault_ground_truth"] = stamp
        Path(step0).write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")

    print()
    for line in artifacts.summary_lines():
        print(f"[btrace] {line}")
    print(f"[check] KIOS {run.result} vs BTrace {artifacts.mission_outcome}: "
          f"{'aligned' if outcome_matches else 'MISMATCH'}")
    return 0 if outcome_matches else 2


if __name__ == "__main__":
    raise SystemExit(main())
