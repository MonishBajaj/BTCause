from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from bt_registry.shared.data_types import BTCard
from bt_registry.store.registry_store import save_card
from bt_registry.store.tree_storage import save_tree_to_library
from btrace.integrations.btpg import structure_map_from_btml
from btpg.algos.llm_client.tools import goal_transfer_str


def _flatten_goal_predicates(goal_str: str) -> set[str]:
    goal_set = goal_transfer_str(goal_str)
    out: set[str] = set()
    for clause in goal_set:
        out |= {str(x) for x in clause}
    return out


def register_vh_tree(
    btml_path: str,
    behavior_lib,
    goal_str: str,
    *,
    cards_dir: str,
    trees_dir: str,
    domain_id: str = "vh_symbolic",
    key_objects: list[str] | None = None,
) -> BTCard:
    src = Path(btml_path)
    btml_text = src.read_text(encoding="utf-8")
    bt_id, saved_path = save_tree_to_library(btml_text, trees_dir, use_content_hash=True)

    structure_map = structure_map_from_btml(saved_path, behavior_lib)
    node_signature = {str(name) for name in structure_map.keys()}
    goal_predicates = _flatten_goal_predicates(goal_str)
    now = datetime.now(timezone.utc)

    card = BTCard(
        bt_id=bt_id,
        domain_id=domain_id,
        btml_path=saved_path,
        goal_predicates=goal_predicates,
        node_signature=node_signature,
        nl_description=goal_str,
        execution_history=[],
        success_rate=0.0,
        created_at=now,
        updated_at=now,
        key_objects=list(key_objects) if key_objects is not None else None,
    )
    save_card(card, cards_dir)
    return card
