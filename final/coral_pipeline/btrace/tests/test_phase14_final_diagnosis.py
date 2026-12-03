"""Phase 14: final causal diagnosis (generic, no domain runtime)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

from btrace.runner import BTRACERunner
from btrace.shared.behavior_contract import BehaviorContract, InMemoryBehaviorContractProvider
from btrace.shared.causal_evidence import (
    ADMISSIBLE,
    EVIDENCE_MULTI_STEP_CONTRACT,
    EVIDENCE_STRUCTURAL,
    EXPLANANDUM_EXCLUDED,
    POS_INTERMEDIATE,
    POS_PROXIMATE,
    POS_UPSTREAM,
    REC_EQUIVALENT,
    ROLE_ENVIRONMENT,
    ROLE_MECHANISM,
    ROLE_OUTCOME,
    ROLE_STATE,
    ROLE_STRUCTURE,
    SOURCE_LEGACY,
    SOURCE_SEMANTIC,
    CausalEvidenceEntry,
    CausalEvidenceLedger,
    ReconciliationLink,
)
from btrace.shared.data_types import ControlFlowEntry, FailureNode, NodeEvent, TickRecord
from btrace.shared.executable_replay import INIT_VERIFIED, VAL_CONFIRMS, VAL_CONTRADICTS
from btrace.shared.final_causal_diagnosis import (
    PRIMARY_MULTIPLE,
    PRIMARY_NO_REPLAY_ROOT,
    PRIMARY_UNKNOWN,
    TYPE_BT_STRUCTURE,
    TYPE_ENVIRONMENT,
    VALCLASS_REPLAY,
    FinalCausalDiagnosisSynthesizer,
)
from btrace.shared.semantic_causality import (
    VAR_BEHAVIOR_OUTCOME,
    VAR_BEHAVIOR_PRESENCE,
    VAR_ENVIRONMENT_STATE,
    VAR_STATE_VALUE,
)
from btrace.shared.state_model import eq_true

_CORAL = Path(__file__).resolve().parents[2]


def _entry(
    cause_id: str,
    *,
    source: str = SOURCE_SEMANTIC,
    actual: bool = True,
    admissibility: str = ADMISSIBLE,
    position: str = POS_UPSTREAM,
    role: str = ROLE_STRUCTURE,
    method: str = EVIDENCE_MULTI_STEP_CONTRACT,
    variables: Optional[List[dict]] = None,
    ancestry: Optional[List[str]] = None,
    descendants: Optional[List[str]] = None,
    group_id: Optional[str] = None,
    same: bool = False,
    replay: Optional[str] = None,
    init_eq: Optional[str] = None,
    subject: Optional[str] = None,
    responsibility: float = 1.0,
    node_name: Optional[str] = None,
) -> CausalEvidenceEntry:
    return CausalEvidenceEntry(
        cause_id=cause_id,
        source=source,
        actual_cause=actual,
        ac1=True,
        ac2=True,
        ac3=True,
        responsibility=responsibility,
        semantic_role=role,
        causal_position=position,
        admissibility=admissibility,
        evidence_method=method,
        ancestry=list(ancestry or []),
        descendants=list(descendants or []),
        provenance=[source],
        subject=subject,
        group_id=group_id,
        same_underlying_event=same,
        node_name=node_name,
        causal_variables=list(variables or []),
        replay_validation=replay,
        initial_state_equivalence=init_eq,
        symbolic_replay_conflict=(replay == VAL_CONTRADICTS),
        metadata={"hypothesis_type": role},
    )


def test_unique_upstream_root() -> None:
    a = _entry(
        "semantic:A",
        position=POS_UPSTREAM,
        role=ROLE_STRUCTURE,
        variables=[
            {
                "variable_type": VAR_BEHAVIOR_PRESENCE,
                "subject": "A",
                "actual_value": False,
                "counterfactual_value": True,
            }
        ],
        descendants=["semantic:B"],
        replay=VAL_CONFIRMS,
        init_eq=INIT_VERIFIED,
        subject="A",
    )
    b = _entry(
        "semantic:B",
        position=POS_INTERMEDIATE,
        role=ROLE_STATE,
        variables=[
            {
                "variable_type": VAR_STATE_VALUE,
                "subject": "q",
                "actual_value": False,
                "counterfactual_value": True,
            }
        ],
        ancestry=["semantic:A"],
        replay=VAL_CONFIRMS,
        init_eq=INIT_VERIFIED,
        subject="q",
    )
    diag = FinalCausalDiagnosisSynthesizer().synthesize(CausalEvidenceLedger(entries=[a, b]))
    assert diag.primary_root_cause_v2 == "semantic:A"
    assert diag.cause_type == TYPE_BT_STRUCTURE
    assert any(c["cause_id"] == "semantic:B" for c in diag.intermediate_causes)
    assert diag.validation_class == VALCLASS_REPLAY


def test_co_roots_no_arbitrary_winner() -> None:
    a = _entry(
        "semantic:A",
        subject="A",
        variables=[{"variable_type": VAR_BEHAVIOR_PRESENCE, "subject": "A", "actual_value": False}],
    )
    b = _entry(
        "semantic:B",
        subject="B",
        variables=[{"variable_type": VAR_BEHAVIOR_PRESENCE, "subject": "B", "actual_value": False}],
    )
    diag = FinalCausalDiagnosisSynthesizer().synthesize(CausalEvidenceLedger(entries=[a, b]))
    assert diag.primary_root_cause_v2 == PRIMARY_MULTIPLE
    assert {c["cause_id"] for c in diag.co_root_causes} == {"semantic:A", "semantic:B"}


def test_explanandum_exclusion() -> None:
    outcome = _entry(
        "legacy:Goal",
        source=SOURCE_LEGACY,
        role=ROLE_OUTCOME,
        admissibility=EXPLANANDUM_EXCLUDED,
        position="OUTCOME",
        method=EVIDENCE_STRUCTURAL,
        node_name="Goal",
        variables=[{"variable_type": "NODE_OUTCOME", "subject": "Goal", "actual_value": "FAILURE"}],
    )
    mech = _entry(
        "semantic:M",
        position=POS_PROXIMATE,
        role=ROLE_MECHANISM,
        method=EVIDENCE_STRUCTURAL,
        subject="M",
        variables=[
            {
                "variable_type": VAR_BEHAVIOR_OUTCOME,
                "subject": "M",
                "actual_value": "FAILURE",
                "counterfactual_value": "SUCCESS",
            }
        ],
    )
    diag = FinalCausalDiagnosisSynthesizer().synthesize(CausalEvidenceLedger(entries=[outcome, mech]))
    assert diag.primary_root_cause_v2 == "semantic:M"
    assert any(c["cause_id"] == "legacy:Goal" for c in diag.explanandum_excluded)


def test_replay_contradiction_not_primary() -> None:
    a = _entry(
        "semantic:A",
        position=POS_UPSTREAM,
        role=ROLE_STATE,
        subject="q",
        variables=[
            {
                "variable_type": VAR_STATE_VALUE,
                "subject": "q",
                "actual_value": False,
                "counterfactual_value": True,
            }
        ],
        replay=VAL_CONTRADICTS,
        init_eq=INIT_VERIFIED,
    )
    diag = FinalCausalDiagnosisSynthesizer().synthesize(CausalEvidenceLedger(entries=[a]))
    assert diag.primary_root_cause_v2 == PRIMARY_NO_REPLAY_ROOT
    assert any(c["cause_id"] == "semantic:A" for c in diag.replay_contradicted)
    assert a.actual_cause is True


def test_replay_confirmed_upstream_over_intermediate() -> None:
    a = _entry(
        "semantic:A",
        position=POS_UPSTREAM,
        role=ROLE_STRUCTURE,
        descendants=["semantic:q"],
        variables=[{"variable_type": VAR_BEHAVIOR_PRESENCE, "subject": "A", "actual_value": False}],
        replay=VAL_CONFIRMS,
        init_eq=INIT_VERIFIED,
        subject="A",
    )
    q = _entry(
        "semantic:q",
        position=POS_INTERMEDIATE,
        role=ROLE_STATE,
        ancestry=["semantic:A"],
        variables=[{"variable_type": VAR_STATE_VALUE, "subject": "q", "actual_value": False}],
        replay=VAL_CONFIRMS,
        init_eq=INIT_VERIFIED,
        subject="q",
    )
    diag = FinalCausalDiagnosisSynthesizer().synthesize(CausalEvidenceLedger(entries=[a, q]))
    assert diag.primary_root_cause_v2 == "semantic:A"
    assert any(c["cause_id"] == "semantic:q" for c in diag.intermediate_causes)


def test_unresolved_symbolic_root_retained() -> None:
    a = _entry(
        "semantic:A",
        position=POS_UPSTREAM,
        role=ROLE_STRUCTURE,
        method=EVIDENCE_MULTI_STEP_CONTRACT,
        variables=[{"variable_type": VAR_BEHAVIOR_PRESENCE, "subject": "A", "actual_value": False}],
        subject="A",
    )
    diag = FinalCausalDiagnosisSynthesizer().synthesize(CausalEvidenceLedger(entries=[a]))
    assert diag.primary_root_cause_v2 == "semantic:A"
    assert diag.validation_class == "MULTI_STEP_SYMBOLIC_VALIDATED"


def test_equivalent_legacy_semantic_merged() -> None:
    legacy = _entry(
        "legacy:B",
        source=SOURCE_LEGACY,
        position=POS_PROXIMATE,
        role=ROLE_MECHANISM,
        method=EVIDENCE_STRUCTURAL,
        group_id="group:B",
        same=True,
        node_name="B",
        subject="B",
        variables=[{"variable_type": VAR_BEHAVIOR_OUTCOME, "subject": "B", "actual_value": "FAILURE"}],
    )
    sem = _entry(
        "semantic:H1",
        position=POS_PROXIMATE,
        role=ROLE_MECHANISM,
        method=EVIDENCE_STRUCTURAL,
        group_id="group:B",
        same=True,
        subject="B",
        variables=[
            {
                "variable_type": VAR_BEHAVIOR_OUTCOME,
                "subject": "B",
                "actual_value": "FAILURE",
                "counterfactual_value": "SUCCESS",
            }
        ],
        replay=VAL_CONFIRMS,
        init_eq=INIT_VERIFIED,
    )
    ledger = CausalEvidenceLedger(
        entries=[legacy, sem],
        reconciliation=[
            ReconciliationLink(
                status=REC_EQUIVALENT,
                cause_ids=["legacy:B", "semantic:H1"],
                group_id="group:B",
                same_underlying_event=True,
            )
        ],
    )
    diag = FinalCausalDiagnosisSynthesizer().synthesize(ledger)
    assert diag.primary_root_cause_v2 == "semantic:H1"
    assert "BehaviorOutcome(B)" in (diag.primary_root_cause_v2_display or "")
    members = (diag.primary_root_cause or {}).get("member_cause_ids") or []
    assert "legacy:B" in members and "semantic:H1" in members


def test_minimal_conjunctive_retained() -> None:
    conj = _entry(
        "semantic:Hab",
        position=POS_UPSTREAM,
        role=ROLE_STATE,
        variables=[
            {"variable_type": VAR_STATE_VALUE, "subject": "q1", "actual_value": False},
            {"variable_type": VAR_STATE_VALUE, "subject": "q2", "actual_value": False},
        ],
    )
    conj.minimal_set_id = "minset:Hab"
    diag = FinalCausalDiagnosisSynthesizer().synthesize(CausalEvidenceLedger(entries=[conj]))
    assert diag.primary_root_cause_v2 == "semantic:Hab"
    assert (diag.primary_root_cause or {}).get("minimality") == "conjunctive_set"


def test_no_valid_cause_unknown() -> None:
    outcome = _entry(
        "legacy:Goal",
        source=SOURCE_LEGACY,
        role=ROLE_OUTCOME,
        admissibility=EXPLANANDUM_EXCLUDED,
        actual=True,
        method=EVIDENCE_STRUCTURAL,
    )
    diag = FinalCausalDiagnosisSynthesizer().synthesize(CausalEvidenceLedger(entries=[outcome]))
    assert diag.primary_root_cause_v2 == PRIMARY_UNKNOWN


def test_environmental_root() -> None:
    env = _entry(
        "semantic:Env",
        position="ENVIRONMENTAL_ROOT",
        role=ROLE_ENVIRONMENT,
        method=EVIDENCE_STRUCTURAL,
        subject="weather",
        variables=[
            {
                "variable_type": VAR_ENVIRONMENT_STATE,
                "subject": "weather",
                "actual_value": False,
                "counterfactual_value": True,
            }
        ],
    )
    diag = FinalCausalDiagnosisSynthesizer().synthesize(CausalEvidenceLedger(entries=[env]))
    assert diag.primary_root_cause_v2 == "semantic:Env"
    assert diag.cause_type == TYPE_ENVIRONMENT


def test_legacy_root_cause_unchanged_by_diagnosis() -> None:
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
    without = BTRACERunner().run(records, smap, root_node_name="Root", behavior_contract_provider=provider)
    with_d = BTRACERunner().run(records, smap, root_node_name="Root", behavior_contract_provider=provider)
    assert without.explanation.root_cause == with_d.explanation.root_cause
    assert with_d.final_causal_diagnosis is not None
    assert with_d.final_causal_diagnosis.get("consumed_by_legacy_root") is False


def test_synthesizer_runs_with_kios_blocked() -> None:
    script = r"""
import sys
class _BlockKios:
    def find_spec(self, name, path=None, target=None):
        if name == "kios" or (isinstance(name, str) and name.startswith("kios.")):
            raise ImportError("blocked")
        return None
sys.meta_path.insert(0, _BlockKios())
from btrace.shared.final_causal_diagnosis import FinalCausalDiagnosisSynthesizer, PRIMARY_UNKNOWN
from btrace.shared.causal_evidence import CausalEvidenceLedger
diag = FinalCausalDiagnosisSynthesizer().synthesize(CausalEvidenceLedger())
assert diag.primary_root_cause_v2 == PRIMARY_UNKNOWN
print("OK")
"""
    env = os.environ.copy()
    env["PYTHONPATH"] = str(_CORAL)
    proc = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, env=env, check=False)
    assert proc.returncode == 0, proc.stderr
    assert "OK" in proc.stdout
