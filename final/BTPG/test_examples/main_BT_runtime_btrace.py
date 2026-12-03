"""
Phase 5G — Goal-free generic BT runtime + BTRACE runner.

Loads an existing BTML tree, collects runtime tick evidence (VirtualHome when
available), runs BTRACE, and infers mission semantics without ``goal_str``,
``key_objects``, or planner configuration.

Run (BTML + existing ticks, no simulator)::

    cd BTPG/test_examples
    export BTPG_BTRACE_ADAPTER=1
    python main_BT_runtime_btrace.py \\
      --btml-path tree.btml \\
      --scenario-name arbitrary_bt_test \\
      --tick-records-json btrace_outputs/vh_runtime/tick_records.json

Run (BTML + Unity execution)::

    python main_BT_runtime_btrace.py \\
      --btml-path tree.btml \\
      --scenario-name vh_live_run \\
      --max-steps 500 \\
      --headless
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

_BTPG_ROOT = Path(__file__).resolve().parent.parent
_SCRIPT_DIR = Path(__file__).resolve().parent
_CORAL = _BTPG_ROOT.parent / "coral_pipeline"
_DEFAULT_OUT_ROOT = _SCRIPT_DIR / "btrace_outputs"

if str(_BTPG_ROOT) not in sys.path:
    sys.path.insert(0, str(_BTPG_ROOT))

os.environ.setdefault("BTPG_BTRACE_ADAPTER", "0")


def _ensure_coral() -> bool:
    if not _CORAL.is_dir():
        print("[5G] coral_pipeline not found at", _CORAL)
        return False
    cp = str(_CORAL.resolve())
    if cp not in sys.path:
        sys.path.insert(0, cp)
    return True


def _parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="Goal-free generic BT runtime + BTRACE (Phase 5G)."
    )
    p.add_argument(
        "--btml-path",
        required=True,
        type=Path,
        help="Path to existing BTML behavior tree (not planner-generated).",
    )
    p.add_argument(
        "--scenario-name",
        required=True,
        help="Scenario label; outputs go to btrace_outputs/<scenario-name>/",
    )
    p.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Override output directory (default: btrace_outputs/<scenario-name>).",
    )
    p.add_argument(
        "--max-steps",
        type=int,
        default=500,
        help="Maximum runtime env steps when executing live.",
    )
    p.add_argument(
        "--metadata-json",
        type=Path,
        default=None,
        help="Optional JSON file merged into run metadata (never required for goals).",
    )
    p.add_argument(
        "--initial-state-json",
        type=Path,
        default=None,
        help="Optional initial-state JSON (reserved for future env setup).",
    )
    p.add_argument(
        "--headless",
        action="store_true",
        help="Run VirtualHome in headless mode when executing live.",
    )
    p.add_argument(
        "--tick-records-json",
        type=Path,
        default=None,
        help="Skip live execution; analyze existing tick_records JSON.",
    )
    p.add_argument(
        "--domain",
        choices=("none", "auto", "virtualhome"),
        default="auto",
        help="Optional domain plugin enrichment (default: auto-detect VH).",
    )
    return p.parse_args(argv)


def _load_metadata(path: Optional[Path]) -> Dict[str, Any]:
    if path is None or not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return dict(data) if isinstance(data, dict) else {}


def _run_virtualhome_execution(
    btml_path: Path,
    max_steps: int,
    headless: bool,
) -> Tuple[List[Any], Any, Any, Dict[str, Any]]:
    """Execute BTML in VirtualHome; return ticks, structure_map, adapter, extra meta."""
    from btpg import BehaviorTree
    from btpg.envs.virtualhome.envs.vh_env_test import VHEnvTest
    from btpg.utils.tools import setup_environment  # noqa: F401

    VHEnvTest.headless = headless

    try:
        from btpg.envs.virtualhome.base.vh_env import _resolve_vh_simulator_path

        print("[5G] VirtualHome simulator:", _resolve_vh_simulator_path())
    except FileNotFoundError as exc:
        raise RuntimeError(
            "VirtualHome simulator not available for live execution. "
            "Use --tick-records-json to analyze existing ticks, or install the VH binary."
        ) from exc

    from btrace.integrations.btpg import (
        VirtualHomeRuntimeBTraceAdapter,
        structure_map_from_btml,
    )

    env, _cur_cond = setup_environment("VH")
    btml_abs = str(btml_path.resolve())
    structure_map = structure_map_from_btml(btml_abs, env.behavior_lib)
    runtime_adapter = VirtualHomeRuntimeBTraceAdapter()
    runtime_adapter.configure_structure_map(structure_map)
    runtime_adapter.start_runtime_run()

    bt = BehaviorTree(btml_abs, env.behavior_lib)
    agent = env.agents[0]
    agent.bind_bt(bt)
    env.reset()

    step_idx = 0
    finished = False
    while not finished and step_idx < max_steps:
        runtime_adapter.before_env_step(step_idx, env, agent, bt)
        env.time = time.time() - env.start_time
        agent_step_result = agent.step()
        env.env_step()
        env.last_step_time = env.time
        step_finished = env.task_finished()
        runtime_adapter.after_env_step(
            step_idx,
            env,
            agent,
            bt,
            step_result=step_finished,
            agent_step_result=agent_step_result,
        )
        step_idx += 1
        if step_finished:
            finished = True

    try:
        env.close()
    except Exception:
        pass

    tick_records_raw = runtime_adapter.build_tick_records()
    runtime_adapter.print_debug_summary(sample_ticks=2)
    extra = {
        "runtime_steps_executed": step_idx,
        "runtime_capture_mode": getattr(
            runtime_adapter, "runtime_capture_mode", "full_tree_snapshot"
        ),
        "runtime_final_condition_set": sorted(str(x) for x in agent.condition_set),
        "execution_backend": "virtualhome",
    }
    extra.update(runtime_adapter.aggregate_trace_cleaning_metrics())
    return tick_records_raw, structure_map, runtime_adapter, extra


def _resolve_domain_plugin(domain: str, metadata: Dict[str, Any]) -> Optional[Any]:
    if domain == "none":
        return None
    if domain == "virtualhome" or (
        domain == "auto"
        and metadata.get("execution_backend") == "virtualhome"
    ):
        try:
            from btrace.integrations.btpg.virtualhome_semantics import (
                VirtualHomeMissionSemantics,
            )

            return VirtualHomeMissionSemantics()
        except ImportError:
            return None
    return None


def main(argv: Optional[List[str]] = None) -> int:
    args = _parse_args(argv)

    if not _ensure_coral():
        return 1

    btml_path = args.btml_path.resolve()
    if not btml_path.is_file():
        print(f"[5G] BTML not found: {btml_path}")
        return 1

    out_dir = args.output_dir or (_DEFAULT_OUT_ROOT / args.scenario_name)
    out_dir = out_dir.resolve()
    metadata = _load_metadata(args.metadata_json)
    if args.initial_state_json and args.initial_state_json.is_file():
        metadata["initial_state"] = json.loads(
            args.initial_state_json.read_text(encoding="utf-8")
        )

    metadata.update(
        {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "scenario": args.scenario_name,
            "btml_path": str(btml_path),
            "inference_mode": "goal_free",
            "max_steps": args.max_steps,
            "headless": args.headless,
        }
    )

    tick_records_raw: Optional[List[Any]] = None
    structure_map: Dict[str, Any]
    runtime_adapter: Any = None

    from btrace.integrations.generic_runtime_pipeline import (
        export_generic_runtime_artifacts,
        tick_records_from_json,
    )

    if args.tick_records_json is not None:
        if not args.tick_records_json.is_file():
            print(f"[5G] tick records not found: {args.tick_records_json}")
            return 1
        tick_records = tick_records_from_json(args.tick_records_json)
        tick_records_raw = list(tick_records)
        metadata["execution_backend"] = metadata.get("execution_backend", "replay_json")
        metadata["tick_records_source"] = str(args.tick_records_json.resolve())
        from btrace.integrations.btpg import structure_map_from_btml

        try:
            from btpg.utils.tools import setup_environment

            env, _ = setup_environment("VH")
            structure_map = structure_map_from_btml(str(btml_path), env.behavior_lib)
            try:
                env.close()
            except Exception:
                pass
        except Exception as exc:
            print(f"[5G] Could not build structure_map from BTML: {exc}")
            return 1
    else:
        try:
            tick_records_raw, structure_map, runtime_adapter, extra = (
                _run_virtualhome_execution(
                    btml_path, args.max_steps, args.headless
                )
            )
            metadata.update(extra)
            tick_records = list(tick_records_raw)
        except RuntimeError as exc:
            print(f"[5G] {exc}")
            return 1

    if not tick_records:
        print("[5G] No tick records; aborting.")
        return 1

    metadata["tick_records_count"] = len(tick_records)

    from btrace.integrations import ProvenanceBTRACERunner, print_phase36_validation_summary

    openai_key = os.environ.get("OPENAI_API_KEY")
    metadata["llm_enabled"] = bool(openai_key)
    result = ProvenanceBTRACERunner(openai_api_key=openai_key).run(
        tick_records, structure_map
    )
    print_phase36_validation_summary(tick_records, structure_map, result.causal_graph)
    metadata["btrace_reported_outcome"] = result.explanation.mission_outcome

    domain_semantics = _resolve_domain_plugin(args.domain, metadata)

    summary = export_generic_runtime_artifacts(
        out_dir=out_dir,
        scenario_name=args.scenario_name,
        tick_records=tick_records,
        structure_map=structure_map,
        btrace_result=result,
        metadata=metadata,
        domain_semantics=domain_semantics,
        tick_records_raw=tick_records_raw,
    )

    inferred = summary["inferred_outcome"]
    print("\n[Phase 5G] Goal-free generic BT runtime + BTRACE")
    print(f"  scenario: {args.scenario_name}")
    print(f"  output dir: {out_dir}")
    print(f"  tick records: {len(tick_records)}")
    print(
        f"  inferred outcome: {inferred.get('inferred_outcome')} "
        f"(confidence={inferred.get('confidence')})"
    )
    print(f"  BTRACE outcome: {result.explanation.mission_outcome}")
    print(f"  goal candidates: {len(summary['generic_semantics'].get('inferred_goal_candidates') or [])}")
    print(
        f"  achievement timeline: "
        f"{len(summary['generic_semantics'].get('achievement_timeline') or [])}"
    )
    print(f"  report: {summary['paths']['runtime_aware_report_md']}")
    print(f"  pipeline index: {summary['paths']['pipeline_index_json']}")
    _paths = summary.get("paths") or {}
    if _paths.get("step5_llm_report"):
        print(f"  BTRACE LLM report: {_paths['step5_llm_report']}")
        print(
            f"  LLM written: {summary.get('index', {}).get('llm_report_written', False)}"
        )
    if _paths.get("step5_explanation"):
        print(f"  step5 explanation: {_paths['step5_explanation']}")
    if _paths.get("step7_replay_html"):
        print(f"  replay HTML: {_paths['step7_replay_html']}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
