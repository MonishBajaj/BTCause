"""Behavior contract smoke tests for HeRoSwarm Stage-1 / Stage-2 vocab."""

from __future__ import annotations

import sys
from pathlib import Path

_CORAL = Path(__file__).resolve().parents[2]
if str(_CORAL) not in sys.path:
    sys.path.insert(0, str(_CORAL))

from hero_swarm_demo.contracts import (  # noqa: E402
    AFTER_FIRST_TURN,
    HEADING_CHECK,
    HEADING_CONFIRMED,
    LEG1_DONE,
    MOVE_STRAIGHT,
    MOVE_STRAIGHT_1,
    TURN_RIGHT,
    TURN_RIGHT_1,
    contracts_by_id,
    make_stage1_provider,
    make_stage2_provider,
    schema_contracts,
    stage1_instance_contracts,
    stage2_instance_contracts,
)


def test_schema_and_instance_ids() -> None:
    by_id = contracts_by_id()
    assert MOVE_STRAIGHT in by_id
    assert TURN_RIGHT in by_id
    assert MOVE_STRAIGHT_1 in by_id
    assert TURN_RIGHT_1 in by_id
    assert HEADING_CHECK in by_id
    assert len(schema_contracts()) == 2
    assert len(stage1_instance_contracts()) == 4
    assert len(stage2_instance_contracts()) == 5


def test_l_shape_requires_chain() -> None:
    by_id = contracts_by_id()
    assert by_id[MOVE_STRAIGHT_1].requires == []
    assert by_id[TURN_RIGHT_1].requires[0].key == LEG1_DONE
    assert by_id[TURN_RIGHT_1].provides[0].key == AFTER_FIRST_TURN


def test_heading_check_is_orphan_require() -> None:
    by_id = contracts_by_id()
    fault = by_id[HEADING_CHECK]
    assert fault.requires[0].key == HEADING_CONFIRMED
    assert fault.provides == []
    assert fault.writes == []
    # Nothing in the catalog provides/writes the fault key.
    for contract in by_id.values():
        assert HEADING_CONFIRMED not in contract.writes
        for effect in contract.provides:
            assert effect.key != HEADING_CONFIRMED


def test_provider_resolves_stage1_and_stage2_nodes() -> None:
    p1 = make_stage1_provider()
    assert p1.get_contract(MOVE_STRAIGHT_1) is not None
    assert p1.get_contract(HEADING_CHECK) is None

    p2 = make_stage2_provider()
    assert p2.get_contract(MOVE_STRAIGHT_1) is not None
    assert p2.get_contract(HEADING_CHECK) is not None
    assert p2.get_contract(MOVE_STRAIGHT) is None
    catalogue_ids = {c.behavior_id for c in p2.iter_catalogue()}
    assert MOVE_STRAIGHT in catalogue_ids
    assert TURN_RIGHT in catalogue_ids
