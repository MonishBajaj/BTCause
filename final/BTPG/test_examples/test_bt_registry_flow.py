from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

_BTPG_ROOT = Path(__file__).resolve().parent.parent
_REPO_ROOT = _BTPG_ROOT.parent
_CORAL = _REPO_ROOT / "coral_pipeline"
if str(_BTPG_ROOT) not in sys.path:
    sys.path.insert(0, str(_BTPG_ROOT))
if str(_CORAL) not in sys.path:
    sys.path.insert(0, str(_CORAL))

from btpg.utils.tools import setup_environment
from btpg.algos.llm_client.tools import goal_transfer_str
from btpg.envs.virtualhome.envs.vh_env_test import VHEnvTest as _VHEnvTest
from btrace.integrations import ProvenanceBTRACERunner
from btrace.integrations.btpg import BTPGSymbolicTickAdapter, structure_map_from_btml
from bt_registry.feedback import record_execution_result
from bt_registry.retriever import get_or_plan_tree
from bt_registry.store import load_all_cards


def _assert(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def run_flow() -> dict:
    _VHEnvTest.headless = True
    env, cur_cond_set = setup_environment("VH")
    base_dir = Path(__file__).resolve().parent / "btrace_outputs" / "vh" / "bt_registry_flow"
    cards_dir = base_dir / "cards"
    trees_dir = base_dir / "trees"
    if base_dir.exists():
        shutil.rmtree(base_dir)
    cards_dir.mkdir(parents=True, exist_ok=True)
    trees_dir.mkdir(parents=True, exist_ok=True)

    goal_a = "IsSwitchedOn_tv & IsSwitchedOn_computer & IsIn_cutlets_microwave & IsClose_microwave "
    goal_b = "IsIn_condimentshaker_kitchencabinet & IsClose_kitchencabinet & IsOn_book_desk"
    objects_a = ["tv", "computer", "cutlets", "microwave"]
    objects_b = ["condimentshaker", "kitchencabinet", "book", "desk"]

    res1 = get_or_plan_tree(
        goal_str=goal_a,
        behavior_lib=env.behavior_lib,
        cur_cond_set=set(cur_cond_set),
        key_objects=objects_a,
        cards_dir=str(cards_dir),
        trees_dir=str(trees_dir),
        threshold=0.6,
    )
    _assert(res1.source == "planned_fresh", "goal A first call must plan fresh")
    _assert(res1.card_bt_id is not None, "fresh plan must register card")

    res2 = get_or_plan_tree(
        goal_str=goal_a,
        behavior_lib=env.behavior_lib,
        cur_cond_set=set(cur_cond_set),
        key_objects=objects_a,
        cards_dir=str(cards_dir),
        trees_dir=str(trees_dir),
        threshold=0.6,
    )
    _assert(res2.source == "registry_hit", "goal A second call must be cache hit")
    _assert(
        res2.matched_bt_id == res1.card_bt_id,
        "goal A cache hit should match the first registered tree",
    )

    res3 = get_or_plan_tree(
        goal_str=goal_b,
        behavior_lib=env.behavior_lib,
        cur_cond_set=set(cur_cond_set),
        key_objects=objects_b,
        cards_dir=str(cards_dir),
        trees_dir=str(trees_dir),
        threshold=0.9,
    )
    _assert(res3.source == "planned_fresh", "goal B should not falsely match goal A")
    _assert(res3.card_bt_id is not None, "goal B fresh plan must register card")
    _assert(res3.card_bt_id != res1.card_bt_id, "goal B should create another card")

    adapter = BTPGSymbolicTickAdapter()
    _assert(res2.matched_bt_id is not None, "need matched bt id for writeback")
    smap = structure_map_from_btml(res2.execution_context.btml_path, env.behavior_lib)
    adapter.configure_structure_map(smap)
    goal_clause = goal_transfer_str(goal_a)[0]
    res2.execution_context.planner.execute_bt(
        goal_clause,
        set(cur_cond_set),
        verbose=False,
        symbolic_execute_hook=adapter,
    )
    btrace_result = ProvenanceBTRACERunner().run(adapter.tick_records, smap)
    record_execution_result(
        bt_id=res2.matched_bt_id,
        mission_explanation=btrace_result.explanation,
        cards_dir=str(cards_dir),
    )

    cards = load_all_cards(str(cards_dir))
    card_a = next((c for c in cards if c.bt_id == res1.card_bt_id), None)
    _assert(card_a is not None, "card A should exist")
    _assert(len(card_a.execution_history) >= 1, "writeback must append execution history")
    _assert(0.0 <= card_a.success_rate <= 1.0, "success_rate must be normalized")

    return {
        "registry_dir": str(base_dir.resolve()),
        "fresh_plan_first": res1.source,
        "cache_hit_second": res2.source,
        "different_goal_result": res3.source,
        "card_count": len(cards),
        "card_a_history_len": len(card_a.execution_history),
        "card_a_success_rate": card_a.success_rate,
        "card_a_bt_id": card_a.bt_id,
        "goal_b_bt_id": res3.card_bt_id,
    }


if __name__ == "__main__":
    report = run_flow()
    print(json.dumps(report, indent=2))
