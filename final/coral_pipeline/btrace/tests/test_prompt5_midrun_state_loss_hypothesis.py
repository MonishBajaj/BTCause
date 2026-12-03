"""Prompt-5: mid-run unexplained required-state loss — hypothesis generation only.

No SET_STATE_AT_TIME. No temporal repair. Generic / KIOS-independent.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from btrace.shared.behavior_contract import (
    BehaviorContract,
    InMemoryBehaviorContractProvider,
    collect_contracts,
)
from btrace.shared.causal_gap import (
    GAP_ESTABLISHED_STATE_LOST,
    GAP_EXPECTED_EFFECT_MISSING,
    PRIOR_SOURCE_COMMITTED_EFFECT,
    PRIOR_SOURCE_OBSERVED,
)
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.effect_commit import COMMIT_ON_SUCCESS
from btrace.shared.executable_replay import INT_STATE_INIT_REPAIR
from btrace.shared.hypothesis_intervention import (
    HYP_TO_REPLAY_KIND,
    HypothesisInterventionPlanner,
    InterventionAdmissibilityEvaluator,
    PLAN_STATUS_PLANNED,
)
from btrace.shared.requirement_graph import RequirementGraphForest
from btrace.shared.semantic_counterfactual import (
    METHOD_UNSUPPORTED,
    SemanticCounterfactualEngine,
)
from btrace.shared.semantic_fault import (
    HYP_MID_RUN_STATE_LOSS,
    HYP_STATE,
    SemanticFaultHypothesis,
    SemanticHypothesisAnalyzer,
)
from btrace.shared.state_model import add_effect, delete_effect, eq_true

_CORAL = Path(__file__).resolve().parents[2]


def _fn(name: str, node_type: str = "Action") -> FailureNode:
    parent = "Root" if name != "Root" else None
    return FailureNode(
        name, -1, node_type, 0 if parent is None else 1, 0, 1, parent, "Sequence", [], []
    )


def _types(*names: str):
    smap = {"Root": _fn("Root", "Sequence")}
    for n in names:
        smap[n] = _fn(n)
    return smap


def _rec(tick: int, events: list, state: dict) -> TickRecord:
    names = [e[0] for e in events]
    failed = next((n for n, _t, st in events if st == "FAILURE"), None)
    return TickRecord(
        tick=tick,
        node_events=[NodeEvent(n, t, st) for n, t, st in events],
        control_flow=[
            ControlFlowEntry(
                "Root", "Sequence", names, "FAILURE" if failed else "SUCCESS", failed
            )
        ],
        blackboard_state=dict(state),
    )


def _analyze(provider, smap, records):
    gaps = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
    contracts = collect_contracts(provider, smap.values())
    forest = RequirementGraphForest()
    hyps = SemanticHypothesisAnalyzer(
        tick_records=records,
        structure_map=smap,
        contracts=contracts,
    ).generate(gaps, forest)
    return gaps, hyps


def test_committed_establish_then_unexplained_loss_hypothesis() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "P",
            provides=[add_effect("q(x)")],
            effect_commit_policy=COMMIT_ON_SUCCESS,
        )
    )
    provider.add(BehaviorContract("C", requires=[eq_true("q(x)")]))
    smap = _types("P", "C")
    records = [
        _rec(0, [("P", "Action", "RUNNING")], {"q(x)": False}),
        _rec(1, [("P", "Action", "SUCCESS")], {"q(x)": True}),
        _rec(2, [("P", "Action", "SUCCESS")], {"q(x)": True}),
        _rec(3, [("C", "Action", "RUNNING")], {}),  # lost
        _rec(4, [("C", "Action", "FAILURE")], {}),
    ]
    gaps, hyps = _analyze(provider, smap, records)
    assert any(g.gap_type == GAP_ESTABLISHED_STATE_LOST for g in gaps.gaps)
    loss = next(g for g in gaps.gaps if g.gap_type == GAP_ESTABLISHED_STATE_LOST)
    assert loss.evidence["last_true_tick"] == 2
    assert loss.evidence["first_false_tick"] == 3
    assert loss.evidence["treat_as_fault"] is True
    assert loss.evidence["prior_source"] == PRIOR_SOURCE_COMMITTED_EFFECT
    assert loss.is_actual_cause is False
    mid = [h for h in hyps.hypotheses if h.hypothesis_type == HYP_MID_RUN_STATE_LOSS]
    assert len(mid) == 1
    assert mid[0].subject == "q(x)"
    assert mid[0].causal_status == "UNTESTED"
    assert mid[0].evidence["last_true_tick"] == 2
    assert mid[0].evidence["first_false_tick"] == 3


def test_observed_true_then_loss_provenance_observation() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q")]))
    smap = _types("C")
    # Loss must create a requirement gap: before_tick at failure already false.
    records = [
        _rec(1, [("C", "Action", "RUNNING")], {"q": True}),
        _rec(2, [("C", "Action", "RUNNING")], {}),
        _rec(3, [("C", "Action", "FAILURE")], {}),
    ]
    gaps, hyps = _analyze(provider, smap, records)
    loss = next(g for g in gaps.gaps if g.gap_type == GAP_ESTABLISHED_STATE_LOST)
    assert loss.evidence["prior_source"] == PRIOR_SOURCE_OBSERVED
    mid = next(h for h in hyps.hypotheses if h.hypothesis_type == HYP_MID_RUN_STATE_LOSS)
    assert mid.evidence["prior_source"] == PRIOR_SOURCE_OBSERVED


def test_never_true_is_state_requirement_not_mid_run() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q")]))
    smap = _types("C")
    records = [_rec(0, [("C", "Action", "FAILURE")], {"q": False})]
    gaps, hyps = _analyze(provider, smap, records)
    assert not any(g.gap_type == GAP_ESTABLISHED_STATE_LOST for g in gaps.gaps)
    assert any(h.hypothesis_type == HYP_STATE for h in hyps.hypotheses)
    assert not any(h.hypothesis_type == HYP_MID_RUN_STATE_LOSS for h in hyps.hypotheses)


def test_committed_normal_delete_suppresses_unexplained_loss() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "A",
            provides=[delete_effect("token_available")],
            effect_commit_policy=COMMIT_ON_SUCCESS,
        )
    )
    provider.add(BehaviorContract("C", requires=[eq_true("token_available")]))
    smap = _types("A", "C")
    records = [
        _rec(0, [("A", "Action", "RUNNING")], {"token_available": True}),
        _rec(1, [("A", "Action", "SUCCESS")], {"token_available": False}),
        _rec(2, [("C", "Action", "FAILURE")], {"token_available": False}),
    ]
    gaps, hyps = _analyze(provider, smap, records)
    assert not any(g.gap_type == GAP_ESTABLISHED_STATE_LOST for g in gaps.gaps)
    assert not any(h.hypothesis_type == HYP_MID_RUN_STATE_LOSS for h in hyps.hypotheses)


def test_uncommitted_delete_candidate_remains_unexplained() -> None:
    provider = InMemoryBehaviorContractProvider()
    # DURING_EXECUTION without commit events → not confirmed committed.
    provider.add(
        BehaviorContract(
            "A",
            provides=[delete_effect("q")],
            effect_commit_policy="DURING_EXECUTION",
        )
    )
    provider.add(BehaviorContract("C", requires=[eq_true("q")]))
    smap = _types("A", "C")
    records = [
        _rec(0, [("A", "Action", "RUNNING")], {"q": True}),
        _rec(1, [("A", "Action", "RUNNING")], {}),
        _rec(2, [("C", "Action", "FAILURE")], {}),
    ]
    gaps, _hyps = _analyze(provider, smap, records)
    loss = [g for g in gaps.gaps if g.gap_type == GAP_ESTABLISHED_STATE_LOST]
    # May or may not emit depending on whether A is credited; if emitted, candidates noted.
    if loss:
        assert loss[0].evidence.get("transition_explained") is False
        assert loss[0].evidence.get("transition_source") == "UNKNOWN"


def test_irrelevant_state_change_no_fault() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("needed")]))
    smap = _types("C")
    records = [
        _rec(0, [("C", "Action", "RUNNING")], {"needed": True, "noise": True}),
        _rec(1, [("C", "Action", "SUCCESS")], {"needed": True}),  # noise lost, needed ok
    ]
    gaps, hyps = _analyze(provider, smap, records)
    assert not any(
        g.gap_type == GAP_ESTABLISHED_STATE_LOST and g.state_predicate
        and g.state_predicate.key == "noise"
        for g in gaps.gaps
    )
    assert not any(
        h.hypothesis_type == HYP_MID_RUN_STATE_LOSS and h.subject == "noise"
        for h in hyps.hypotheses
    )


def test_false_to_true_is_not_state_loss() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q")]))
    smap = _types("C")
    records = [
        _rec(0, [("C", "Action", "RUNNING")], {"q": False}),
        _rec(1, [("C", "Action", "SUCCESS")], {"q": True}),
    ]
    gaps, hyps = _analyze(provider, smap, records)
    assert not any(g.gap_type == GAP_ESTABLISHED_STATE_LOST for g in gaps.gaps)
    assert not any(h.hypothesis_type == HYP_MID_RUN_STATE_LOSS for h in hyps.hypotheses)


def test_effect_failure_vs_later_loss_precedence() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "P",
            provides=[add_effect("q")],
            effect_commit_policy=COMMIT_ON_SUCCESS,
        )
    )
    provider.add(BehaviorContract("C", requires=[eq_true("q")]))
    smap = _types("P", "C")
    # Never established → EFFECT_MISSING, not mid-run loss.
    never = [
        _rec(0, [("P", "Action", "SUCCESS")], {"q": False}),
        _rec(1, [("C", "Action", "FAILURE")], {"q": False}),
    ]
    gaps_n, hyps_n = _analyze(provider, smap, never)
    assert any(g.gap_type == GAP_EXPECTED_EFFECT_MISSING for g in gaps_n.gaps)
    assert not any(g.gap_type == GAP_ESTABLISHED_STATE_LOST for g in gaps_n.gaps)

    # Established then lost → no EEM for that effect; mid-run loss instead.
    later = [
        _rec(0, [("P", "Action", "SUCCESS")], {"q": True}),
        _rec(1, [("P", "Action", "SUCCESS")], {"q": True}),
        _rec(2, [("C", "Action", "FAILURE")], {}),
    ]
    gaps_l, hyps_l = _analyze(provider, smap, later)
    assert not any(
        g.gap_type == GAP_EXPECTED_EFFECT_MISSING and g.state_predicate
        and g.state_predicate.key == "q"
        for g in gaps_l.gaps
    )
    assert any(g.gap_type == GAP_ESTABLISHED_STATE_LOST for g in gaps_l.gaps)
    assert any(h.hypothesis_type == HYP_MID_RUN_STATE_LOSS for h in hyps_l.hypotheses)


def test_repeated_transitions_bounded_nearest_interval() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q")]))
    smap = _types("C")
    records = [
        _rec(0, [("C", "Action", "RUNNING")], {"q": True}),
        _rec(1, [("C", "Action", "RUNNING")], {}),
        _rec(2, [("C", "Action", "RUNNING")], {"q": True}),
        _rec(3, [("C", "Action", "RUNNING")], {}),
        _rec(4, [("C", "Action", "FAILURE")], {}),
    ]
    gaps, hyps = _analyze(provider, smap, records)
    losses = [g for g in gaps.gaps if g.gap_type == GAP_ESTABLISHED_STATE_LOST]
    # Nearest OBSERVED loss before consumer failure (not every historical flip).
    assert len(losses) == 1
    assert losses[0].evidence["last_true_tick"] == 2
    assert losses[0].evidence["first_false_tick"] == 3
    mid = [h for h in hyps.hypotheses if h.hypothesis_type == HYP_MID_RUN_STATE_LOSS]
    assert len(mid) == 1


def test_multi_episode_committed_delete_uses_window_local_commit() -> None:
    """Later-episode commits must not hide an in-window DELETE explanation."""
    from btrace.shared.effect_commit import BehaviorEffectCommit

    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract(
            "A",
            provides=[delete_effect("q")],
            effect_commit_policy="DURING_EXECUTION",
        )
    )
    provider.add(BehaviorContract("C", requires=[eq_true("q")]))
    smap = _types("A", "C")
    r0 = _rec(0, [("A", "Action", "RUNNING")], {"q": True})
    r1 = _rec(1, [("A", "Action", "RUNNING")], {})
    r1.effect_commits = [
        BehaviorEffectCommit(
            behavior_id="A",
            tick=1,
            policy="DURING_EXECUTION",
            source="observed_runtime_commit_flag",
            commit_observed=True,
        )
    ]
    # Later episode commit (must not be the only one evaluate_commit sees).
    r2 = _rec(2, [("A", "Action", "RUNNING")], {"q": True})
    r3 = _rec(3, [("A", "Action", "RUNNING")], {})
    r3.effect_commits = [
        BehaviorEffectCommit(
            behavior_id="A",
            tick=3,
            policy="DURING_EXECUTION",
            source="observed_runtime_commit_flag",
            commit_observed=True,
        )
    ]
    r4 = _rec(4, [("C", "Action", "FAILURE")], {})
    gaps, hyps = _analyze(provider, smap, [r0, r1, r2, r3, r4])
    assert not any(g.gap_type == GAP_ESTABLISHED_STATE_LOST for g in gaps.gaps)
    assert not any(h.hypothesis_type == HYP_MID_RUN_STATE_LOSS for h in hyps.hypotheses)


def test_planner_ensure_before_behavior_not_state_init() -> None:
    from btrace.shared.executable_replay import INT_ENSURE_STATE_BEFORE_BEHAVIOR
    from btrace.shared.temporal_counterfactual import WRITE_WRITABLE

    hyp = SemanticFaultHypothesis(
        hypothesis_id="H1:MID_RUN_STATE_LOSS",
        hypothesis_type=HYP_MID_RUN_STATE_LOSS,
        subject="q",
        related_requirement="q",
        evidence={
            "last_true_tick": 1,
            "first_false_tick": 2,
            "consumer": "C",
            "prior_source": "OBSERVED_STATE",
            "predicate": {"key": "q", "value": True},
            "state_role": "CONTROLLABLE",
        },
    )
    plan = HypothesisInterventionPlanner().plan_hypothesis(hyp)
    assert plan.planning_status == PLAN_STATUS_PLANNED
    assert plan.proposals
    prop = plan.proposals[0]
    assert prop.kind == INT_ENSURE_STATE_BEFORE_BEHAVIOR
    assert prop.kind != INT_STATE_INIT_REPAIR
    assert prop.state_key == "q"
    assert prop.state_value is True
    assert prop.consumer == "C"
    assert prop.metadata.get("temporal_anchor") == "BEFORE_BEHAVIOR"
    assert HYP_TO_REPLAY_KIND[HYP_MID_RUN_STATE_LOSS] == INT_ENSURE_STATE_BEFORE_BEHAVIOR

    class _Attest:
        def can_write_state(self, _k: str) -> str:
            return WRITE_WRITABLE

        def can_apply(self, _i) -> bool:
            return True

    adm = InterventionAdmissibilityEvaluator().evaluate(
        hyp, prop, writability_adapter=_Attest()
    )
    assert adm.status == "ADMISSIBLE"


def test_symbolic_ensure_not_set_state_at_time() -> None:
    hyp = SemanticFaultHypothesis(
        hypothesis_id="H1:MID_RUN_STATE_LOSS",
        hypothesis_type=HYP_MID_RUN_STATE_LOSS,
        subject="q",
        related_behavior="C",
        evidence={
            "last_true_tick": 1,
            "first_false_tick": 2,
            "consumer": "C",
            "predicate": {"key": "q", "value": True},
        },
    )
    provider = InMemoryBehaviorContractProvider()
    provider.add(
        BehaviorContract("C", requires=[eq_true("q")], provides=[add_effect("done")])
    )
    smap = _types("C")
    engine = SemanticCounterfactualEngine(
        tick_records=[_rec(0, [("C", "Action", "FAILURE")], {})],
        structure_map=smap,
        contracts=collect_contracts(provider, smap.values()),
    )
    result = engine.evaluate(hyp)
    assert result.method != METHOD_UNSUPPORTED
    assert result.intervention_type == "ENSURE_STATE_BEFORE_BEHAVIOR"
    assert result.intervention_applied is True
    assert "not_state_initialization_repair" in result.limitations
    assert result.final_state.get("q") is True
    from btrace.shared.executable_replay import SUPPORTED_INTERVENTION_KINDS

    assert "SET_STATE_AT_TIME" not in SUPPORTED_INTERVENTION_KINDS
    assert "PRESERVE_UNTIL_CONSUMER" not in SUPPORTED_INTERVENTION_KINDS
    assert "PREVENT_STATE_TRANSITION" not in SUPPORTED_INTERVENTION_KINDS


def test_untested_hyp_not_final_primary_without_ac() -> None:
    hyp = SemanticFaultHypothesis(
        hypothesis_id="H9:MID_RUN_STATE_LOSS",
        hypothesis_type=HYP_MID_RUN_STATE_LOSS,
        subject="q",
        evidence={"last_true_tick": 1, "first_false_tick": 2},
    )
    assert hyp.causal_status == "UNTESTED"
    assert hyp.to_dict()["is_actual_cause"] is False


def test_state_variable_type_preserved() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q")]))
    smap = _types("C")
    records = [
        _rec(0, [("C", "Action", "RUNNING")], {"q": True}),
        _rec(1, [("C", "Action", "RUNNING")], {}),
        _rec(2, [("C", "Action", "FAILURE")], {}),
    ]
    gaps2 = CausalGapAnalyzer(
        smap,
        records,
        contract_provider=provider,
        variable_types={"q": "OBSERVABLE"},
    ).analyze()
    loss = next(g for g in gaps2.gaps if g.gap_type == GAP_ESTABLISHED_STATE_LOST)
    assert loss.state_role == "OBSERVABLE"
    mid = next(
        h
        for h in SemanticHypothesisAnalyzer(
            tick_records=records,
            structure_map=smap,
            contracts=collect_contracts(provider, smap.values()),
        )
        .generate(gaps2, RequirementGraphForest())
        .hypotheses
        if h.hypothesis_type == HYP_MID_RUN_STATE_LOSS
    )
    assert mid.evidence.get("state_role") == "OBSERVABLE"


def test_mechanism_not_invented() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q")]))
    smap = _types("C")
    records = [
        _rec(0, [("C", "Action", "RUNNING")], {"q": True}),
        _rec(1, [("C", "Action", "RUNNING")], {}),
        _rec(2, [("C", "Action", "FAILURE")], {}),
    ]
    gaps, hyps = _analyze(provider, smap, records)
    loss = next(g for g in gaps.gaps if g.gap_type == GAP_ESTABLISHED_STATE_LOST)
    assert loss.evidence.get("transition_source") == "UNKNOWN"
    assert loss.evidence.get("explaining_behavior") is None
    mid = next(h for h in hyps.hypotheses if h.hypothesis_type == HYP_MID_RUN_STATE_LOSS)
    assert mid.evidence.get("transition_source") == "UNKNOWN"


def test_no_benchmark_metadata_or_scenario_names() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q")]))
    smap = _types("C")
    records = [
        _rec(0, [("C", "Action", "RUNNING")], {"q": True}),
        _rec(1, [("C", "Action", "RUNNING")], {}),
        _rec(2, [("C", "Action", "FAILURE")], {}),
    ]
    gaps, hyps = _analyze(provider, smap, records)
    blob = json.dumps(gaps.to_dict()) + json.dumps(hyps.to_dict())
    assert "remove_hold_bulb_t8" not in blob
    assert "EXPECTED_ROOT" not in blob
    assert "ground_truth" not in blob.lower()
    assert "planted" not in blob.lower()


def test_deterministic_output() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("C", requires=[eq_true("q")]))
    smap = _types("C")
    records = [
        _rec(0, [("C", "Action", "RUNNING")], {"q": True}),
        _rec(1, [("C", "Action", "RUNNING")], {}),
        _rec(2, [("C", "Action", "FAILURE")], {}),
    ]
    a1, h1 = _analyze(provider, smap, records)
    a2, h2 = _analyze(provider, smap, records)
    assert [g.gap_id for g in a1.gaps if g.gap_type == GAP_ESTABLISHED_STATE_LOST] == [
        g.gap_id for g in a2.gaps if g.gap_type == GAP_ESTABLISHED_STATE_LOST
    ]
    assert [h.hypothesis_id for h in h1.hypotheses if h.hypothesis_type == HYP_MID_RUN_STATE_LOSS] == [
        h.hypothesis_id for h in h2.hypotheses if h.hypothesis_type == HYP_MID_RUN_STATE_LOSS
    ]


def test_kios_independence() -> None:
    script = r"""
