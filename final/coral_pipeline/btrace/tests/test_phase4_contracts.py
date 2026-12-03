"""Phase 4: generic state variables and behavior contracts (no KIOS, no HP use)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from btrace.runner import BTRACERunner
from btrace.shared.behavior_contract import (
    SOURCE_DECLARED,
    BehaviorContract,
    ContractValidationError,
    InMemoryBehaviorContractProvider,
    collect_contracts,
    validate_catalog,
    validate_contract,
)
from btrace.shared.data_types import (
    BlackboardDelta,
    BlackboardReadRef,
    ControlFlowEntry,
    FailureNode,
    NodeEvent,
    TickRecord,
)
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.semantic_capabilities import (
    LEVEL_CONTRACT_AWARE,
    LEVEL_STATE_AWARE,
    LEVEL_TRACE_ONLY,
    detect_semantic_capabilities,
)
from btrace.shared.state_model import (
    EFFECT_ADD,
    EFFECT_DELETE,
    VARIABLE_CONTROLLABLE,
    VARIABLE_UNKNOWN,
    StateEffect,
    StatePredicate,
    StateVariable,
    add_effect,
    delete_effect,
    eq_false,
    eq_true,
    eq_value,
)

_CORAL = Path(__file__).resolve().parents[2]


def _fn(name: str, node_type: str = "Action") -> FailureNode:
    return FailureNode(name, -1, node_type, 0, 0, 1, None, None, [], [])


def _chain_contracts() -> InMemoryBehaviorContractProvider:
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            behavior_id="A",
            requires=[eq_true("q1")],
            provides=[add_effect("q2")],
            reads=["q1"],
            writes=["q2"],
            source=SOURCE_DECLARED,
        )
    )
    provider.add(
        BehaviorContract(
            behavior_id="B",
            requires=[eq_true("q2")],
            provides=[add_effect("q3")],
            reads=["q2"],
            writes=["q3"],
            source=SOURCE_DECLARED,
        )
    )
    return provider


def test_state_variable_defaults_unknown() -> None:
    var = StateVariable(key="q1", value=True)
    assert var.variable_type == VARIABLE_UNKNOWN
    typed = StateVariable(key="q2", value=False, variable_type=VARIABLE_CONTROLLABLE)
    assert typed.variable_type == VARIABLE_CONTROLLABLE


def test_predicates_eq_true_false_value() -> None:
    assert eq_true("q1").value is True
    assert eq_false("q1").value is False
    assert eq_value("q1", 7).value == 7


def test_negative_effects() -> None:
    effect = delete_effect("q1")
    assert effect.polarity == EFFECT_DELETE
    assert effect.is_negative is True
    restored = StateEffect.from_dict(effect.to_dict())
    assert restored.polarity == EFFECT_DELETE


def test_malformed_negative_effect_rejected() -> None:
    with pytest.raises(ValueError, match="malformed"):
        StateEffect(key="q1", polarity="DROP")


def test_contract_roundtrip_json() -> None:
    original = BehaviorContract(
        behavior_id="A",
        requires=[eq_true("q1"), eq_false("q3")],
        provides=[add_effect("q2"), delete_effect("q1")],
        reads=["q1", "q3"],
        writes=["q2", "q1"],
        parameters={"tool": "g1"},
        source=SOURCE_DECLARED,
    )
    blob = json.dumps(original.to_dict())
    restored = BehaviorContract.from_dict(json.loads(blob))
    assert restored.behavior_id == "A"
    assert restored.requires[0].key == "q1"
    assert restored.provides[1].polarity == EFFECT_DELETE
    assert restored.parameters == {"tool": "g1"}


def test_parameters_remain_structured() -> None:
    contract = BehaviorContract(behavior_id="A", parameters={"hand": "h1", "n": 2})
    assert contract.parameters["hand"] == "h1"
    with pytest.raises(ContractValidationError):
        BehaviorContract(behavior_id="A", parameters=["not", "a", "map"])  # type: ignore[arg-type]


def test_reads_only_contract_is_valid() -> None:
    contract = BehaviorContract(behavior_id="C", reads=["q1"], writes=["q2"])
    validate_contract(contract)


def test_duplicate_behavior_id_rejected() -> None:
    a = BehaviorContract(behavior_id="A", reads=["q1"])
    with pytest.raises(ContractValidationError, match="duplicate"):
        validate_catalog([a, BehaviorContract(behavior_id="A")])
    provider = InMemoryBehaviorContractProvider()
    provider.add(a)
    with pytest.raises(ContractValidationError, match="duplicate"):
        provider.add(BehaviorContract(behavior_id="A"))


def test_invalid_predicate_rejected() -> None:
    with pytest.raises(ValueError):
        StatePredicate(key="")


def test_provider_returns_none_for_unknown() -> None:
    provider = _chain_contracts()
    assert provider.get_contract("Z") is None
    assert provider.get_contract(_fn("B")).behavior_id == "B"


def test_collect_contracts_empty_without_provider() -> None:
    assert collect_contracts(None, [_fn("A")]) == []


def test_state_querying_from_ticks() -> None:
    records = [
        TickRecord(
            tick=0,
            node_events=[NodeEvent("A", "Action", "SUCCESS")],
            control_flow=[],
            blackboard_state={"q1": True},
            blackboard_updates=[],
            blackboard_reads=[BlackboardReadRef("A", "q1")],
        ),
        TickRecord(
            tick=1,
            node_events=[NodeEvent("B", "Action", "SUCCESS")],
            control_flow=[],
            blackboard_state={"q1": True, "q2": True},
            blackboard_updates=[
                BlackboardDelta(tick=1, key="q2", new_value=True, old_value=None, writer_node="A")
            ],
            blackboard_reads=[BlackboardReadRef("B", "q2")],
        ),
    ]
    view = ExecutionStateView.from_tick_records(records)
    assert view.exists("q1", 0) is True
    assert view.value("q2", 0) is None
    assert view.exists("q2", 1) is True
    assert view.changed("q2", 0, 1) is True
    assert view.changed("q1", 0, 1) is False
    snapshot = view.snapshot(1)
    snapshot["q2"] = False
    assert view.value("q2", 1) is True
    assert view.writers_at(records, "q2", 1) == ["A"]
    assert view.readers_at(records, "q2", 1) == ["B"]


def test_capability_detection_levels() -> None:
    empty = detect_semantic_capabilities()
    assert empty["level"] == LEVEL_TRACE_ONLY
    records = [
        TickRecord(
            tick=0,
            node_events=[],
            control_flow=[],
            blackboard_state={"q1": True},
        )
    ]
    state_caps = detect_semantic_capabilities(tick_records=records)
    assert state_caps["level"] == LEVEL_STATE_AWARE
    assert state_caps["state_snapshots"] is True
    smap = {"A": _fn("A"), "B": _fn("B")}
    contract_caps = detect_semantic_capabilities(
        tick_records=records,
        structure_map=smap,
        behavior_contract_provider=_chain_contracts(),
    )
    assert contract_caps["level"] == LEVEL_CONTRACT_AWARE
    assert contract_caps["behavior_contracts"] is True
    assert contract_caps["consumed_by_hp"] is False
    assert contract_caps["world_model"] is False
    assert contract_caps["counterfactual_executor"] is False


def _phase3_trace():
    records = [
        TickRecord(
            tick=0,
            node_events=[
                NodeEvent("A", "Action", "FAILURE"),
                NodeEvent("Root", "Sequence", "FAILURE"),
            ],
            control_flow=[
                ControlFlowEntry("Root", "Sequence", ["A"], "FAILURE", "A"),
            ],
        )
    ]
    smap = {
        "Root": FailureNode("Root", -1, "Sequence", 0, 0, 1, None, None, [], []),
        "A": FailureNode("A", -1, "Action", 1, 0, 1, "Root", "Sequence", [], []),
    }
    return records, smap


def test_runner_without_provider_matches_provider_on_hp() -> None:
    records, smap = _phase3_trace()
    bare = BTRACERunner().run(records, smap, root_node_name="Root")
    with_provider = BTRACERunner().run(
        records,
        smap,
        root_node_name="Root",
        behavior_contract_provider=_chain_contracts(),
    )
    assert [(r.node_name, r.ac1_passed, r.ac2_passed, r.responsibility, r.is_actual_cause)
            for r in bare.causality_results] == [
        (r.node_name, r.ac1_passed, r.ac2_passed, r.responsibility, r.is_actual_cause)
        for r in with_provider.causality_results
    ]
    assert bare.explanation.root_cause == with_provider.explanation.root_cause
    assert with_provider.semantic_capabilities["consumed_by_hp"] is False
    assert with_provider.behavior_contracts
    assert bare.behavior_contracts is None


def test_generic_contracts_work_with_kios_blocked() -> None:
    script = r"""
