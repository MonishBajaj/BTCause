#!/usr/bin/env python3
"""
KIOS fault suite: baseline plus derived faults, each explained by BTrace.

Counterpart of ``BTPG/test_examples/run_vh_fault_suite.py`` for KIOS JSON trees.
Faults are derived from the tree itself, so the suite works on any KIOS problem:

* ``block_action``     — force each action to fail, one run per action.
* ``remove_predicate`` — delete a fact an action established and a condition reads,
  at the tick the baseline run first established it.

Ground truth (``expected_root_cause``, fault definition) is only used to configure the
run and to score afterwards; BTrace itself sees nothing but ticks and structure.

Exit code is 0 when every run's BTrace mission outcome agrees with the KIOS execution
result, 2 otherwise.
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

from btrace.integrations.evaluation.export import (  # noqa: E402
    write_matrix_csv,
    write_matrix_json,
)
from btrace.integrations.kios import run_btrace_on_kios_trace  # noqa: E402
from btrace.integrations.kios.symbolic_runner import (  # noqa: E402
    BlockActionFault,
    KiosSymbolicRunResult,
    RemovePredicateFault,
    run_kios_skeleton,
)

_DEFAULT_FIXTURE = (
    _REPO_ROOT / "kios-main" / "experiments" / "lamp" / "iterative_record" / "0" / "result.json"
)
_OUTCOME_BY_KIOS_RESULT = {
    "success": "SUCCESS",
    "failure": "FAILURE",
    "timeout": "FAILURE",
    "invalid": "FAILURE",
    "error": "FAILURE",
}


def _action_names(structure_map: Dict[str, Any]) -> List[str]:
    return sorted(name for name, node in structure_map.items() if node.node_type == "Action")


def _shared_keys(structure_map: Dict[str, Any]) -> List[str]:
    written = {k for n in structure_map.values() for k in n.blackboard_writes or []}
    read = {k for n in structure_map.values() for k in n.blackboard_reads or []}
    return sorted(written & read)


def _first_tick_with_key(run: KiosSymbolicRunResult, key: str) -> Optional[int]:
    for record in run.tick_records:
        if key in record.blackboard_state:
            return record.tick
    return None


def _analyze(
    scenario: str,
    run: KiosSymbolicRunResult,
    out_root: Path,
    fault_type: str,
    expected_root_cause: Optional[str],
    target: str,
    *,
    skeleton: Dict[str, Any],
    world_state: Dict[str, Any],
    fault_kwargs: Optional[Dict[str, Any]] = None,
    loop_max: int = 60,
    exclude: Optional[List[str]] = None,
) -> Tuple[Dict[str, Any], bool]:
    from btrace.integrations.kios.counterfactual_executor import make_kios_replay_context

    metadata = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "scenario": scenario,
        "domain": "kios_assembly",
        "runtime": "kios_symbolic",
        "target": target,
        "kios_tree_result": {
            "result": run.result,
            "summary": run.summary,
            "final_node": run.final_node,
        },
    }
    replay_ctx = make_kios_replay_context(
        skeleton=skeleton,
        world=world_state,
        fault_kwargs=fault_kwargs or {},
        loop_max=loop_max,
        exclude_node_types=exclude,
        original_tick_records=run.tick_records,
        original_mission_outcome="FAILURE" if run.result != "success" else "SUCCESS",
        replay_structural_controls=scenario == "block_screw",
    )
    artifacts = run_btrace_on_kios_trace(
        tick_records=run.tick_records,
        structure_map=run.structure_map,
        out_dir=out_root / scenario,
        scenario_name=scenario,
        metadata=metadata,
        fault_type=fault_type,
        expected_root_cause=expected_root_cause,
        openai_api_key=None,
        write_matrix=False,
        runtime_result=run.result,
        replay_context=replay_ctx,
    )
    expected_outcome = _OUTCOME_BY_KIOS_RESULT.get(run.result, "FAILURE")
    aligned = artifacts.mission_outcome == expected_outcome

    row = dict(artifacts.baseline_row)
    row.update(
        {
            "kios_result": run.result,
            "kios_final_node": (run.final_node or {}).get("name"),
            "expected_mission_outcome": expected_outcome,
            "mission_outcome_matches_kios": aligned,
            "provenance_edge_count": artifacts.provenance_edge_count,
            "structure_map_coverage": artifacts.structure_map_coverage,
            "artifacts_dir": str(artifacts.out_dir),
        }
    )
    return row, aligned


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fixture", default=str(_DEFAULT_FIXTURE), help="KIOS result.json")
    parser.add_argument("--out-dir", help="default coral_pipeline/btrace_outputs/kios/fault_suite")
    parser.add_argument("--loop-max", type=int, default=60)
    parser.add_argument("--max-block-actions", type=int, default=5)
    parser.add_argument("--max-remove-predicates", type=int, default=3)
    parser.add_argument(
        "--exclude-targets",
        action="store_true",
        help="drop target: nodes from the trace so root-cause selection favours the broken step",
    )
    args = parser.parse_args(argv)
    exclude = ["target"] if args.exclude_targets else None

    fixture = json.loads(Path(args.fixture).read_text(encoding="utf-8"))
    skeleton = fixture["behavior_tree"]
    world_state = fixture["problem"]["initial_world_state"]
    target = str(fixture["problem"].get("target", "unspecified"))
    out_root = Path(args.out_dir) if args.out_dir else _CORAL_ROOT / "btrace_outputs" / "kios" / "fault_suite"
    out_root.mkdir(parents=True, exist_ok=True)

    rows: List[Dict[str, Any]] = []
    misaligned: List[str] = []

    common = {
        "skeleton": skeleton,
        "world_state": world_state,
        "loop_max": args.loop_max,
        "exclude": exclude,
    }
    baseline = run_kios_skeleton(
        skeleton, world_state, loop_max=args.loop_max, exclude_node_types=exclude
    )
    row, aligned = _analyze(
        "baseline", baseline, out_root, "none", None, target, fault_kwargs={}, **common
    )
    rows.append(row)
    if not aligned:
        misaligned.append("baseline")

    for action_name in _action_names(baseline.structure_map)[: args.max_block_actions]:
        scenario = "block_" + action_name.split(":", 1)[-1].strip().split("(")[0]
        faults = {"block_actions": [BlockActionFault(action_name)]}
        run = run_kios_skeleton(
            skeleton,
            world_state,
            loop_max=args.loop_max,
            exclude_node_types=exclude,
            **faults,
        )
        row, aligned = _analyze(
            scenario,
            run,
            out_root,
            "block_action",
            action_name,
            target,
            fault_kwargs=faults,
            **common,
        )
        rows.append(row)
        if not aligned:
            misaligned.append(scenario)

    for key in _shared_keys(baseline.structure_map)[: args.max_remove_predicates]:
        at_tick = _first_tick_with_key(baseline, key)
        if at_tick is None:
            continue
        scenario = "remove_" + key.split("(")[0] + f"_t{at_tick}"
        faults = {"remove_predicates": [RemovePredicateFault(key=key, at_tick=at_tick)]}
        run = run_kios_skeleton(
            skeleton,
            world_state,
            loop_max=args.loop_max,
            exclude_node_types=exclude,
            **faults,
        )
        row, aligned = _analyze(
            scenario,
            run,
            out_root,
            "remove_predicate",
            None,
            target,
            fault_kwargs=faults,
            **common,
        )
        row["removed_predicate"] = key
        row["removed_at_tick"] = at_tick
        rows.append(row)
        if not aligned:
            misaligned.append(scenario)

    write_matrix_json(rows, out_root / "fault_suite_matrix.json")
    write_matrix_csv(rows, out_root / "fault_suite_matrix.csv")

    root_cause_hits = sum(1 for r in rows if r.get("root_cause_match") is True)
    scored = sum(1 for r in rows if r.get("expected_root_cause"))
    summary = {
        "fixture": str(Path(args.fixture).resolve()),
        "target": target,
        "runs": len(rows),
        "outcome_alignment_failures": misaligned,
        "root_cause_matches": f"{root_cause_hits}/{scored}",
        "output_dir": str(out_root.resolve()),
    }
    (out_root / "fault_suite_summary.json").write_text(
        json.dumps(summary, indent=2, default=str), encoding="utf-8"
    )

    header = f"{'scenario':<34}{'kios':<10}{'btrace':<10}{'edges':<7}{'prov':<6}{'root_cause'}"
    print(header)
    print("-" * len(header))
    for row in rows:
        print(
            f"{str(row['scenario_name']):<34}"
            f"{str(row['kios_result']):<10}"
            f"{str(row['mission_outcome']):<10}"
            f"{str(row.get('causal_edge_count')):<7}"
            f"{str(row.get('provenance_edge_count')):<6}"
            f"{row.get('root_cause')}"
        )
    print()
    print(f"runs: {len(rows)}  outcome mismatches: {len(misaligned)}  "
          f"root-cause matches: {root_cause_hits}/{scored}")
    print(f"matrix: {out_root / 'fault_suite_matrix.json'}")
    return 2 if misaligned else 0


if __name__ == "__main__":
    raise SystemExit(main())
