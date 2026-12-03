"""Phase 13: executable replay validation (generic, no KIOS)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Optional

from btrace.runner import BTRACERunner
from btrace.shared.behavior_contract import BehaviorContract, InMemoryBehaviorContractProvider
from btrace.shared.causal_evidence import (
    EVIDENCE_EXECUTABLE,
    EVIDENCE_MULTI_STEP_CONTRACT,
    SOURCE_SEMANTIC,
    CausalEvidenceEntry,
    CausalEvidenceLedger,
    CausalEvidenceReconciler,
)
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.executable_replay import (
    INIT_UNVERIFIED,
    INT_INSERT_BEHAVIOR,
    INT_REBIND_PARAMETER,
    OUTCOME_FAILURE,
    OUTCOME_SUCCESS,
    REC_SYMBOLIC_REPLAY_CONTRADICTED,
    VAL_CONFIRMS,
    VAL_CONTRADICTS,
    VAL_INCONCLUSIVE,
    VAL_UNSUPPORTED,
    CounterfactualReplayRequest,
    ExecutableReplayAnalyzer,
    InMemoryCounterfactualExecutor,
    ReplayIntervention,
    translate_entry_to_intervention,
)
from btrace.shared.semantic_causality import (
    EVIDENCE_CONTRACT,
    VAR_BEHAVIOR_PARAMETER,
    VAR_BEHAVIOR_PRESENCE,
    VAR_BEHAVIOR_OUTCOME,
    SemanticActualCauseAnalysis,
    SemanticActualCauseResult,
    SemanticCausalVariable,
)
from btrace.shared.semantic_fault import HYP_EXECUTION, HYP_MISSING, HYP_PARAM, SemanticFaultHypothesis
from btrace.shared.state_model import eq_true

_CORAL = Path(__file__).resolve().parents[2]


def _fn(name: str, node_type: str = "Action", parent: Optional[str] = "Root") -> FailureNode:
    return FailureNode(name, -1, node_type, 0 if parent is None else 1, 0, 1, parent, "Sequence", [], [])


def _var(vid: str, vtype: str, subject: str, actual: object = False) -> SemanticCausalVariable:
    return SemanticCausalVariable(
        variable_id=vid,
        variable_type=vtype,
        subject=subject,
        actual_value=actual,
        counterfactual_value=True,
        ac1_supported=True,
    )


def _sem(hid: str, variables: list, *, hyp_type: str, evidence: str = EVIDENCE_CONTRACT) -> SemanticActualCauseResult:
    return SemanticActualCauseResult(
        hypothesis_id=hid,
        hypothesis_type=hyp_type,
        causal_variables=variables,
        ac1_passed=True,
        ac2_passed=True,
        ac3_passed=True,
        is_actual_cause=True,
        causal_status="ACTUAL_CAUSE",
        minimal_cause_set=[v.variable_id for v in variables],
        minimal_cause_sets=[[v.variable_id for v in variables]],
        evidence_method=evidence,
        eligibility="eligible",
    )


def _entry_from_sem(row: SemanticActualCauseResult) -> CausalEvidenceLedger:
    ledger = CausalEvidenceReconciler().build([], SemanticActualCauseAnalysis(results=[row]))
    return ledger


def test_replay_confirms_without_rewriting_actual_cause() -> None:
    var = _var("Present(B)", VAR_BEHAVIOR_PRESENCE, "B")
    ledger = _entry_from_sem(_sem("Hmiss", [var], hyp_type=HYP_MISSING))
    entry = ledger.entries[0]
    assert entry.actual_cause is True
    executor = InMemoryCounterfactualExecutor(outcomes_by_kind={INT_INSERT_BEHAVIOR: OUTCOME_SUCCESS})
    analysis = ExecutableReplayAnalyzer(
        executor,
        original_mission_outcome=OUTCOME_FAILURE,
        initial_state={"q": False},
        counterfactuals_by_id={
            "Hmiss": {"insertion_before": "C", "counterfactual_binding": {"name": "B"}},
        },
    ).analyze(ledger)
    assert analysis.results[0].replay_validation == VAL_CONFIRMS
    assert entry.actual_cause is True
    assert entry.ac1 is True and entry.ac2 is True and entry.ac3 is True
    assert EVIDENCE_EXECUTABLE in entry.provenance
    assert entry.evidence_method == EVIDENCE_MULTI_STEP_CONTRACT or entry.evidence_method == "CONTRACT_SIMULATION"
    assert analysis.metrics["replay_confirmed"] == 1


def test_missing_behavior_insert_before_consumer() -> None:
    var = _var("Present(B)", VAR_BEHAVIOR_PRESENCE, "B")
    ledger = _entry_from_sem(_sem("Hmiss", [var], hyp_type=HYP_MISSING))
    executor = InMemoryCounterfactualExecutor()
    ExecutableReplayAnalyzer(
        executor,
        original_mission_outcome=OUTCOME_FAILURE,
        initial_state={"q": False},
        counterfactuals_by_id={
            "Hmiss": {"insertion_before": "C", "counterfactual_binding": {"name": "B"}},
        },
    ).analyze(ledger)
    req = executor.last_request
    assert req is not None
    assert req.intervention.kind == INT_INSERT_BEHAVIOR
    assert req.intervention.insertion_before == "C"
    assert req.intervention.binding.get("name") == "B"
    assert ledger.entries[0].replay_validation == VAL_CONFIRMS
    assert ledger.entries[0].metadata["replay"]["insertion_context"]["insertion_before"] == "C"


def test_parameter_replay_preserves_unrelated_params() -> None:
    var = _var("Parameter(B,x)", VAR_BEHAVIOR_PARAMETER, "B")
    var.parameter_name = "x"
    var.actual_value = "a"
    var.counterfactual_value = "b"
    ledger = _entry_from_sem(_sem("Hparam", [var], hyp_type=HYP_PARAM))
    executor = InMemoryCounterfactualExecutor()
    ExecutableReplayAnalyzer(
        executor,
        original_mission_outcome=OUTCOME_FAILURE,
        initial_state={"ok": True},
        counterfactuals_by_id={
            "Hparam": {
                "counterfactual_binding": {"x": "b", "y": "keep"},
                "observed_binding": {"x": "a", "y": "keep"},
            }
        },
    ).analyze(ledger)
    req = executor.last_request
    assert req is not None
    assert req.intervention.kind == INT_REBIND_PARAMETER
    assert req.intervention.observed_binding.get("y") == "keep"
    assert req.intervention.parameters.get("x") == "b" or req.intervention.binding.get("x") == "b"
    assert ledger.entries[0].replay_validation == VAL_CONFIRMS


def test_replay_contradicts_keeps_phase11_actual_cause() -> None:
    var = _var("BehaviorOutcome(B)", VAR_BEHAVIOR_OUTCOME, "B", "FAILURE")
    ledger = _entry_from_sem(_sem("Hexec", [var], hyp_type=HYP_EXECUTION))
    entry = ledger.entries[0]
    assert entry.actual_cause is True
    executor = InMemoryCounterfactualExecutor(
        outcomes_by_kind={k: OUTCOME_FAILURE for k in ("REMOVE_EXECUTION_FAULT",)}
    )
    analysis = ExecutableReplayAnalyzer(
        executor,
        original_mission_outcome=OUTCOME_FAILURE,
        initial_state={"world": 1},
    ).analyze(ledger)
    result = analysis.results[0]
    assert result.replay_validation == VAL_CONTRADICTS
    assert result.symbolic_replay_conflict is True
    assert entry.actual_cause is True
    assert entry.ac1 is True
    assert entry.symbolic_replay_conflict is True
    assert entry.metadata.get("reconciliation_status") == REC_SYMBOLIC_REPLAY_CONTRADICTED
    assert EVIDENCE_EXECUTABLE not in entry.provenance


def test_replay_inconclusive_timeout_and_unverified_state() -> None:
    var = _var("Present(B)", VAR_BEHAVIOR_PRESENCE, "B")
    ledger = _entry_from_sem(_sem("Hmiss", [var], hyp_type=HYP_MISSING))
    executor = InMemoryCounterfactualExecutor(
        initial_equivalence=INIT_UNVERIFIED,
        require_initial_state=True,
    )
    analysis = ExecutableReplayAnalyzer(
        executor,
        original_mission_outcome=OUTCOME_FAILURE,
        initial_state=None,
        counterfactuals_by_id={"Hmiss": {"insertion_before": "C", "counterfactual_binding": {"name": "B"}}},
    ).analyze(ledger)
    assert analysis.results[0].replay_validation == VAL_INCONCLUSIVE
    assert ledger.entries[0].actual_cause is True


def test_unsupported_intervention() -> None:
    var = _var("Present(B)", VAR_BEHAVIOR_PRESENCE, "B")
    ledger = _entry_from_sem(_sem("Hmiss", [var], hyp_type=HYP_MISSING))
    executor = InMemoryCounterfactualExecutor(unsupported_kinds={INT_INSERT_BEHAVIOR})
    analysis = ExecutableReplayAnalyzer(
        executor,
        original_mission_outcome=OUTCOME_FAILURE,
        initial_state={"q": False},
        counterfactuals_by_id={"Hmiss": {"insertion_before": "C", "counterfactual_binding": {"name": "B"}}},
    ).analyze(ledger)
    assert analysis.results[0].replay_validation == VAL_UNSUPPORTED
    assert ledger.entries[0].actual_cause is True


def test_no_executor_skips_replay() -> None:
    ledger = CausalEvidenceLedger()
    analysis = ExecutableReplayAnalyzer(executor=None).analyze(ledger)
    assert analysis.analysis_available is False
    assert analysis.metrics["replay_candidates"] == 0


def test_hp_and_root_cause_unchanged_with_replay() -> None:
    provider = InMemoryBehaviorContractProvider()
    provider.add(BehaviorContract("A", requires=[eq_true("q1")], metadata={"semantic_role": "MECHANISM"}))
    smap = {
        "Root": FailureNode("Root", -1, "Sequence", 0, 0, 1, None, None, [], []),
        "A": FailureNode("A", -1, "Action", 1, 0, 1, "Root", "Sequence", [], []),
    }
    records = [
        TickRecord(
            tick=0,
            node_events=[NodeEvent("A", "Action", "FAILURE"), NodeEvent("Root", "Sequence", "FAILURE")],
            control_flow=[ControlFlowEntry("Root", "Sequence", ["A"], "FAILURE", "A")],
            blackboard_state={"q1": False},
        )
    ]
    executor = InMemoryCounterfactualExecutor()
    without = BTRACERunner().run(records, smap, root_node_name="Root", behavior_contract_provider=provider)
    with_rep = BTRACERunner().run(
        records,
        smap,
        root_node_name="Root",
        behavior_contract_provider=provider,
        counterfactual_executor=executor,
    )
    assert [(r.ac1_passed, r.ac2_passed, r.responsibility, r.is_actual_cause) for r in without.causality_results] == [
        (r.ac1_passed, r.ac2_passed, r.responsibility, r.is_actual_cause) for r in with_rep.causality_results
    ]
    assert without.explanation.root_cause == with_rep.explanation.root_cause
    assert with_rep.executable_replay is not None
    assert with_rep.executable_replay.get("consumed_by_root_selection") is False
    left = without.semantic_actual_causes or {}
    right = with_rep.semantic_actual_causes or {}
    assert [(r.get("hypothesis_id"), r.get("is_actual_cause"), r.get("ac1_passed"), r.get("ac2_passed"), r.get("ac3_passed"))
            for r in left.get("results") or []] == [
        (r.get("hypothesis_id"), r.get("is_actual_cause"), r.get("ac1_passed"), r.get("ac2_passed"), r.get("ac3_passed"))
        for r in right.get("results") or []
    ]


def test_translate_does_not_use_planted_restore() -> None:
    entry = CausalEvidenceEntry(
        cause_id="semantic:H8",
        source=SOURCE_SEMANTIC,
        actual_cause=True,
        evidence_method=EVIDENCE_MULTI_STEP_CONTRACT,
        hypothesis_id="H8",
        subject="B",
        causal_variables=[{"variable_type": VAR_BEHAVIOR_PRESENCE, "subject": "B"}],
        metadata={"hypothesis_type": HYP_MISSING},
        needs_stronger_validation=True,
    )
    intervention = translate_entry_to_intervention(
        entry,
        hypotheses={"H8": SemanticFaultHypothesis("H8", HYP_MISSING, subject="B", related_behavior="B", proposed_binding={"p": "1"})},
        counterfactual_by_id={"H8": {"insertion_before": "C", "counterfactual_binding": {"p": "1"}}},
    )
    assert intervention.kind == INT_INSERT_BEHAVIOR
    assert intervention.metadata.get("inferred_not_planted_restore") is True
    assert intervention.binding == {"p": "1"}


def test_core_replay_runs_with_kios_blocked() -> None:
    script = r"""
