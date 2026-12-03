"""Declared Behavior Contracts for the peg/slot demo.

Instance keys are grounded (``is_inserted_to(peg_red, slot_red)``, …) so a
swapped slot would be expressible as a causal gap. Schema ids use the
human aliases ``insert_peg_<color>``; KIOS tree node names remain the
grounded ``action: insert(left_hand, peggripper, peg_*, slot_*)`` form.
"""

from __future__ import annotations

from typing import Dict, List

from btrace.shared.behavior_contract import (
    SOURCE_DECLARED,
    BehaviorContract,
    InMemoryBehaviorContractProvider,
)
from btrace.shared.state_model import add_effect, eq_true

from peg_slot_demo.base_tree import COLORS, HAND, SEATING_CONFIRMED, TOOL


def _insert_contract(color: str) -> BehaviorContract:
    peg, slot = f"peg_{color}", f"slot_{color}"
    bid = f"insert_peg_{color}"
    return BehaviorContract(
        behavior_id=bid,
        requires=[
            eq_true(f"hold({HAND}, {TOOL})"),
            eq_true(f"hold({TOOL}, {peg})"),
            eq_true(f"can_insert_to({peg}, {slot})"),
        ],
        provides=[add_effect(f"is_inserted_to({peg}, {slot})")],
        reads=[
            f"hold({HAND}, {TOOL})",
            f"hold({TOOL}, {peg})",
            f"can_insert_to({peg}, {slot})",
        ],
        writes=[f"is_inserted_to({peg}, {slot})"],
        parameters={"Insertable": peg, "Container": slot, "kios_action": "insert"},
        source=SOURCE_DECLARED,
        metadata={"domain": "peg_slot", "color": color, "alias": bid},
    )


def _pick_contract(color: str) -> BehaviorContract:
    peg = f"peg_{color}"
    bid = f"pick_up_peg_{color}"
    return BehaviorContract(
        behavior_id=bid,
        requires=[
            eq_true(f"is_empty({TOOL})"),
            eq_true(f"hold({HAND}, {TOOL})"),
            eq_true(f"can_manipulate({TOOL}, {peg})"),
        ],
        provides=[add_effect(f"hold({TOOL}, {peg})")],
        reads=[
            f"is_empty({TOOL})",
            f"hold({HAND}, {TOOL})",
            f"can_manipulate({TOOL}, {peg})",
        ],
        writes=[f"hold({TOOL}, {peg})"],
        source=SOURCE_DECLARED,
        metadata={"domain": "peg_slot", "color": color},
    )


def seating_check_contract() -> BehaviorContract:
    """Fault #1 orphan condition — requires a key nothing provides."""
    return BehaviorContract(
        behavior_id="seating_check",
        requires=[eq_true(SEATING_CONFIRMED)],
        provides=[],
        reads=[SEATING_CONFIRMED],
        writes=[],
        source=SOURCE_DECLARED,
        metadata={
            "domain": "peg_slot",
            "fault": "unnecessary_precondition",
            "family": "STRUCTURAL",
        },
    )


def schema_contracts() -> List[BehaviorContract]:
    return [_pick_contract(c) for c in COLORS] + [_insert_contract(c) for c in COLORS]


def instance_contracts(*, include_seating_check: bool = False) -> List[BehaviorContract]:
    out = schema_contracts()
    if include_seating_check:
        out.append(seating_check_contract())
    return out


def contract_provider(
    *, include_seating_check: bool = False
) -> InMemoryBehaviorContractProvider:
    return InMemoryBehaviorContractProvider(
        {c.behavior_id: c for c in instance_contracts(include_seating_check=include_seating_check)}
    )


def contract_map(*, include_seating_check: bool = False) -> Dict[str, BehaviorContract]:
    return {c.behavior_id: c for c in instance_contracts(include_seating_check=include_seating_check)}
