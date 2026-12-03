"""Declared Behavior Contracts for HeRoSwarm Stage-1 / Stage-2 / patrol leaf actions.

Domain-neutral BTRACE contracts (opaque blackboard keys). Nothing here talks
to ROS or MIOS. Runtime leaves write matching keys into a shared dict on
SUCCESS (see stage1_hero_clean_sequence.HeroCmdVelAction).
"""

from __future__ import annotations

from typing import Dict, List

from btrace.shared.behavior_contract import (
    SOURCE_DECLARED,
    BehaviorContract,
    InMemoryBehaviorContractProvider,
)
from btrace.shared.state_model import add_effect, eq_true

# Schema-level ids (action types).
MOVE_STRAIGHT = "move_straight"
TURN_RIGHT = "turn_right"
HEADING_CHECK = "heading_check"
ROUTE_CLEAR_CHECK = "route_clear_check"

# Instance ids matching stage1 / stage2 tree node names.
MOVE_STRAIGHT_1 = "move_straight_1"
TURN_RIGHT_1 = "turn_right_1"
TURN_RIGHT_2 = "turn_right_2"
MOVE_STRAIGHT_2 = "move_straight_2"

# Opaque state keys for the L-shape: straight → right → right → straight.
LEG1_DONE = "leg1_done"
AFTER_FIRST_TURN = "after_first_turn"
AFTER_SECOND_TURN = "after_second_turn"
LEG2_DONE = "leg2_done"

# Stage-2 fault key: required by heading_check, never provided/written anywhere.
HEADING_CONFIRMED = "heading_confirmed"

# 3-checkpoint patrol instance ids / effect keys (match stage_patrol_*).
MOVE_TO_A = "move_to_A"
TURN_TOWARD_B = "turn_toward_B"
MOVE_TO_B = "move_to_B"
TURN_TOWARD_C = "turn_toward_C"
MOVE_TO_C = "move_to_C"

AT_CHECKPOINT_A = "at_checkpoint_A"
FACING_CHECKPOINT_B = "facing_checkpoint_B"
AT_CHECKPOINT_B = "at_checkpoint_B"
FACING_CHECKPOINT_C = "facing_checkpoint_C"
AT_CHECKPOINT_C = "at_checkpoint_C"

# Patrol orphan fault key: required by route_clear_check, never provided.
ROUTE_CLEAR_B_TO_C = "route_clear_B_to_C"


def schema_contracts() -> List[BehaviorContract]:
    """Type-level contracts (not bound to a specific tree instance)."""
    return [
        BehaviorContract(
            behavior_id=MOVE_STRAIGHT,
            requires=[],
            provides=[add_effect("moved_straight")],
            reads=[],
            writes=["moved_straight"],
            source=SOURCE_DECLARED,
            metadata={"domain": "hero_swarm", "cmd": "linear.x"},
        ),
        BehaviorContract(
            behavior_id=TURN_RIGHT,
            requires=[],
            provides=[add_effect("turned_right")],
            reads=[],
            writes=["turned_right"],
            source=SOURCE_DECLARED,
            metadata={"domain": "hero_swarm", "cmd": "angular.z_negative"},
        ),
    ]


def stage1_instance_contracts() -> List[BehaviorContract]:
    """Instance contracts aligned with Stage-1 node names and L-shape order."""
    return [
        BehaviorContract(
            behavior_id=MOVE_STRAIGHT_1,
            requires=[],
            provides=[add_effect(LEG1_DONE)],
            reads=[],
            writes=[LEG1_DONE],
            source=SOURCE_DECLARED,
            metadata={"schema": MOVE_STRAIGHT, "ordinal": 1},
        ),
        BehaviorContract(
            behavior_id=TURN_RIGHT_1,
            requires=[eq_true(LEG1_DONE)],
            provides=[add_effect(AFTER_FIRST_TURN)],
            reads=[LEG1_DONE],
            writes=[AFTER_FIRST_TURN],
            source=SOURCE_DECLARED,
            metadata={"schema": TURN_RIGHT, "ordinal": 1},
        ),
        BehaviorContract(
            behavior_id=TURN_RIGHT_2,
            requires=[eq_true(AFTER_FIRST_TURN)],
            provides=[add_effect(AFTER_SECOND_TURN)],
            reads=[AFTER_FIRST_TURN],
            writes=[AFTER_SECOND_TURN],
            source=SOURCE_DECLARED,
            metadata={"schema": TURN_RIGHT, "ordinal": 2},
        ),
        BehaviorContract(
            behavior_id=MOVE_STRAIGHT_2,
            requires=[eq_true(AFTER_SECOND_TURN)],
            provides=[add_effect(LEG2_DONE)],
            reads=[AFTER_SECOND_TURN],
            writes=[LEG2_DONE],
            source=SOURCE_DECLARED,
            metadata={"schema": MOVE_STRAIGHT, "ordinal": 2},
        ),
    ]


