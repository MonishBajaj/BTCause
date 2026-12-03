"""
Symbolic VirtualHome + BTRACE entry point.

Observes BTPG ``execute_bt()`` only (no Unity/env.step instrumentation).
Mirrors ``main_RH.py`` BTRACE wiring; VH planning setup aligned with ``main_VH.py``.

Run with::
    export BTPG_BTRACE_ADAPTER=1
    python main_VH_btrace.py

The script prompts for ``goal_str`` interactively (underscore predicate form).
Non-interactive override::

    export BTPG_GOAL_STR='IsSwitchedOn_tv & IsClose_microwave'
    # optional; otherwise objects are derived from the goal
    export BTPG_KEY_OBJECTS='tv,microwave'

Optional Phase 4B fault injection::

    export BTPG_BTRACE_FAULT_CONFIG=fault_configs/vh_block_open_microwave.json
    python main_VH_btrace.py

Optional BT registry (opt-in; default off = unchanged planning path)::

    export BTPG_USE_BT_REGISTRY=1
    # optional override; default: btrace_outputs/vh/bt_registry/
    export BTPG_BT_REGISTRY_DIR=btrace_outputs/vh/bt_registry
    python main_VH_btrace.py

Fault runs skip overwriting ``btpg_vh_baseline_matrix.*``; compare against a prior baseline run.

Optional: ``OPENAI_API_KEY`` for LLM report; ``BTPG_ENABLE_BT_DRAW=1`` for graphviz.

For symbolic-only runs (no ``VirtualHome.exe``), this script sets ``VHEnvTest.headless``
from the ``headless`` flag before ``setup_environment("VH")`` so the Unity process is
not started. Set ``headless=False`` only when you intend to run the optional ``bind_bt`` /
``env.step()`` loop (BTRACE still uses ``execute_bt`` traces only).
"""
import json
import os
import re
import sys
import time
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Tuple

_BTPG_ROOT = Path(__file__).resolve().parent.parent
_SCRIPT_DIR = Path(__file__).resolve().parent
_root = str(_BTPG_ROOT)
if _root not in sys.path:
    sys.path.insert(0, _root)

import btpg  # noqa: E402
from btpg.algos.llm_client.tools import goal_transfer_str  # noqa: E402
from btpg.algos.bt_planning.bt_planner_interface import BTPlannerInterface  # noqa: E402
from btpg.utils.tools import *  # noqa: E402,F403
from btpg.utils.goal_generator.vh_gen import VirtualHomeGoalGen  # noqa: E402

os.environ.setdefault("BTPG_SYMBOLIC_TRACE", "1")
os.environ.setdefault("BTPG_ENABLE_BT_DRAW", "0")
os.environ.setdefault("BTPG_BTRACE_ADAPTER", "0")

_btrace_adapter = None
structure_map_from_btml = None  # set when coral_pipeline + adapter load
_fault_cfg = None
_fault_hook = None
_fault_application_report = None
_registry_source = None  # "planned_fresh" | "registry_hit" when registry enabled
_registry_bt_id = None
_use_bt_registry = os.environ.get("BTPG_USE_BT_REGISTRY", "0") == "1"

# Underscore form required by goal_transfer_str when combining with & / |.
# Examples: IsSwitchedOn_tv , IsIn_cutlets_microwave , IsOn_book_desk
_GOAL_LITERAL_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]*(_[A-Za-z][A-Za-z0-9]*)+$")
_DEFAULT_GOAL_STR = (
    "IsSwitchedOn_tv & IsSwitchedOn_computer & IsIn_cutlets_microwave & IsClose_microwave"
)


def _extract_key_objects_from_goal_set(goal_set) -> list:
    """Pull object names from parsed literals like IsIn(cutlets,microwave)."""
    objects = []
    seen = set()
    for clause in goal_set:
        for lit in clause:
            text = str(lit)
            if "(" not in text or not text.endswith(")"):
                continue
            inner = text[text.find("(") + 1 : -1]
            for part in inner.split(","):
                obj = part.strip()
                if obj and obj not in seen:
                    seen.add(obj)
                    objects.append(obj)
    return objects


