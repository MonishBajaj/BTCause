"""Prompt-1: ReplayIntervention contract + frozen translation characterization.

Generic only — no KIOS / domain names.
"""

from __future__ import annotations

from btrace.shared.causal_evidence import SOURCE_SEMANTIC, CausalEvidenceEntry
from btrace.shared.executable_replay import (
    CausalInterventionProposal,
    INT_ENV_INIT_REPAIR,
    INT_INSERT_BEHAVIOR,
    INT_ORDER,
    INT_REACHABILITY,
    INT_REBIND_PARAMETER,
    INT_REMOVE_EFFECT_FAULT,
    INT_REMOVE_EXECUTION_FAULT,
    INT_REPLACE_BEHAVIOR,
    INT_STATE_INIT_REPAIR,
    INT_UNSUPPORTED,
    PROVENANCE_METADATA_KEYS,
    ReplayIntervention,
    SUPPORTED_INTERVENTION_KINDS,
    translate_entry_to_intervention,
)
from btrace.shared.semantic_causality import (
    VAR_BEHAVIOR_EFFECT_REALIZATION,
    VAR_BEHAVIOR_ORDER,
    VAR_BEHAVIOR_OUTCOME,
    VAR_BEHAVIOR_PARAMETER,
    VAR_BEHAVIOR_PRESENCE,
    VAR_BEHAVIOR_REACHABILITY,
    VAR_ENVIRONMENT_STATE,
    VAR_STATE_VALUE,
)
from btrace.shared.semantic_fault import (
    HYP_EFFECT,
    HYP_ENV,
    HYP_EXECUTION,
    HYP_MISSING,
    HYP_ORDER,
    HYP_PARAM,
    HYP_REACH,
    HYP_STATE,
    HYP_UNMODELED,
    SemanticFaultHypothesis,
)


def _entry(
    *,
    hid: str,
    hyp_type: str,
    subject: str,
    variables: list,
    gaps: list | None = None,
) -> CausalEvidenceEntry:
    return CausalEvidenceEntry(
        cause_id=f"c:{hid}",
        source=SOURCE_SEMANTIC,
        causal_variables=variables,
        subject=subject,
        hypothesis_id=hid,
        metadata={"hypothesis_type": hyp_type},
    )


def test_alias_is_same_type_not_second_representation() -> None:
    assert CausalInterventionProposal is ReplayIntervention
    proposal = CausalInterventionProposal(kind=INT_REMOVE_EXECUTION_FAULT, subject="A")
    assert isinstance(proposal, ReplayIntervention)
    assert proposal.to_dict()["kind"] == INT_REMOVE_EXECUTION_FAULT


def test_positional_kind_construction_compatible() -> None:
    # kind is the first dataclass field; positional remains supported.
    row = ReplayIntervention(INT_REMOVE_EXECUTION_FAULT, "A")
    assert row.kind == INT_REMOVE_EXECUTION_FAULT
    assert row.subject == "A"


def test_supported_kinds_cover_phase16_set() -> None:
    from btrace.shared.executable_replay import INT_ENSURE_STATE_BEFORE_BEHAVIOR, INT_REMOVE_NODE

    expected = {
        INT_INSERT_BEHAVIOR,
        INT_REPLACE_BEHAVIOR,
        INT_REBIND_PARAMETER,
        INT_STATE_INIT_REPAIR,
        INT_ENV_INIT_REPAIR,
        INT_ENSURE_STATE_BEFORE_BEHAVIOR,
        INT_REMOVE_NODE,
        INT_REMOVE_EXECUTION_FAULT,
        INT_REMOVE_EFFECT_FAULT,
        INT_REACHABILITY,
        INT_ORDER,
        INT_UNSUPPORTED,
    }
    assert SUPPORTED_INTERVENTION_KINDS == expected