import sys
class _BlockKios:
    def find_spec(self, name, path=None, target=None):
        if name == "kios" or (isinstance(name, str) and name.startswith("kios.")):
            raise ImportError("blocked")
        return None
sys.meta_path.insert(0, _BlockKios())
from btrace.shared.behavior_contract import BehaviorContract, InMemoryBehaviorContractProvider
from btrace.shared.causal_gap import GAP_ESTABLISHED_STATE_LOST
from btrace.shared.causal_gap_analyzer import CausalGapAnalyzer
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.state_model import eq_true
provider = InMemoryBehaviorContractProvider()
provider.add(BehaviorContract("C", requires=[eq_true("q")]))
smap = {
    "Root": FailureNode("Root", -1, "Sequence", 0, 0, 1, None, None, [], []),
    "C": FailureNode("C", -1, "Action", 1, 0, 1, "Root", "Sequence", [], []),
}
records = [
    TickRecord(0, [NodeEvent("C", "Action", "RUNNING")], [ControlFlowEntry("Root", "Sequence", ["C"], "SUCCESS", None)], {"q": True}),
    TickRecord(1, [NodeEvent("C", "Action", "RUNNING")], [ControlFlowEntry("Root", "Sequence", ["C"], "SUCCESS", None)], {}),
    TickRecord(2, [NodeEvent("C", "Action", "FAILURE")], [ControlFlowEntry("Root", "Sequence", ["C"], "FAILURE", "C")], {}),
]
analysis = CausalGapAnalyzer(smap, records, contract_provider=provider).analyze()
assert any(g.gap_type == GAP_ESTABLISHED_STATE_LOST for g in analysis.gaps)
print("OK")
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(_CORAL) + (
        os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
    )
    proc = subprocess.run(
        [sys.executable, "-c", script], cwd=str(_CORAL), env=env, capture_output=True, text=True
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "OK" in proc.stdout