def _validate_goal_str(raw: str) -> Tuple[Optional[str], Optional[list], Optional[str]]:
    """Validate user goal_str.

    Returns (normalized_goal_str, key_objects, error_message).
    On success error_message is None; on failure the first two are None.
    """
    text = (raw or "").strip()
    if not text:
        return None, None, "Goal is empty. Please enter at least one predicate."

    # Normalize whitespace around operators.
    normalized = re.sub(r"\s*&\s*", " & ", text)
    normalized = re.sub(r"\s*\|\s*", " | ", normalized)
    normalized = re.sub(r"\s+", " ", normalized).strip()

    if "(" in normalized or ")" in normalized:
        return (
            None,
            None,
            "Use underscore form, not parentheses. "
            "Example: IsSwitchedOn_tv  (not IsSwitchedOn(tv)). "
            "For two objects: IsIn_cutlets_microwave.",
        )

    parts = re.split(r"\s*[&|]\s*", normalized)
    if any(p == "" for p in parts):
        return (
            None,
            None,
            "Trailing or double operators are not allowed. "
            "Example: IsSwitchedOn_tv & IsClose_microwave",
        )

    for part in parts:
        lit = part.strip()
        candidate = lit
        if candidate.lower().startswith("not_"):
            candidate = candidate[4:]
        elif candidate.lower().startswith("not"):
            return (
                None,
                None,
                f"Invalid literal {lit!r}. For negation use Not_IsClose_microwave "
                "(underscore after Not).",
            )
        if not _GOAL_LITERAL_RE.match(candidate):
            return (
                None,
                None,
                f"Invalid literal {lit!r}. Expected CamelCase predicate + '_' + object(s). "
                f"Examples: IsSwitchedOn_tv , IsIn_cutlets_microwave , IsOn_book_desk.",
            )

    try:
        goal_set = goal_transfer_str(normalized)
    except Exception as exc:
        return (
            None,
            None,
            f"Could not parse goal ({type(exc).__name__}: {exc}). "
            f"Use form like: IsSwitchedOn_tv & IsClose_microwave",
        )

    if not goal_set or not any(goal_set):
        return None, None, "Parsed goal is empty. Please re-enter."

    key_objects = _extract_key_objects_from_goal_set(goal_set)
    if not key_objects:
        return (
            None,
            None,
            "Could not derive objects from the goal. "
            "Each literal needs an object, e.g. IsSwitchedOn_tv.",
        )

    # Stable order for display / registry metadata.
    key_objects = sorted(key_objects)

    # Ensure trailing space style used elsewhere in this script (harmless for parser).
    return normalized + " ", key_objects, None