def test_serialization_stability_representative_kinds() -> None:
    cases = [
        ReplayIntervention(
            kind=INT_REMOVE_EXECUTION_FAULT,
            subject="A",
            provenance=["SEMANTIC_HYPOTHESIS"],
            metadata={"hypothesis_type": HYP_EXECUTION},
        ),
        ReplayIntervention(
            kind=INT_REMOVE_EFFECT_FAULT,
            subject="A",
            effect_keys=["q1"],
            provenance=["SEMANTIC_HYPOTHESIS"],
            metadata={"hypothesis_type": HYP_EFFECT},
        ),
        ReplayIntervention(
            kind=INT_STATE_INIT_REPAIR,
            subject="q1",
            state_key="q1",
            state_value=True,
            provenance=["SEMANTIC_HYPOTHESIS"],
            metadata={"hypothesis_type": HYP_STATE},
        ),
        ReplayIntervention(
            kind=INT_ENV_INIT_REPAIR,
            subject="q2",
            state_key="q2",
            state_value=False,
            provenance=["SEMANTIC_HYPOTHESIS"],
            metadata={"hypothesis_type": HYP_ENV, "causal_role": "ENVIRONMENT"},
        ),
        ReplayIntervention(
            kind=INT_INSERT_BEHAVIOR,
            subject="B",
            binding={"x": "y"},
            insertion_before="C",
            provenance=["SEMANTIC_HYPOTHESIS", "REQUIREMENT_GRAPH"],
            metadata={"hypothesis_type": HYP_MISSING, "inferred_not_planted_restore": True},
        ),
        ReplayIntervention(
            kind=INT_REBIND_PARAMETER,
            subject="A",
            parameters={"p": "y"},
            binding={"p": "y"},
            observed_binding={"p": "x"},
            provenance=["SEMANTIC_HYPOTHESIS"],
            metadata={"hypothesis_type": HYP_PARAM},
        ),
    ]
    for row in cases:
        blob = row.to_dict()
        assert blob["kind"] in SUPPORTED_INTERVENTION_KINDS
        assert blob["kind"] == row.kind
        assert blob["subject"] == row.subject
        assert blob["parameters"] == row.parameters
        assert blob["binding"] == row.binding
        assert blob["observed_binding"] == row.observed_binding
        assert blob["insertion_before"] == row.insertion_before
        assert blob["state_key"] == row.state_key
        assert blob["state_value"] == row.state_value
        assert blob["effect_keys"] == row.effect_keys
        assert blob["limitations"] == row.limitations
        assert blob["provenance"] == row.provenance
        assert blob["metadata"] == row.metadata
        # Mutating the serialized copy must not mutate the live object.
        blob["provenance"].append("MUTATED")
        blob["metadata"]["x"] = 1
        assert "MUTATED" not in row.provenance
        assert "x" not in row.metadata


def test_with_provenance_metadata_preserves_available_evidence() -> None:
    base = ReplayIntervention(kind=INT_REMOVE_EXECUTION_FAULT, subject="A")
    enriched = base.with_provenance_metadata(
        hypothesis_id="H1",
        required_predicate="q1",
        producer="A",
        consumer="B",
        custom_generic_evidence={"note": "ok"},
        ignored_none=None,
    )
    assert enriched.kind == base.kind
    assert enriched.metadata["hypothesis_id"] == "H1"
    assert enriched.metadata["required_predicate"] == "q1"
    assert enriched.metadata["producer"] == "A"
    assert enriched.metadata["consumer"] == "B"
    assert enriched.metadata["custom_generic_evidence"] == {"note": "ok"}
    assert "ignored_none" not in enriched.metadata
    assert "hypothesis_id" not in base.metadata  # original unchanged
    assert PROVENANCE_METADATA_KEYS  # documented contract exists


def test_translation_characterization_execution() -> None:
    hyp = SemanticFaultHypothesis("Hexec", HYP_EXECUTION, subject="A", related_behavior="A")
    entry = _entry(
        hid="Hexec",
        hyp_type=HYP_EXECUTION,
        subject="A",
        variables=[{"variable_type": VAR_BEHAVIOR_OUTCOME, "subject": "A"}],
    )
    intervention = translate_entry_to_intervention(entry, hypotheses={"Hexec": hyp})
    assert intervention.kind == INT_REMOVE_EXECUTION_FAULT
    assert intervention.metadata.get("hypothesis_id") == "Hexec"
    assert intervention.metadata.get("hypothesis_type") == HYP_EXECUTION


def test_translation_characterization_effect() -> None:
    hyp = SemanticFaultHypothesis("Heff", HYP_EFFECT, subject="A", related_behavior="A")
    entry = _entry(
        hid="Heff",
        hyp_type=HYP_EFFECT,
        subject="A",
        variables=[
            {
                "variable_type": VAR_BEHAVIOR_EFFECT_REALIZATION,
                "subject": "A",
                "effect_key": "q1",
            }
        ],
    )
    intervention = translate_entry_to_intervention(entry, hypotheses={"Heff": hyp})
    assert intervention.kind == INT_REMOVE_EFFECT_FAULT
    assert intervention.effect_keys == ["q1"]


