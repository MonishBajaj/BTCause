"""Producer/consumer indexes over BehaviorContracts. Semantic lookup only."""

from __future__ import annotations

from typing import Dict, List, Sequence

from btrace.shared.behavior_contract import BehaviorContract
from btrace.shared.state_model import EFFECT_ADD, EFFECT_DELETE, StateEffect, StatePredicate


def expected_from_predicate(pred: StatePredicate) -> object:
    if pred.negated:
        return {"neq": pred.value}
    return pred.value


def predicate_holds(pred: StatePredicate, observed_available: bool, observed_value: object) -> bool | None:
    """True/False if decidable; None if the observation is unavailable."""
    if not observed_available:
        return None
    if pred.negated:
        return observed_value != pred.value
    return observed_value == pred.value


def effect_target_value(effect: StateEffect) -> object:
    if effect.polarity == EFFECT_DELETE:
        if effect.value is True:
            return False
        return None
    return effect.value


def effect_satisfies_predicate(effect: StateEffect, pred: StatePredicate) -> bool:
    """Whether establishing ``effect`` would make ``pred`` true."""
    if effect.key != pred.key:
        return False
    if effect.polarity == EFFECT_ADD:
        return predicate_holds(pred, True, effect.value) is True
    if effect.polarity == EFFECT_DELETE:
        if pred.negated and pred.value is True:
            return True
        if (not pred.negated) and pred.value is False:
            return True
        if (not pred.negated) and pred.value is None:
            return True
        return False
    return False


def effect_holds_after(
    effect: StateEffect,
    observed_available: bool,
    observed_value: object,
) -> bool | None:
    if effect.polarity == EFFECT_ADD:
        if not observed_available:
            return False
        return observed_value == effect.value
    # DELETE: key absent or no longer the pre-delete value.
    if not observed_available:
        return True
    if effect.value is True:
        return observed_value is False
    return observed_value != effect.value


class ProducerIndex:
    def __init__(self, contracts: Sequence[BehaviorContract]) -> None:
        self._by_key: Dict[str, List[tuple[str, StateEffect]]] = {}
        for contract in contracts:
            for effect in contract.provides:
                self._by_key.setdefault(effect.key, []).append((contract.behavior_id, effect))

    def get_producers(self, pred: StatePredicate) -> List[str]:
        names: List[str] = []
        seen = set()
        for behavior_id, effect in self._by_key.get(pred.key, []):
            if effect_satisfies_predicate(effect, pred) and behavior_id not in seen:
                seen.add(behavior_id)
                names.append(behavior_id)
        return names

    def effects_for(self, behavior_id: str, pred: StatePredicate) -> List[StateEffect]:
        return [
            effect
            for bid, effect in self._by_key.get(pred.key, [])
            if bid == behavior_id and effect_satisfies_predicate(effect, pred)
        ]


class ConsumerIndex:
    def __init__(self, contracts: Sequence[BehaviorContract]) -> None:
        self._by_key: Dict[str, List[tuple[str, StatePredicate]]] = {}
        for contract in contracts:
            for pred in contract.requires:
                self._by_key.setdefault(pred.key, []).append((contract.behavior_id, pred))

    def get_consumers(self, key: str) -> List[str]:
        names: List[str] = []
        seen = set()
        for behavior_id, _pred in self._by_key.get(key, []):
            if behavior_id not in seen:
                seen.add(behavior_id)
                names.append(behavior_id)
        return names
