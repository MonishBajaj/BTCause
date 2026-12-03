"""Round-trip validator for BTML -> ControlBT symbolic execution.

For each configured VH goal:
1) plan normally to get in-memory planner ControlBT + execution result
2) serialize to BTML
3) reconstruct ControlBT from BTML
4) execute reconstructed tree on the same goal and initial state
5) compare traces/outcomes
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Tuple

_BTPG_ROOT = Path(__file__).resolve().parent.parent
if str(_BTPG_ROOT) not in sys.path:
    sys.path.insert(0, str(_BTPG_ROOT))

from btpg.algos.bt_planning.bt_planner_interface import BTPlannerInterface
from btpg.algos.bt_planning.btml_controlbt_loader import (
    build_execution_context_from_btml,
)
from btpg.algos.llm_client.tools import goal_transfer_str
from btpg.utils.tools import setup_environment


@dataclass
class ExecutionSummary:
    error: bool
    final_state: List[str]
    action_steps: int
    cost: float
    action_trace: List[str]
    tick_time: int


def _normalize_exec_result(raw: Tuple[Any, Any, Any, Any, Any, Any]) -> ExecutionSummary:
    error, final_state, action_steps, cost, action_trace, tick_time = raw
    return ExecutionSummary(
        error=bool(error),
        final_state=sorted(str(x) for x in final_state),
        action_steps=int(action_steps),
        cost=float(cost),
        action_trace=[str(x) for x in action_trace],
        tick_time=int(tick_time),
    )


def _plan_and_run(
    *,
    behavior_lib,
    cur_cond_set,
    goal_str: str,
    key_objects: List[str],
) -> Dict[str, Any]:
    planner = BTPlannerInterface(
        behavior_lib,
        cur_cond_set=cur_cond_set,
        priority_act_ls=[],
        key_predicates=[],
        key_objects=key_objects,
        selected_algorithm="hbtp",
        mode="small-objs",
        time_limit=60,
        heuristic_choice=0,
        output_just_best=True,
        use_priority_act=[],
    )
    goal_set = goal_transfer_str(goal_str)
    planner.process(goal_set)
    btml_string, _, _ = planner.post_process()
    original = planner.execute_bt(goal_set[0], set(cur_cond_set), verbose=False)
    return {
        "planner": planner,
        "goal_set": goal_set,
        "btml_string": btml_string,
        "original": _normalize_exec_result(original),
    }


def _compare(a: ExecutionSummary, b: ExecutionSummary) -> Dict[str, Any]:
    return {
        "match": a == b,
        "error_match": a.error == b.error,
        "final_state_match": a.final_state == b.final_state,
        "action_steps_match": a.action_steps == b.action_steps,
        "cost_match": a.cost == b.cost,
        "action_trace_match": a.action_trace == b.action_trace,
        "tick_time_match": a.tick_time == b.tick_time,
    }


def run_validation() -> Dict[str, Any]:
    scene = "VH"
    from btpg.envs.virtualhome.envs.vh_env_test import VHEnvTest as _VHEnvTest

    _VHEnvTest.headless = True
    env, cur_cond_set = setup_environment(scene)
    goals = [
        {
            "goal_str": "IsSwitchedOn_tv & IsSwitchedOn_computer & IsIn_cutlets_microwave & IsClose_microwave ",
            "key_objects": ["tv", "computer", "cutlets", "microwave"],
        },
        {
            "goal_str": "IsSwitchedOn_computer & IsIn_cutlets_microwave",
            "key_objects": ["computer", "cutlets", "microwave"],
        },
        {
            "goal_str": "IsIn_condimentshaker_kitchencabinet & IsClose_kitchencabinet & IsOn_book_desk",
            "key_objects": ["condimentshaker", "kitchencabinet", "book", "desk"],
        },
    ]

    out_dir = Path(__file__).resolve().parent / "btrace_outputs" / "vh" / "roundtrip_controlbt"
    out_dir.mkdir(parents=True, exist_ok=True)

    runs: List[Dict[str, Any]] = []
    for i, spec in enumerate(goals):
        planned = _plan_and_run(
            behavior_lib=env.behavior_lib,
            cur_cond_set=set(cur_cond_set),
            goal_str=spec["goal_str"],
            key_objects=spec["key_objects"],
        )

        btml_path = out_dir / f"roundtrip_goal_{i + 1}.btml"
        btml_path.write_text(planned["btml_string"], encoding="utf-8")

        loaded_ctx = build_execution_context_from_btml(
            btml_path=str(btml_path),
            behavior_lib=env.behavior_lib,
            cur_cond_set=set(cur_cond_set),
            key_objects=spec["key_objects"],
            selected_algorithm="hbtp",
            mode="small-objs",
        )
        loaded_raw = loaded_ctx.planner.execute_bt(
            planned["goal_set"][0],
            set(cur_cond_set),
            verbose=False,
        )
        loaded = _normalize_exec_result(loaded_raw)
        cmp = _compare(planned["original"], loaded)

        runs.append(
            {
                "goal_index": i + 1,
                "goal_str": spec["goal_str"],
                "key_objects": spec["key_objects"],
                "btml_path": str(btml_path),
                "comparison": cmp,
                "original": asdict(planned["original"]),
                "loaded": asdict(loaded),
            }
        )

    return {
        "scene": scene,
        "total_goals": len(goals),
        "all_match": all(r["comparison"]["match"] for r in runs),
        "runs": runs,
    }


if __name__ == "__main__":
    report = run_validation()
    out_file = (
        Path(__file__).resolve().parent
        / "btrace_outputs"
        / "vh"
        / "roundtrip_controlbt"
        / "roundtrip_report.json"
    )
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"\nreport_path: {out_file}")
