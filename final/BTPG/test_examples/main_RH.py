import json
import os
import sys
import time
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Repo root (parent of test_examples/) so `import btpg` works without PYTHONPATH / pip install.
_BTPG_ROOT = Path(__file__).resolve().parent.parent
_root = str(_BTPG_ROOT)
if _root not in sys.path:
    sys.path.insert(0, _root)

import btpg
from btpg.algos.llm_client.tools import goal_transfer_str
from btpg.algos.bt_planning.bt_planner_interface import BTPlannerInterface
from btpg.utils.tools import *
from btpg.utils.goal_generator.rh_gen import RobotHowGoalGen

# Phase 2.5 (BTrace prep): symbolic cost_tick logging in BTPlannerInterface.execute_bt
os.environ.setdefault("BTPG_SYMBOLIC_TRACE", "1")
# Graphviz/dot optional — keep draw off unless explicitly enabled
os.environ.setdefault("BTPG_ENABLE_BT_DRAW", "0")
# Phase 3: set BTPG_BTRACE_ADAPTER=1 to collect TickRecords + optional BTRACERunner smoke (needs coral_pipeline on sys.path)
os.environ.setdefault("BTPG_BTRACE_ADAPTER", "0")

_btrace_adapter = None


def _to_jsonable(value: Any) -> Any:
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, dict):
        return {str(k): _to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_to_jsonable(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


max_goal_num=5
diffcult_type= "single" #"single"  #"mix" "multi"
scene = "RH" # VH OG RW

# ===================== VirtualHome ========================
goal_gen = RobotHowGoalGen()
goal_ls = goal_gen.random_generate_goals(max_goal_num ,diffcult_type=diffcult_type)
for goal in goal_ls:
    print(goal)

env, cur_cond_set = setup_environment(scene)

# goal_str ='On_Coffee_Table3 & Active_AC'
# goal_str ='RobotNear_WaterStation'
# goal_str ='IsClean_Floor & On_Water_WaterStation'
# goal_str ='Low_ACTemperature & On_Water_WaterStation'
goal_str ='IsIn_apple_fridge'
print("goal_str:", goal_str)

algo = BTPlannerInterface(env.behavior_lib, cur_cond_set=cur_cond_set,
                      priority_act_ls=[], key_predicates=[],
                      key_objects=[],
                      selected_algorithm="hbtp", mode="big",
                      time_limit=15,
                      heuristic_choice=0,output_just_best=True)

goal_set = goal_transfer_str(goal_str)

start_time = time.time()
algo.process(goal_set)
end_time = time.time()
planning_time_total = end_time - start_time

time_limit_exceeded = algo.algo.time_limit_exceeded

ptml_string, cost, expanded_num = algo.post_process()

file_name = "tree"
file_path = f'./{file_name}.btml'

if os.environ.get("BTPG_BTRACE_ADAPTER", "0") == "1":
    _coral = _BTPG_ROOT.parent / "coral_pipeline"
    if _coral.is_dir():
        _cp = str(_coral.resolve())
        if _cp not in sys.path:
            sys.path.insert(0, _cp)
        from btrace.integrations.btpg import BTPGSymbolicTickAdapter, structure_map_from_btml

        _btrace_adapter = BTPGSymbolicTickAdapter()
        # Phase 3.5: write BTML + structure_map before symbolic run so NodeEvent names align.
        with open(file_path, "w") as file:
            file.write(ptml_string)
        try:
            _btml_abs = str(Path(file_path).resolve())
            _btrace_adapter.configure_structure_map(
                structure_map_from_btml(_btml_abs, env.behavior_lib)
            )
        except Exception as _cfg_e:
            print("[BTPG] configure_structure_map skipped:", _cfg_e)

error, state, act_num, current_cost, record_act_ls,ticks = algo.execute_bt(
    goal_set[0],
    cur_cond_set,
    verbose=_btrace_adapter is None,
    symbolic_execute_hook=_btrace_adapter,
)

print(f"\x1b[32m Goal:{goal_str} \n Executed {act_num} action steps\x1b[0m",
      "\x1b[31mERROR\x1b[0m" if error else "",
      "\x1b[31mTIMEOUT\x1b[0m" if time_limit_exceeded else "")
print("current_cost:", current_cost, "expanded_num:", expanded_num, "planning_time_total:", planning_time_total)


# visualization (BTML already written when BTPG_BTRACE_ADAPTER=1)
if _btrace_adapter is None:
    with open(file_path, 'w') as file:
        file.write(ptml_string)
# read and execute
from btpg import BehaviorTree
bt = BehaviorTree(file_name + ".btml", env.behavior_lib)
bt.print()
# Optional graphviz render — disabled by default on restricted machines (BTPG_ENABLE_BT_DRAW=1 to enable)
if os.environ.get("BTPG_ENABLE_BT_DRAW", "0") == "1":
    bt.draw()
else:
    print("[BTPG] bt.draw() skipped (export BTPG_ENABLE_BT_DRAW=1 if graphviz `dot` is installed).")

if _btrace_adapter is not None:
    _btrace_adapter.print_debug_summary(sample_ticks=2)
    try:
        from btrace.integrations import (
            ProvenanceBTRACERunner,
            print_phase36_validation_summary,
        )
        from btrace.step5_explanation.explainer import PipelineContextBuilder
        from btrace.step7_visualizer import build_replay_payload, write_replay_html, write_replay_json

        _btml_abs = str(Path(file_path).resolve())
        _smap = structure_map_from_btml(_btml_abs, env.behavior_lib)
        _openai_key = os.environ.get("OPENAI_API_KEY")
        _result = ProvenanceBTRACERunner(openai_api_key=_openai_key).run(
            _btrace_adapter.tick_records, _smap
        )
        print_phase36_validation_summary(
            _btrace_adapter.tick_records, _smap, _result.causal_graph
        )
        print("[BTPG] ProvenanceBTRACERunner.run() completed (BTPG_BTRACE_ADAPTER=1).")

        _out_dir = Path(__file__).resolve().parent / "btrace_outputs"
        _out_dir.mkdir(parents=True, exist_ok=True)
        _prefix = "btpg_rh"
        _metadata = {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "scenario": "btpg_robothow_symbolic",
            "goal_str": goal_str,
            "btml_path": _btml_abs,
            "tick_records_count": len(_result.tick_records),
            "llm_enabled": bool(_openai_key),
        }
        _tick_records = _result.tick_records
        _patterns = _result.patterns
        _changepoints = _result.changepoints
        _causal_graph = _result.causal_graph
        _causality_results = _result.causality_results
        _chain_ordering = _result.chain_ordering
        _explanation = _result.explanation
        _llm_report = _result.llm_report
        _merit = _result.merit

        _pipeline_context = PipelineContextBuilder().build_context(
            mission_explanation=_explanation,
            tick_records=_tick_records,
            patterns=_patterns,
            changepoints=_changepoints,
            dataflow_result=None,
            causal_graph_result=_causal_graph,
            causality_results=_causality_results,
            chain_ordering=_chain_ordering,
        )

        _outputs = {
            "step0_metadata": _out_dir / f"{_prefix}_step0_metadata.json",
            "step1_tick_capture": _out_dir / f"{_prefix}_step1_tick_capture.json",
            "step2_temporal_analysis": _out_dir / f"{_prefix}_step2_temporal_analysis.json",
            "step3_causal_graph": _out_dir / f"{_prefix}_step3_causal_graph.json",
            "step4_causality_testing": _out_dir / f"{_prefix}_step4_causality_testing.json",
            "step5_explanation": _out_dir / f"{_prefix}_step5_explanation.json",
            "step5_llm_report": _out_dir / f"{_prefix}_step5_llm_report.md",
            "step6_merit": _out_dir / f"{_prefix}_step6_merit.json",
            "step7_replay_json": _out_dir / f"{_prefix}_step7_replay.json",
            "step7_replay_html": _out_dir / f"{_prefix}_step7_replay.html",
            "pipeline_index": _out_dir / f"{_prefix}_pipeline_index.json",
        }

        _step1 = {
            "metadata": _metadata,
            "tick_records_count": len(_tick_records),
            "tick_records": _to_jsonable(_tick_records),
            "structure_map": _to_jsonable(_smap),
        }
        _step2 = {
            "metadata": _metadata,
            "patterns": _to_jsonable(_patterns),
            "changepoints": _to_jsonable(_changepoints),
        }
        _step3 = {
            "metadata": _metadata,
            "failure_nodes": _to_jsonable(_causal_graph.failure_nodes),
            "graph_nodes": list(_causal_graph.graph.nodes()) if _causal_graph.graph is not None else [],
            "graph_edges": list(_causal_graph.graph.edges()) if _causal_graph.graph is not None else [],
            "edge_evidence": _to_jsonable(_causal_graph.edge_evidence),
        }
        _step4 = {
            "metadata": _metadata,
            "causality_results": _to_jsonable(_causality_results),
            "chain_ordering": _to_jsonable(_chain_ordering),
        }
        _step5 = {
            "metadata": _metadata,
            "explanation": _to_jsonable(_explanation),
            "pipeline_context": _to_jsonable(_pipeline_context),
            "llm_report": _llm_report,
        }
        _step6 = {"metadata": _metadata, "merit": _to_jsonable(_merit)}

        _step7_payload = build_replay_payload(
            tick_records=_tick_records,
            structure_map=_smap,
            explanation=_explanation,
            causality_results=_causality_results,
            chain_ordering=_chain_ordering,
            merit=_merit,
            metadata=_metadata,
        )
        _step7_payload["mission_outcome"] = _explanation.mission_outcome
        _step7_payload["changepoints"] = _to_jsonable(_changepoints)

        _step5_root = None
        if _explanation.root_cause and isinstance(_explanation.root_cause, dict):
            _step5_root = _explanation.root_cause.get("node_name")

        _outputs["step0_metadata"].write_text(
            json.dumps(_metadata, indent=2, default=str), encoding="utf-8"
        )
        _outputs["step1_tick_capture"].write_text(
            json.dumps(_step1, indent=2, default=str), encoding="utf-8"
        )
        _outputs["step2_temporal_analysis"].write_text(
            json.dumps(_step2, indent=2, default=str), encoding="utf-8"
        )
        _outputs["step3_causal_graph"].write_text(
            json.dumps(_step3, indent=2, default=str), encoding="utf-8"
        )
        _outputs["step4_causality_testing"].write_text(
            json.dumps(_step4, indent=2, default=str), encoding="utf-8"
        )
        _outputs["step5_explanation"].write_text(
            json.dumps(_step5, indent=2, default=str), encoding="utf-8"
        )
        if _llm_report:
            _outputs["step5_llm_report"].write_text(_llm_report, encoding="utf-8")
        _outputs["step6_merit"].write_text(
            json.dumps(_step6, indent=2, default=str), encoding="utf-8"
        )
        write_replay_json(_step7_payload, _outputs["step7_replay_json"])
        write_replay_html(
            _step7_payload,
            _outputs["step7_replay_html"],
            title="BTrace BTPG RobotHow symbolic replay",
        )

        _hp_extended_roots = []
        for r in _causality_results:
            rr = getattr(r, "root_cause_result", None)
            if not rr:
                continue
            if getattr(rr, "is_concurrent", False):
                c = getattr(rr, "concurrent_root_cause", None)
                names = getattr(c, "node_names", []) if c else []
                _hp_extended_roots.extend(names)
            else:
                rc = getattr(rr, "root_cause", None)
                if rc:
                    _hp_extended_roots.append(rc)
        _hp_extended_roots = sorted(set(_hp_extended_roots))

        _index_payload = {
            "metadata": _metadata,
            "outputs": {k: str(v.resolve()) for k, v in _outputs.items()},
            "summary": {
                "tick_records_count": len(_tick_records),
                "patterns_count": len(_patterns),
                "changepoints_count": len(_changepoints),
                "failure_nodes_count": len(_causal_graph.failure_nodes),
                "graph_edges_count": len(list(_causal_graph.graph.edges()))
                if _causal_graph.graph is not None
                else 0,
                "causality_results_count": len(_causality_results),
                "confirmed_causes_count": sum(1 for r in _causality_results if r.is_actual_cause),
                "mission_outcome": _explanation.mission_outcome,
                "step5_root_cause": _explanation.root_cause,
                "step5_reported_root": _step5_root,
                "extended_hp_root_candidates": _hp_extended_roots,
                "merit_composite": _merit.composite,
            },
        }
        _outputs["pipeline_index"].write_text(
            json.dumps(_index_payload, indent=2, default=str), encoding="utf-8"
        )

        from btrace.integrations.evaluation.baseline_matrix import build_baseline_row
        from btrace.integrations.evaluation.export import write_matrix_csv, write_matrix_json

        _baseline_row = build_baseline_row(
            "rh_symbolic_default",
            "none",
            _tick_records,
            _smap,
            _result,
            expected_root_cause=None,
            metadata=dict(_metadata) if isinstance(_metadata, dict) else None,
        )
        _bm_json = _out_dir / "btpg_rh_baseline_matrix.json"
        _bm_csv = _out_dir / "btpg_rh_baseline_matrix.csv"
        write_matrix_json([_baseline_row], _bm_json)
        write_matrix_csv([_baseline_row], _bm_csv)
        print("[Phase4A] baseline row written:")
        print(f"  mission_outcome: {_baseline_row.get('mission_outcome')}")
        print(f"  tick_count: {_baseline_row.get('tick_count')}")
        print(f"  causal_edge_count: {_baseline_row.get('causal_edge_count')}")
        print(f"  provenance_edge_count: {_baseline_row.get('provenance_edge_count')}")
        print(f"  changepoint_count: {_baseline_row.get('changepoint_count')}")
        print(f"  MERIT: {_baseline_row.get('merit_score')}")
        print(f"  root_cause: {_baseline_row.get('root_cause')}")
        print(f"  matrix JSON: {_bm_json.resolve()}")
        print(f"  matrix CSV: {_bm_csv.resolve()}")

        print("[BTPG] BTrace pipeline artifacts written to:", _out_dir.resolve())
        print(f"  Step1 ticks: {len(_tick_records)}")
        print(
            f"  Step2 patterns/changepoints: {len(_patterns)}/{len(_changepoints)}"
        )
        print(
            "  Step3 failure_nodes/edges: "
            f"{len(_causal_graph.failure_nodes)}/"
            f"{len(list(_causal_graph.graph.edges())) if _causal_graph.graph is not None else 0}"
        )
        print(
            "  Step4 causality results/confirmed: "
            f"{len(_causality_results)}/"
            f"{sum(1 for r in _causality_results if r.is_actual_cause)}"
        )
        print(f"  Step5 mission/root: {_explanation.mission_outcome} / {_step5_root}")
        print(
            "  Step5 LLM report: "
            f"{'generated' if _llm_report else 'skipped (set OPENAI_API_KEY to enable)'}"
        )
        print(f"  Step6 MERIT composite: {_merit.composite:.4f}")
        print(f"  Step7 replay: {_outputs['step7_replay_html']} (+ sibling _structure.html)")
    except Exception as _e:
        print("[BTPG] BTrace adapter follow-up skipped:", _e)

# --- BTrace integration surface (symbolic path) ---
# execute_bt() uses planner tree self.algo.bt (ControlBT in btpg/algos/base/behaviour_tree.py):
#   - cost_tick() / state_transition() loop → best hook for TickRecord-style time series.
# py_trees BehaviourTree `bt` above is loaded from BTML for inspection; RH path does not tick() it.
# For BTrace: either (A) wrap BTPlannerInterface.execute_bt cost_tick calls, or (B) after bind+tick
#   in sim paths, instrument py_trees post-tick traversal. structure_map: from BTML→py_trees root via
#   build_structure_map once a coral_pipeline logger classifies nodes compatible with BTrace.

# Simulate execution in a simulated scenario.
# goal_str = 'IsIn_milk_fridge & IsClose_fridge'
# goal_str = 'IsOn_bananas_kitchentable'
goal = goal_transfer_str(goal_str)[0]
print(f"goal: {goal}") # {'IsIn(milk,fridge)', 'IsClose(fridge)'}



if scene in ["VH","RW"]:
    env.agents[0].bind_bt(bt)
    env.reset()
    time.sleep(5)
    is_finished = False
    while not is_finished:
        is_finished = env.step()
        if goal <= env.agents[0].condition_set:
            is_finished=True
    env.close()
else:
    # RobotHow: symbolic rollout already ran in execute_bt above (with optional BTrace hook).
    pass
