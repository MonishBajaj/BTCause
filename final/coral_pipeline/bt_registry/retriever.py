from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from bt_registry.adapters.vh_symbolic_adapter import register_vh_tree
from bt_registry.matching.structural import find_best_match
from bt_registry.store.registry_store import load_all_cards
from btpg.algos.bt_planning.bt_planner_interface import BTPlannerInterface
from btpg.algos.bt_planning.btml_controlbt_loader import (
    PlannerExecutionContext,
    build_execution_context_from_btml,
)
from btpg.algos.llm_client.tools import goal_transfer_str


@dataclass
class RetrievalResult:
    execution_context: PlannerExecutionContext
    source: str  # "registry_hit" | "planned_fresh"
    matched_bt_id: str | None
    goal_clause: set[str]
    card_bt_id: str | None


def _flatten_goal_predicates(goal_str: str) -> set[str]:
    clauses = goal_transfer_str(goal_str)
    out: set[str] = set()
    for clause in clauses:
        out |= {str(x) for x in clause}
    return out


def _write_temp_btml(btml_text: str) -> str:
    fd, path = tempfile.mkstemp(suffix=".btml", prefix="planned_", text=True)
    os.close(fd)
    Path(path).write_text(btml_text, encoding="utf-8")
    return path


def get_or_plan_tree(
    *,
    goal_str: str,
    behavior_lib,
    cur_cond_set,
    key_objects: list[str],
    cards_dir: str,
    trees_dir: str,
    threshold: float = 0.6,
    selected_algorithm: str = "hbtp",
    mode: str = "small-objs",
    domain_id: str = "vh_symbolic",
    allow_cross_domain: bool = False,
) -> RetrievalResult:
    goal_set = goal_transfer_str(goal_str)
    request_predicates = _flatten_goal_predicates(goal_str)
    cards = load_all_cards(cards_dir)
    best = find_best_match(
        request_predicates,
        cards,
        threshold=threshold,
        request_key_objects=key_objects,
        request_domain_id=domain_id,
        allow_cross_domain=allow_cross_domain,
    )

    if best is not None:
        ctx = build_execution_context_from_btml(
            btml_path=best.btml_path,
            behavior_lib=behavior_lib,
            cur_cond_set=set(cur_cond_set),
            key_objects=key_objects,
            selected_algorithm=selected_algorithm,
            mode=mode,
        )
        return RetrievalResult(
            execution_context=ctx,
            source="registry_hit",
            matched_bt_id=best.bt_id,
            goal_clause=set(goal_set[0]),
            card_bt_id=best.bt_id,
        )

    planner = BTPlannerInterface(
        behavior_lib,
        cur_cond_set=set(cur_cond_set),
        priority_act_ls=[],
        key_predicates=[],
        key_objects=key_objects,
        selected_algorithm=selected_algorithm,
        mode=mode,
        time_limit=60,
        heuristic_choice=0,
        output_just_best=True,
        use_priority_act=[],
    )
    planner.process(goal_set)
    btml_text, _, _ = planner.post_process()
    temp_btml_path = _write_temp_btml(btml_text)
    card = register_vh_tree(
        temp_btml_path,
        behavior_lib,
        goal_str,
        cards_dir=cards_dir,
        trees_dir=trees_dir,
        domain_id=domain_id,
        key_objects=key_objects,
    )

    ctx = build_execution_context_from_btml(
        btml_path=card.btml_path,
        behavior_lib=behavior_lib,
        cur_cond_set=set(cur_cond_set),
        key_objects=key_objects,
        selected_algorithm=selected_algorithm,
        mode=mode,
    )
    return RetrievalResult(
        execution_context=ctx,
        source="planned_fresh",
        matched_bt_id=None,
        goal_clause=set(goal_set[0]),
        card_bt_id=card.bt_id,
    )