import sys
class _BlockKios:
    def find_spec(self, name, path=None, target=None):
        if name == "kios" or (isinstance(name, str) and name.startswith("kios.")):
            raise ImportError("blocked")
        return None
sys.meta_path.insert(0, _BlockKios())
from btrace.shared.executable_replay import (
    ExecutableReplayAnalyzer,
    InMemoryCounterfactualExecutor,
    INT_INSERT_BEHAVIOR,
    OUTCOME_SUCCESS,
    VAL_CONFIRMS,
)
from btrace.shared.causal_evidence import CausalEvidenceEntry, CausalEvidenceLedger, EVIDENCE_MULTI_STEP_CONTRACT, SOURCE_SEMANTIC
from btrace.shared.semantic_causality import VAR_BEHAVIOR_PRESENCE
from btrace.shared.semantic_fault import HYP_MISSING
entry = CausalEvidenceEntry(
    cause_id="semantic:H",
    source=SOURCE_SEMANTIC,
    actual_cause=True,
    ac1=True, ac2=True, ac3=True,
    evidence_method=EVIDENCE_MULTI_STEP_CONTRACT,
    hypothesis_id="H",
    subject="B",
    needs_stronger_validation=True,
    causal_variables=[{"variable_type": VAR_BEHAVIOR_PRESENCE, "subject": "B"}],
    metadata={"hypothesis_type": HYP_MISSING},
)
ledger = CausalEvidenceLedger(entries=[entry], needs_stronger_validation=[entry.cause_id])
ex = InMemoryCounterfactualExecutor(outcomes_by_kind={INT_INSERT_BEHAVIOR: OUTCOME_SUCCESS})
analysis = ExecutableReplayAnalyzer(
    ex,
    original_mission_outcome="FAILURE",
    initial_state={"x": 1},
    counterfactuals_by_id={"H": {"insertion_before": "C", "counterfactual_binding": {"name": "B"}}},
).analyze(ledger)
assert analysis.results[0].replay_validation == VAL_CONFIRMS
assert entry.actual_cause is True
print("OK")
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(_CORAL)
    proc = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, env=env, check=False)
    assert proc.returncode == 0, proc.stderr
    assert "OK" in proc.stdout