import sys
class _BlockKios:
    def find_spec(self, name, path=None, target=None):
        if name == "kios" or (isinstance(name, str) and name.startswith("kios.")):
            raise ImportError("kios must not be imported by generic BTRACE")
        return None
sys.meta_path.insert(0, _BlockKios())
from btrace.runner import BTRACERunner
from btrace.shared.behavior_contract import BehaviorContract, InMemoryBehaviorContractProvider
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.execution_state import ExecutionStateView
from btrace.shared.state_model import StateVariable, add_effect, eq_true
provider = InMemoryBehaviorContractProvider()
provider.add(BehaviorContract(
    behavior_id="A1",
    requires=[eq_true("q1")],
    provides=[add_effect("q2")],
    reads=["q1"],
    writes=["q2"],
))
assert provider.get_contract("missing") is None
records = [TickRecord(
    tick=0,
    node_events=[NodeEvent("A1", "Action", "FAILURE")],
    control_flow=[ControlFlowEntry("Root", "Sequence", ["A1"], "FAILURE", "A1")],
    blackboard_state={"q1": True},
)]
smap = {
    "Root": FailureNode("Root", -1, "Sequence", 0, 0, 1, None, None, [], []),
    "A1": FailureNode("A1", -1, "Action", 1, 0, 1, "Root", "Sequence", [], []),
}
view = ExecutionStateView.from_tick_records(records)
assert view.value("q1", 0) is True
assert StateVariable(key="q1").key == "q1"
result = BTRACERunner().run(
    records, smap, root_node_name="Root", behavior_contract_provider=provider
)
assert result.root_node_name == "Root"
assert result.semantic_capabilities["behavior_contracts"] is True
print("OK")
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(_CORAL) + (
        os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
    )
    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(_CORAL),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "OK" in proc.stdout