def test_translation_characterization_state_and_env() -> None:
    h_state = SemanticFaultHypothesis(
        "Hs", HYP_STATE, subject="q1", related_requirement="q1"
    )
    e_state = _entry(
        hid="Hs",
        hyp_type=HYP_STATE,
        subject="q1",
        variables=[{"variable_type": VAR_STATE_VALUE, "subject": "q1", "counterfactual_value": True}],
    )
    i_state = translate_entry_to_intervention(e_state, hypotheses={"Hs": h_state})
    assert i_state.kind == INT_STATE_INIT_REPAIR
    assert i_state.state_key == "q1"
    assert i_state.metadata.get("required_predicate") == "q1"

    h_env = SemanticFaultHypothesis("He", HYP_ENV, subject="q2", related_requirement="q2")
    e_env = _entry(
        hid="He",
        hyp_type=HYP_ENV,
        subject="q2",
        variables=[
            {"variable_type": VAR_ENVIRONMENT_STATE, "subject": "q2", "counterfactual_value": True}
        ],
    )
    i_env = translate_entry_to_intervention(e_env, hypotheses={"He": h_env})
    assert i_env.kind == INT_ENV_INIT_REPAIR
    assert i_env.metadata.get("causal_role") == "ENVIRONMENT"


def test_translation_characterization_missing_and_param() -> None:
    h_miss = SemanticFaultHypothesis(
        "Hm",
        HYP_MISSING,
        subject="B",
        related_behavior="B",
        proposed_binding={"x": "y"},
        evidence={"consumer": "C"},
    )
    e_miss = _entry(
        hid="Hm",
        hyp_type=HYP_MISSING,
        subject="B",
        variables=[{"variable_type": VAR_BEHAVIOR_PRESENCE, "subject": "B"}],
    )
    i_miss = translate_entry_to_intervention(e_miss, hypotheses={"Hm": h_miss})
    assert i_miss.kind == INT_INSERT_BEHAVIOR
    assert i_miss.binding == {"x": "y"}
    assert i_miss.insertion_before == "C"
    assert i_miss.metadata.get("inferred_not_planted_restore") is True

    h_param = SemanticFaultHypothesis(
        "Hp",
        HYP_PARAM,
        subject="A",
        related_behavior="A",
        evidence={
            "observed_binding": {"p": "x"},
            "alternative_binding": {"p": "y"},
            "mismatched_parameters": ["p"],
        },
    )
    e_param = _entry(
        hid="Hp",
        hyp_type=HYP_PARAM,
        subject="A",
        variables=[
            {
                "variable_type": VAR_BEHAVIOR_PARAMETER,
                "subject": "A",
                "parameter_name": "p",
                "counterfactual_value": "y",
            }
        ],
    )
    i_param = translate_entry_to_intervention(e_param, hypotheses={"Hp": h_param})
    assert i_param.kind == INT_REBIND_PARAMETER
    assert i_param.parameters.get("p") == "y"


def test_translation_characterization_nonconcrete() -> None:
    h_reach = SemanticFaultHypothesis("Hr", HYP_REACH, subject="A", related_behavior="A")
    e_reach = _entry(
        hid="Hr",
        hyp_type=HYP_REACH,
        subject="A",
        variables=[{"variable_type": VAR_BEHAVIOR_REACHABILITY, "subject": "A"}],
    )
    i_reach = translate_entry_to_intervention(e_reach, hypotheses={"Hr": h_reach})
    assert i_reach.kind == INT_REACHABILITY
    assert "requires_concrete_structural_control_intervention" in i_reach.limitations

    h_order = SemanticFaultHypothesis("Ho", HYP_ORDER, subject="A")
    e_order = _entry(
        hid="Ho",
        hyp_type=HYP_ORDER,
        subject="A",
        variables=[{"variable_type": VAR_BEHAVIOR_ORDER, "subject": "A"}],
    )
    i_order = translate_entry_to_intervention(e_order, hypotheses={"Ho": h_order})
    assert i_order.kind == INT_ORDER
    assert "AMBIGUOUS_ORDER_REPAIR" in i_order.limitations

    h_u = SemanticFaultHypothesis("Hu", HYP_UNMODELED, subject="Z")
    e_u = _entry(hid="Hu", hyp_type=HYP_UNMODELED, subject="Z", variables=[])
    i_u = translate_entry_to_intervention(e_u, hypotheses={"Hu": h_u})
    assert i_u.kind == INT_UNSUPPORTED