def stage2_instance_contracts() -> List[BehaviorContract]:
    """Stage-1 instances plus the injected REMOVE_NODE precondition fault."""
    return stage1_instance_contracts() + [
        BehaviorContract(
            behavior_id=HEADING_CHECK,
            requires=[eq_true(HEADING_CONFIRMED)],
            provides=[],
            reads=[HEADING_CONFIRMED],
            writes=[],
            source=SOURCE_DECLARED,
            metadata={
                "domain": "hero_swarm",
                "fault": "unnecessary_precondition",
            },
        ),
    ]


def patrol_instance_contracts() -> List[BehaviorContract]:
    """3-checkpoint patrol instances + orphan route_clear_check (REMOVE_NODE)."""
    return [
        BehaviorContract(
            behavior_id=MOVE_TO_A,
            requires=[],
            provides=[add_effect(AT_CHECKPOINT_A)],
            reads=[],
            writes=[AT_CHECKPOINT_A],
            source=SOURCE_DECLARED,
            metadata={"schema": MOVE_STRAIGHT, "checkpoint": "A"},
        ),
        BehaviorContract(
            behavior_id=TURN_TOWARD_B,
            requires=[eq_true(AT_CHECKPOINT_A)],
            provides=[add_effect(FACING_CHECKPOINT_B)],
            reads=[AT_CHECKPOINT_A],
            writes=[FACING_CHECKPOINT_B],
            source=SOURCE_DECLARED,
            metadata={"schema": TURN_RIGHT, "checkpoint": "B_heading"},
        ),
        BehaviorContract(
            behavior_id=MOVE_TO_B,
            requires=[eq_true(FACING_CHECKPOINT_B)],
            provides=[add_effect(AT_CHECKPOINT_B)],
            reads=[FACING_CHECKPOINT_B],
            writes=[AT_CHECKPOINT_B],
            source=SOURCE_DECLARED,
            metadata={"schema": MOVE_STRAIGHT, "checkpoint": "B"},
        ),
        BehaviorContract(
            behavior_id=ROUTE_CLEAR_CHECK,
            requires=[eq_true(ROUTE_CLEAR_B_TO_C)],
            provides=[],
            reads=[ROUTE_CLEAR_B_TO_C],
            writes=[],
            source=SOURCE_DECLARED,
            metadata={
                "domain": "hero_swarm",
                "fault": "unnecessary_precondition",
                "gates": "B_to_C",
            },
        ),
        BehaviorContract(
            behavior_id=TURN_TOWARD_C,
            requires=[eq_true(AT_CHECKPOINT_B)],
            provides=[add_effect(FACING_CHECKPOINT_C)],
            reads=[AT_CHECKPOINT_B],
            writes=[FACING_CHECKPOINT_C],
            source=SOURCE_DECLARED,
            metadata={"schema": TURN_RIGHT, "checkpoint": "C_heading"},
        ),
        BehaviorContract(
            behavior_id=MOVE_TO_C,
            requires=[eq_true(FACING_CHECKPOINT_C)],
            provides=[add_effect(AT_CHECKPOINT_C)],
            reads=[FACING_CHECKPOINT_C],
            writes=[AT_CHECKPOINT_C],
            source=SOURCE_DECLARED,
            metadata={"schema": MOVE_STRAIGHT, "checkpoint": "C"},
        ),
    ]


def make_stage1_provider() -> InMemoryBehaviorContractProvider:
    """Provider covering Stage-1 instance nodes (for later BTRACE wiring)."""
    provider = InMemoryBehaviorContractProvider()
    for contract in stage1_instance_contracts():
        provider.add(contract)
    for contract in schema_contracts():
        provider.add_catalogue(contract)
    return provider


def make_stage2_provider() -> InMemoryBehaviorContractProvider:
    """Provider covering Stage-2 faulty tree (Stage 1 + heading_check)."""
    provider = InMemoryBehaviorContractProvider()
    for contract in stage2_instance_contracts():
        provider.add(contract)
    for contract in schema_contracts():
        provider.add_catalogue(contract)
    return provider


def make_patrol_provider() -> InMemoryBehaviorContractProvider:
    """Provider covering the 3-checkpoint patrol faulty tree."""
    provider = InMemoryBehaviorContractProvider()
    for contract in patrol_instance_contracts():
        provider.add(contract)
    for contract in schema_contracts():
        provider.add_catalogue(contract)
    return provider


def contracts_by_id() -> Dict[str, BehaviorContract]:
    out: Dict[str, BehaviorContract] = {}
    for contract in (
        schema_contracts()
        + stage2_instance_contracts()
        + patrol_instance_contracts()
    ):
        out[contract.behavior_id] = contract
    return out