def _prompt_goal_str_and_objects() -> Tuple[str, list]:
    """Ask the user for a goal_str; re-prompt until format is valid.

    Non-interactive: set BTPG_GOAL_STR (and optionally BTPG_KEY_OBJECTS).
    """
    env_goal = os.environ.get("BTPG_GOAL_STR")
    if env_goal is not None and env_goal.strip():
        goal_str, key_objects, err = _validate_goal_str(env_goal)
        if err:
            raise SystemExit(f"Invalid BTPG_GOAL_STR: {err}")
        env_objs = os.environ.get("BTPG_KEY_OBJECTS")
        if env_objs and env_objs.strip():
            key_objects = [x.strip() for x in env_objs.split(",") if x.strip()]
            if not key_objects:
                raise SystemExit("BTPG_KEY_OBJECTS was set but contained no objects.")
        print(f"[BTPG/VH] Using goal from BTPG_GOAL_STR: {goal_str}")
        print(f"[BTPG/VH] key_objects: {key_objects}")
        return goal_str, key_objects

    print()
    print("=" * 72)
    print("Enter a VirtualHome goal (goal_str)")
    print("=" * 72)
    print("Format: join predicates with ' & ' using underscores (not parentheses).")
    print()
    print("  Predicate_object")
    print("  Predicate_object1_object2   (when the predicate involves two objects)")
    print()
    print("Examples (you can copy-paste one):")
    print(f"  1) {_DEFAULT_GOAL_STR}")
    print(
        "  2) IsIn_condimentshaker_kitchencabinet & IsClose_kitchencabinet & IsOn_book_desk"
    )
    print("  3) IsSwitchedOn_tv & IsClose_microwave")
    print()
    print("Press Enter alone to use example 1 (default demo goal).")
    print("=" * 72)

    while True:
        try:
            raw = input("goal_str> ").strip()
        except EOFError:
            print("\n[BTPG/VH] No input available; using default demo goal.")
            raw = _DEFAULT_GOAL_STR

        if not raw:
            raw = _DEFAULT_GOAL_STR
            print(f"[BTPG/VH] Using default: {raw}")

        goal_str, key_objects, err = _validate_goal_str(raw)
        if err:
            print(f"  Invalid format: {err}")
            print("  Please try again.\n")
            continue

        print(f"[BTPG/VH] Accepted goal_str: {goal_str}")
        print(f"[BTPG/VH] Derived key_objects: {key_objects}")

        # Optional override of objects (blank = keep derived).
        try:
            objs_raw = input(
                "key_objects> (press Enter to keep derived, or comma-separated list): "
            ).strip()
        except EOFError:
            objs_raw = ""

        if objs_raw:
            override = [x.strip() for x in objs_raw.split(",") if x.strip()]
            if not override:
                print("  Empty object list. Keeping derived objects.\n")
            else:
                # Soft check: every object mentioned in the goal should appear.
                missing = [o for o in key_objects if o not in override]
                if missing:
                    print(
                        f"  Your list is missing object(s) from the goal: {missing}. "
                        "Please re-enter key_objects or press Enter to keep derived."
                    )
                    try:
                        objs_raw2 = input("key_objects> ").strip()
                    except EOFError:
                        objs_raw2 = ""
                    if objs_raw2:
                        override2 = [x.strip() for x in objs_raw2.split(",") if x.strip()]
                        missing2 = [o for o in key_objects if o not in override2]
                        if override2 and not missing2:
                            key_objects = override2
                        else:
                            print("  Keeping derived key_objects.")
                    else:
                        print("  Keeping derived key_objects.")
                else:
                    key_objects = override

        print(f"[BTPG/VH] Using key_objects: {key_objects}")
        return goal_str, key_objects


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


def _unique_node_names_from_ticks(tick_records) -> set[str]:
    names: set[str] = set()
    for rec in tick_records:
        for ev in rec.node_events:
            names.add(ev.node_name)
    return names


max_goal_num = 5
diffcult_type = "mix"
scene = "VH"

headless = True  # symbolic + BTRACE without Unity; set False for bind_bt/env.step path

from btpg.envs.virtualhome.envs.vh_env_test import VHEnvTest as _VHEnvTest

_VHEnvTest.headless = headless

goal_gen = VirtualHomeGoalGen()
goal_ls = goal_gen.random_generate_goals(max_goal_num, diffcult_type=diffcult_type)
for goal in goal_ls:
    print(goal)

env, cur_cond_set = setup_environment(scene)

goal_str, key_objects = _prompt_goal_str_and_objects()
print("goal_str:", goal_str)
print("key_objects:", key_objects)

file_name = "tree"
file_path = str(_SCRIPT_DIR / f"{file_name}.btml")

if _use_bt_registry:
    # Opt-in registry path — imports only when toggle is on (default path unchanged).
    _coral_reg = _BTPG_ROOT.parent / "coral_pipeline"
    if not _coral_reg.is_dir():
        raise RuntimeError(
            "BTPG_USE_BT_REGISTRY=1 but coral_pipeline not found at " + str(_coral_reg)
        )
    _cp_reg = str(_coral_reg.resolve())
    if _cp_reg not in sys.path:
        sys.path.insert(0, _cp_reg)

    from bt_registry.retriever import get_or_plan_tree  # noqa: E402

    _reg_root_env = os.environ.get("BTPG_BT_REGISTRY_DIR")
    if _reg_root_env:
        _reg_root = Path(_reg_root_env)
        if not _reg_root.is_absolute():
            _reg_root = (_SCRIPT_DIR / _reg_root).resolve()
    else:
        _reg_root = (_SCRIPT_DIR / "btrace_outputs" / "vh" / "bt_registry").resolve()
    _cards_dir = _reg_root / "cards"
    _trees_dir = _reg_root / "trees"
    _cards_dir.mkdir(parents=True, exist_ok=True)
    _trees_dir.mkdir(parents=True, exist_ok=True)

    start_time = time.time()
    _retrieval = get_or_plan_tree(
        goal_str=goal_str,
        behavior_lib=env.behavior_lib,
        cur_cond_set=set(cur_cond_set),
        key_objects=key_objects,
        cards_dir=str(_cards_dir),
        trees_dir=str(_trees_dir),
        threshold=0.6,
        selected_algorithm="hbtp",
        mode="small-objs",
    )
    end_time = time.time()
    planning_time_total = end_time - start_time

    algo = _retrieval.execution_context.planner
    goal_set = [_retrieval.goal_clause]
    _registry_source = _retrieval.source
    _registry_bt_id = _retrieval.card_bt_id
    ptml_string = Path(_retrieval.execution_context.btml_path).read_text(encoding="utf-8")
    # Registry execution context does not expose planner expansion metrics.
    cost = None
    expanded_num = None
    time_limit_exceeded = False
    print(
        f"[BTPG/VH] BT registry path: {_registry_source} "
        f"(bt_id={_registry_bt_id}, dir={_reg_root})"
    )
