"""Unit checks for semantic_narration adapter + faithfulness (no LLM, no pipeline edits)."""

from __future__ import annotations

from pathlib import Path

from semantic_narration.adapter import adapt_run_dir, write_schema
from semantic_narration.faithfulness import evaluate_faithfulness
from semantic_narration.narrator import DiagnosisNarrativeGenerator
from semantic_narration.schema import STATUS_CONFIRMED, STATUS_MULTIPLE, STATUS_UNKNOWN

_CORAL = Path(__file__).resolve().parents[2]
_RAW = _CORAL / "btrace_outputs" / "final_holdout" / "results" / "raw_btrace"


def test_adapter_confirmed_excludes_inconclusive(tmp_path: Path) -> None:
    schema = adapt_run_dir(_RAW / "HO07")
    assert schema.final_status == STATUS_CONFIRMED
    assert schema.fault_family == "BT_STRUCTURE"
    assert len(schema.confirmed_causes) == 1
    assert schema.possible_causes == []
    assert schema.winning_support_path is not None
    assert schema.winning_support_path.gap_ids
    assert schema.structural_intervention_guidance
    # Write only to a new directory — never touch holdout artifacts.
    out = write_schema(schema, tmp_path / "narrative_diagnosis_schema.json")
    assert out.is_file()


def test_adapter_multiple_no_winning_path() -> None:
    schema = adapt_run_dir(_RAW / "HO03")
    assert schema.final_status == STATUS_MULTIPLE
    assert schema.fault_family == "MULTIPLE"
    assert schema.confirmed_causes == []
    assert len(schema.possible_causes) >= 2
    assert schema.winning_support_path is None


def test_adapter_unknown_empty_causes() -> None:
    schema = adapt_run_dir(_RAW / "HO01")
    assert schema.final_status == STATUS_UNKNOWN
    assert schema.confirmed_causes == []
    assert schema.possible_causes == []
    assert schema.winning_support_path is None


def test_faithfulness_confirmed_and_multiple() -> None:
    confirmed = adapt_run_dir(_RAW / "HO07")
    # Entity-coverage friendly paraphrase (not full compound-token substring).
    good = (
        "The mission failed. BTCause confirmed a structural root cause: the change_tool "
        "behavior was missing. Fault family BT_STRUCTURE. "
        f"Intervention guidance: {confirmed.structural_intervention_guidance}."
    )
    report = evaluate_faithfulness(confirmed, good)
    assert report.passed, report.to_dict()
    cause_chk = next(c for c in report.checks if c.name == "confirmed_cause_named")
    assert cause_chk.passed

    multiple = adapt_run_dir(_RAW / "HO03")
    ambiguous = (
        "The mission failed, but BTCause did not uniquely confirm a root cause. "
        "Multiple eligible candidates remain and the diagnosis is ambiguous."
    )
    report_m = evaluate_faithfulness(multiple, ambiguous)
    assert report_m.passed, report_m.to_dict()

    bad_confident = (
        "The root cause is definitively put_down. We confirmed that this is the only cause."
    )
    report_bad = evaluate_faithfulness(multiple, bad_confident)
    assert not report_bad.passed


def test_entity_coverage_tolerates_partial_paraphrase() -> None:
    from semantic_narration.faithfulness import entity_coverage, extract_subject_entities

    subject = "action: change_tool(left_hand, outwardgripper, clampgripper)"
    ents = extract_subject_entities(subject)
    assert "action" not in ents and "left" not in ents and "hand" not in ents
    assert "change" in ents and "tool" in ents
    assert "outwardgripper" in ents and "clampgripper" in ents

    # Paraphrase "change the tool" misses change_tool as a unit but still hits tool + grippers.
    narrative = (
        "BTCause confirmed the change the tool action failed while using the outward gripper "
        "and clampgripper."
    )
    ok, ratio, entities, found = entity_coverage(narrative, subject)
    assert ok and ratio >= 0.60
    assert "outwardgripper" in found  # "outward gripper" → outwardgripper


def test_presence_absence_mechanism_requires_strong_phrase() -> None:
    schema = adapt_run_dir(_RAW / "HO09")
    assert schema.confirmed_causes
    assert "UNEXPECTED" in (schema.confirmed_causes[0].hypothesis_type or "")

    # Echoes "unexpected" from the label but describes absence only → fail.
    weak = (
        "BTCause confirmed an unexpected structure candidate: the hold parallelgripper "
        "precondition was not satisfied due to absence of the required state. "
        "Fault family BT_STRUCTURE."
    )
    weak_report = evaluate_faithfulness(schema, weak)
    pam = next(c for c in weak_report.checks if c.name == "presence_absence_mechanism")
    assert not pam.passed
    assert not weak_report.passed

    strong = (
        "BTCause confirmed that the hold parallelgripper node was erroneously present "
        "in the tree (should not be present). Fault family BT_STRUCTURE. "
        "This unexpected structure is a presence anomaly."
    )
    strong_report = evaluate_faithfulness(schema, strong)
    pam2 = next(c for c in strong_report.checks if c.name == "presence_absence_mechanism")
    assert pam2.passed, strong_report.to_dict()
    assert strong_report.passed, strong_report.to_dict()


def test_fallback_narrator_calibrated_without_api_network() -> None:
    # Exercise fallback path without constructing OpenAI client success path.
    gen = DiagnosisNarrativeGenerator(api_key="test-key-not-used-for-fallback")
    schema = adapt_run_dir(_RAW / "HO01")
    text = gen._fallback(schema, reason="unit-test")
    assert "UNKNOWN" in text or "abstain" in text.lower()
    report = evaluate_faithfulness(schema, text)
    assert report.passed, report.to_dict()