else:
    algo = BTPlannerInterface(
        env.behavior_lib,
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

    start_time = time.time()
    algo.process(goal_set)
    end_time = time.time()
    planning_time_total = end_time - start_time

    time_limit_exceeded = algo.algo.time_limit_exceeded

    ptml_string, cost, expanded_num = algo.post_process()

if os.environ.get("BTPG_BTRACE_ADAPTER", "0") == "1":
    _coral = _BTPG_ROOT.parent / "coral_pipeline"
    if _coral.is_dir():
        _cp = str(_coral.resolve())
        if _cp not in sys.path:
            sys.path.insert(0, _cp)
        from btrace.integrations.btpg import (  # noqa: E402
            BTPGSymbolicTickAdapter,
            structure_map_from_btml as _structure_map_from_btml,
        )

        structure_map_from_btml = _structure_map_from_btml

        _btrace_adapter = BTPGSymbolicTickAdapter()
        with open(file_path, "w", encoding="utf-8") as file:
            file.write(ptml_string)
        try:
            _btrace_adapter.configure_structure_map(
                structure_map_from_btml(file_path, env.behavior_lib)
            )
        except Exception as _cfg_e:
            print("[BTPG/VH] configure_structure_map skipped:", _cfg_e)
    else:
        print(
            "[BTPG/VH] BTPG_BTRACE_ADAPTER=1 but coral_pipeline not found at",
            _coral,
            "(adapter disabled).",
        )

_fault_path = os.environ.get("BTPG_BTRACE_FAULT_CONFIG")
if _fault_path:
    _fc_path = Path(_fault_path)
    if not _fc_path.is_absolute():
        _fc_path = (_SCRIPT_DIR / _fc_path).resolve()
    _coral_f = _BTPG_ROOT.parent / "coral_pipeline"
    if _coral_f.is_dir():
        _cpf = str(_coral_f.resolve())
        if _cpf not in sys.path:
            sys.path.insert(0, _cpf)
        try:
            from btrace.integrations.btpg.fault_injection import (  # noqa: E402
                load_fault_config,
                make_symbolic_state_fault_hook,
            )

            _fault_cfg = load_fault_config(_fc_path)
            if _fault_cfg:
                _fault_cfg["_source_path"] = str(_fc_path)
                _fault_pkg = make_symbolic_state_fault_hook(_fault_cfg)
                if _fault_pkg:
                    _fault_hook, _fault_application_report = _fault_pkg
                print("[BTPG/VH] Phase4B fault config loaded:", _fc_path)
            else:
                print(
                    "[BTPG/VH] BTPG_BTRACE_FAULT_CONFIG invalid or unsupported:",
                    _fc_path,
                )
        except Exception as _fe:
            print("[BTPG/VH] fault config load failed:", _fe)
    else:
        print(
            "[BTPG/VH] BTPG_BTRACE_FAULT_CONFIG set but coral_pipeline missing; faults disabled."
        )

error, state, act_num, current_cost, record_act_ls, ticks = algo.execute_bt(
    goal_set[0],
    cur_cond_set,
    verbose=_btrace_adapter is None,
    symbolic_execute_hook=_btrace_adapter,
    symbolic_state_fault_hook=_fault_hook,
)

print(
    f"\x1b[32m Goal:{goal_str} \n Executed {act_num} action steps\x1b[0m",
    "\x1b[31mERROR\x1b[0m" if error else "",
    "\x1b[31mTIMEOUT\x1b[0m" if time_limit_exceeded else "",
)
print(
    "current_cost:",
    current_cost,
    "expanded_num:",
    expanded_num,
    "planning_time_total:",
    planning_time_total,
)

if _fault_cfg is not None and _fault_application_report is not None:
    from btrace.integrations.btpg.fault_injection import (  # noqa: E402
        finalize_fault_application_report,
    )

    finalize_fault_application_report(_fault_cfg, _fault_application_report)

if _btrace_adapter is None:
    with open(file_path, "w", encoding="utf-8") as file:
        file.write(ptml_string)

from btpg import BehaviorTree  # noqa: E402

bt = BehaviorTree(file_path, env.behavior_lib)
bt.print()
if os.environ.get("BTPG_ENABLE_BT_DRAW", "0") == "1":
    bt.draw()
else:
    print("[BTPG/VH] bt.draw() skipped (set BTPG_ENABLE_BT_DRAW=1 if graphviz is available).")

_coverage_matched = coverage_total = 0
_unique_tick_nodes: set[str] = set()
_provenance_edges = 0
_replay_html_path = None
_tick_count_for_summary = 0

if _btrace_adapter is not None:
    _btrace_adapter.print_debug_summary(sample_ticks=2)
    try:
        from btrace.integrations import (  # noqa: E402
            ProvenanceBTRACERunner,
            print_phase36_validation_summary,
        )
        from btrace.integrations.symbol_table import (  # noqa: E402
            validate_tick_records_against_structure_map,
        )
        from btrace.step5_explanation.explainer import PipelineContextBuilder  # noqa: E402
        from btrace.step7_visualizer import (  # noqa: E402
            build_replay_payload,
            write_replay_html,
            write_replay_json,
        )

        _btml_abs = str(Path(file_path).resolve())
        _smap = structure_map_from_btml(_btml_abs, env.behavior_lib)
        _openai_key = os.environ.get("OPENAI_API_KEY")
        _result = ProvenanceBTRACERunner(openai_api_key=_openai_key).run(
            _btrace_adapter.tick_records, _smap
        )
        print_phase36_validation_summary(
            _btrace_adapter.tick_records, _smap, _result.causal_graph
        )
        print("[BTPG/VH] ProvenanceBTRACERunner.run() completed (BTPG_BTRACE_ADAPTER=1).")

        _out_dir = _SCRIPT_DIR / "btrace_outputs" / "vh"
        _out_dir.mkdir(parents=True, exist_ok=True)
        _prefix = "btpg_vh"
        _metadata = {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "scenario": "btpg_virtualhome_symbolic",
            "goal_str": goal_str,
            "btml_path": _btml_abs,
            "tick_records_count": len(_result.tick_records),
            "llm_enabled": bool(_openai_key),
            "headless": headless,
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

        _coverage_matched, coverage_total, _missing_names = (
            validate_tick_records_against_structure_map(
                _tick_records, _smap, print_report=False
            )
        )
        _unique_tick_nodes = _unique_node_names_from_ticks(_tick_records)
        if _causal_graph.graph is not None:
            _provenance_edges = len(list(_causal_graph.graph.edges()))

        _cov_ratio = (
            (_coverage_matched / coverage_total) if coverage_total else 1.0
        )
        _metadata["structure_map_event_coverage"] = {
            "matched_node_events": _coverage_matched,
            "total_node_events": coverage_total,
            "ratio": _cov_ratio,
            "unique_missing_names": len(_missing_names),
        }

        if _fault_cfg:
            from btrace.integrations.btpg.fault_injection import (  # noqa: E402
                fault_application_public_dict,
                summarize_injected_fault,
            )

            _metadata["phase4b_fault"] = summarize_injected_fault(_fault_cfg)
            _metadata["phase4b_fault_config_path"] = _fault_cfg.get("_source_path")
            if _fault_application_report is not None:
                _metadata["phase4b_fault_application"] = fault_application_public_dict(
                    _fault_application_report
                )

        if _use_bt_registry:
            _metadata["bt_registry"] = {
                "enabled": True,
                "source": _registry_source,
                "bt_id": _registry_bt_id,
            }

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
            "tick_records_json": _out_dir / "tick_records.json",
            "structure_map_json": _out_dir / "structure_map.json",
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
            "graph_nodes": list(_causal_graph.graph.nodes())
            if _causal_graph.graph is not None
            else [],
            "graph_edges": list(_causal_graph.graph.edges())
            if _causal_graph.graph is not None
            else [],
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
        _outputs["tick_records_json"].write_text(
            json.dumps(_to_jsonable(_tick_records), indent=2, default=str),
            encoding="utf-8",
        )
        _outputs["structure_map_json"].write_text(
            json.dumps(_to_jsonable(_smap), indent=2, default=str),
            encoding="utf-8",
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
            title="BTrace BTPG VirtualHome symbolic replay",
        )
        _replay_html_path = str(_outputs["step7_replay_html"].resolve())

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
                "unique_node_names_in_ticks": len(_unique_tick_nodes),
                "patterns_count": len(_patterns),
                "changepoints_count": len(_changepoints),
                "failure_nodes_count": len(_causal_graph.failure_nodes),
                "graph_edges_count": _provenance_edges,
                "causality_results_count": len(_causality_results),
                "confirmed_causes_count": sum(
                    1 for r in _causality_results if r.is_actual_cause
                ),
                "mission_outcome": _explanation.mission_outcome,
                "step5_root_cause": _explanation.root_cause,
                "step5_reported_root": _step5_root,
                "extended_hp_root_candidates": _hp_extended_roots,
                "merit_composite": _merit.composite,
                "structure_map_event_coverage_ratio": _cov_ratio,
            },
        }
        _outputs["pipeline_index"].write_text(
            json.dumps(_index_payload, indent=2, default=str), encoding="utf-8"
        )

        from btrace.integrations.evaluation.baseline_matrix import build_baseline_row
        from btrace.integrations.evaluation.export import write_matrix_csv, write_matrix_json

        if _fault_cfg is None:
            _baseline_row = build_baseline_row(
                "vh_symbolic_default",
                "none",
                _tick_records,
                _smap,
                _result,
                expected_root_cause=None,
                metadata=dict(_metadata) if isinstance(_metadata, dict) else None,
            )
            _bm_json = _out_dir / "btpg_vh_baseline_matrix.json"
            _bm_csv = _out_dir / "btpg_vh_baseline_matrix.csv"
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
        else:
            print(
                "[Phase4A] baseline matrix skipped (fault run; compare against existing btpg_vh_baseline_matrix.*)."
            )

        if _fault_cfg is not None:
            from btrace.integrations.btpg.fault_injection import build_fault_experiment_row
            from btrace.integrations.evaluation.export import (
                write_comparison_json,
                write_matrix_csv as _fault_write_csv,
                write_matrix_json as _fault_write_json,
            )
            from btrace.integrations.evaluation.observability import compare_runs

            _fault_row = build_fault_experiment_row(
                fault_config=_fault_cfg,
                tick_records=_tick_records,
                structure_map=_smap,
                btrace_result=_result,
                fault_application_report=_fault_application_report,
            )
            _fm_json = _out_dir / "btpg_vh_fault_matrix.json"
            _fm_csv = _out_dir / "btpg_vh_fault_matrix.csv"
            _fault_write_json([_fault_row], _fm_json)
            _fault_write_csv([_fault_row], _fm_csv)
            _baseline_ref = _out_dir / "btpg_vh_baseline_matrix.json"
            _comp_path = _out_dir / "btpg_vh_observability_comparison.json"
            _comp = None
            _b0 = None
            if _baseline_ref.is_file():
                try:
                    _base_data = json.loads(_baseline_ref.read_text(encoding="utf-8"))
                    _brows = _base_data.get("rows") or []
                    if _brows:
                        _b0 = _brows[0]
                        _comp = compare_runs(_b0, _fault_row)
                        if _fault_row.get("fault_effectiveness_warning"):
                            _comp = dict(_comp)
                            _comp["fault_effectiveness_warning"] = _fault_row[
                                "fault_effectiveness_warning"
                            ]
                        write_comparison_json(_comp, _comp_path)
                except Exception as _ce:
                    print("[BTPG/VH] observability comparison skipped:", _ce)
            _d_tick = None
            _d_merit = None
            if _b0:
                try:
                    _d_tick = int(_fault_row.get("tick_count") or 0) - int(
                        _b0.get("tick_count") or 0
                    )
                except Exception:
                    _d_tick = None
                try:
                    if _fault_row.get("merit_score") is not None and _b0.get(
                        "merit_score"
                    ) is not None:
                        _d_merit = float(_fault_row["merit_score"]) - float(
                            _b0["merit_score"]
                        )
                except Exception:
                    _d_merit = None
            print("[Phase4B] fault scenario:")
            print(f"  scenario_name: {_fault_row.get('scenario_name')}")
            print(f"  fault_type: {_fault_row.get('fault_type')}")
            print(f"  expected_root_cause: {_fault_row.get('expected_root_cause')}")
            print(f"  observed_root_cause: {_fault_row.get('actual_root_cause')}")
            print(f"  root_cause_match: {_fault_row.get('root_cause_match')}")
            print("[Phase4B.1] fault effectiveness:")
            print(f"  fault_applied: {_fault_row.get('fault_applied')}")
            print(f"  fault_effect: {_fault_row.get('fault_effect')}")
            print(f"  fault_application_tick: {_fault_row.get('fault_application_tick')}")
            print(f"  fault_message: {_fault_row.get('fault_message')}")
            if _comp is not None:
                print(
                    f"  detectable_causal_signal (vs baseline): {_comp.get('detectable_causal_signal')}"
                )
            else:
                print("  detectable_causal_signal (vs baseline): n/a")
            if _fault_row.get("fault_effectiveness_warning"):
                print(f"  warning: {_fault_row['fault_effectiveness_warning']}")
            print(f"  tick_count change: {_d_tick}")
            print(f"  MERIT change: {_d_merit}")
            print(f"  fault matrix JSON: {_fm_json.resolve()}")
            if _comp is not None:
                print(f"  observability JSON: {_comp_path.resolve()}")

        print("[BTPG/VH] BTrace pipeline artifacts:", _out_dir.resolve())
        print(f"  Step1 ticks: {len(_tick_records)}")
        print(
            f"  Step2 patterns/changepoints: {len(_patterns)}/{len(_changepoints)}"
        )
        print(
            "  Step3 failure_nodes/edges: "
            f"{len(_causal_graph.failure_nodes)}/{_provenance_edges}"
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
        _tick_count_for_summary = len(_tick_records)

        if _use_bt_registry and _registry_bt_id:
            from bt_registry.feedback import record_execution_result  # noqa: E402

            record_execution_result(
                bt_id=_registry_bt_id,
                mission_explanation=_explanation,
                cards_dir=str(_cards_dir),
            )
            print(
                f"[BTPG/VH] registry writeback: bt_id={_registry_bt_id} "
                f"outcome={_explanation.mission_outcome}"
            )
    except Exception as _e:
        print("[BTPG/VH] BTrace adapter follow-up skipped:", _e)
        _tick_count_for_summary = len(_btrace_adapter.tick_records)
        _unique_tick_nodes = _unique_node_names_from_ticks(_btrace_adapter.tick_records)

goal = goal_transfer_str(goal_str)[0]
print(f"goal: {goal}")

if scene in ["VH", "RW"] and not headless:
    env.agents[0].bind_bt(bt)
    env.reset()
    is_finished = False
    while not is_finished:
        is_finished = env.step()
        if goal <= env.agents[0].condition_set:
            is_finished = True
    env.close()

# --- compact validation summary (symbolic path; BTRACE when adapter enabled) ---
_cov_pct = (
    (100.0 * _coverage_matched / coverage_total) if coverage_total else 100.0
)
print("[BTPG/VH] summary:")
print(f"  tick_records: {_tick_count_for_summary}")
print(f"  unique node names (from ticks): {len(_unique_tick_nodes)}")
print(f"  provenance graph edges: {_provenance_edges}")
print(
    f"  structure_map node-event coverage: {_coverage_matched}/{coverage_total} "
    f"({_cov_pct:.1f}%)"
)
print(f"  replay HTML: {_replay_html_path or '(not written — BTRACE disabled or failed)'}")