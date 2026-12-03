"""Registry R1 information-model tests — no BTRACE causal integration."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

from bt_registry.feedback.writeback import record_execution_result
from bt_registry.matching.structural import find_best_match, historical_score
from bt_registry.safety.forbidden_flows import (
    ForbiddenRegistryFlowError,
    assert_no_forbidden_causal_payload,
)
from bt_registry.safety.passive_session import open_passive_session
from bt_registry.safety.registry_mode import MODE_PASSIVE, set_registry_mode
from bt_registry.safety.writeback_characterization import (
    matching_reads_root_cause_field,
    retriever_reads_root_cause_field,
    writeback_characterization,
)
from bt_registry.shared.data_types import BTCard, ExecutionRecord, bt_card_from_dict, bt_card_to_dict
from bt_registry.shared.migration import migrate_legacy_card_dict
from bt_registry.shared.provenance import (
    DOMAIN_UNKNOWN,
    SCHEMA_VERSION_CURRENT,
    SOURCE_DIAGNOSTIC_HISTORY,
    SOURCE_GENERATED_UNVERIFIED,
    TRUST_FORBIDDEN_CAUSAL,
    make_provenance,
)
from bt_registry.shared.records import (
    DiagnosticAnnotation,
    ExperienceRecord,
    PlanRecord,
    RegistryDocument,
    diagnostic_provenance,
    observed_execution_provenance,
)
from bt_registry.shared.validation import RegistryValidationError, validate_document
from bt_registry.store.api import (
    list_diagnostics,
    list_executions,
    record_diagnostic,
    record_execution,
    register_plan,
)
from bt_registry.store.registry_store import load_all_cards, load_document, save_card, save_document


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _plan(plan_id: str, domain: str, preds: set[str]) -> PlanRecord:
    now = _now()
    return PlanRecord(
        plan_id=plan_id,
        domain_id=domain,
        btml_path=f"/tmp/{plan_id}.btml",
        goal_predicates=set(preds),
        node_signature={"Walk(x)"},
        nl_description="test",
        key_objects=["book", "desk"],
        provenance=make_provenance(
            source_type=SOURCE_GENERATED_UNVERIFIED,
            domain_id=domain,
            created_at=now,
        ),
        created_at=now,
        updated_at=now,
    )


# ---------------------------------------------------------------------------
# A. Plan / experience separation
# ---------------------------------------------------------------------------


def test_plan_can_exist_with_zero_executions(tmp_path: Path) -> None:
    cards = tmp_path / "cards"
    plan = _plan("p0", "vh_symbolic", {"IsOn(book,desk)"})
    register_plan(plan, str(cards))
    doc = load_document(str(cards), "p0")
    assert doc is not None
    assert doc.experiences == []
    assert doc.diagnostics == []
    assert doc.derived_success_rate() == 0.0


def test_executions_reference_plan_and_diagnostic_does_not_alter_plan(tmp_path: Path) -> None:
    cards = tmp_path / "cards"
    plan = _plan("p1", "vh_symbolic", {"IsOn(book,desk)"})
    register_plan(plan, str(cards))
    now = _now()
    exp = ExperienceRecord(
        execution_id="e1",
        plan_id="p1",
        domain_id="vh_symbolic",
        outcome="SUCCESS",
        timestamp=now,
        provenance=observed_execution_provenance("vh_symbolic", created_at=now),
    )
    record_execution(exp, str(cards))
    before = load_document(str(cards), "p1")
    assert before is not None
    plan_btml = before.plan.btml_path
    record_diagnostic(
        DiagnosticAnnotation(
            annotation_id="a1",
            execution_id="e1",
            plan_id="p1",
            diagnostic_system="btrace",
            diagnostic_version="t",
            root_cause="poison",
            timestamp=now,
            provenance=diagnostic_provenance("vh_symbolic", created_at=now),
        ),
        str(cards),
    )
    after = load_document(str(cards), "p1")
    assert after is not None
    assert after.plan.btml_path == plan_btml
    assert after.plan.goal_predicates == before.plan.goal_predicates
    assert after.derived_success_rate() == 1.0
    assert list_diagnostics("e1", str(cards), plan_id="p1")[0].root_cause == "poison"


# ---------------------------------------------------------------------------
# B. Diagnostic quarantine
# ---------------------------------------------------------------------------


def test_root_cause_quarantined_from_retrieval_scoring(tmp_path: Path) -> None:
    cards = tmp_path / "cards"
    preds = {"IsOn(book,desk)"}
    register_plan(_plan("good", "vh_symbolic", preds), str(cards))
    register_plan(_plan("bad", "vh_symbolic", preds), str(cards))
    now = _now()
    # good: 1 success, no diagnostic
    record_execution(
        ExperienceRecord(
            execution_id="g1",
            plan_id="good",
            domain_id="vh_symbolic",
            outcome="SUCCESS",
            timestamp=now,
            provenance=observed_execution_provenance("vh_symbolic", created_at=now),
        ),
        str(cards),
    )
    # bad: 1 success BUT diagnostic root_cause present — must not change ranking vs good
    record_execution(
        ExperienceRecord(
            execution_id="b1",
            plan_id="bad",
            domain_id="vh_symbolic",
            outcome="SUCCESS",
            timestamp=now,
            provenance=observed_execution_provenance("vh_symbolic", created_at=now),
        ),
        str(cards),
    )
    record_diagnostic(
        DiagnosticAnnotation(
            annotation_id="db1",
            execution_id="b1",
            plan_id="bad",
            diagnostic_system="btrace",
            diagnostic_version="t",
            root_cause="SHOULD_NOT_AFFECT_RANK",
            timestamp=now,
            provenance=diagnostic_provenance("vh_symbolic", created_at=now),
        ),
        str(cards),
    )
    loaded = load_all_cards(str(cards))
    by_id = {c.bt_id: c for c in loaded}
    assert by_id["good"].success_rate == by_id["bad"].success_rate == 1.0
    assert by_id["bad"].execution_history[0].root_cause == "SHOULD_NOT_AFFECT_RANK"
    assert historical_score(by_id["good"]) == historical_score(by_id["bad"])
    assert matching_reads_root_cause_field() is False
    assert retriever_reads_root_cause_field() is False


def test_writeback_stores_diagnostic_separately(tmp_path: Path) -> None:
    cards = tmp_path / "cards"
    register_plan(_plan("wb", "vh_symbolic", {"IsOn(book,desk)"}), str(cards))

    class Expl:
        mission_outcome = "FAILURE"
        root_cause = {"node_name": "action: place(x)"}

    record_execution_result("wb", Expl(), str(cards))
    doc = load_document(str(cards), "wb")
    assert doc is not None
    assert len(doc.experiences) == 1
    assert doc.experiences[0].outcome == "FAILURE"
    assert "root_cause" not in doc.experiences[0].metadata
    assert len(doc.diagnostics) == 1
    assert doc.diagnostics[0].root_cause == "action: place(x)"
    assert doc.diagnostics[0].provenance.trust_class == TRUST_FORBIDDEN_CAUSAL
    assert doc.diagnostics[0].provenance.source_type == SOURCE_DIAGNOSTIC_HISTORY
    # Compatibility façade still exposes root_cause
    card = load_all_cards(str(cards))[0]
    assert card.execution_history[0].root_cause == "action: place(x)"
    char = writeback_characterization()
    assert char["used_by_retrieval"] is False
    assert char["quarantine_status"] == "QUARANTINED_AS_DIAGNOSTIC_ANNOTATION"


# ---------------------------------------------------------------------------
# C. Provenance
# ---------------------------------------------------------------------------


def test_provenance_required_and_legacy_assigned(tmp_path: Path) -> None:
    legacy = {
        "bt_id": "leg1",
        "domain_id": "vh_symbolic",
        "btml_path": "/tmp/leg1.btml",
        "goal_predicates": ["IsOn(book,desk)"],
        "node_signature": ["Walk(book)"],
        "nl_description": "legacy",
        "execution_history": [
            {
                "run_id": "r1",
                "outcome": "SUCCESS",
                "root_cause": "nodeA",
                "merit_score": None,
                "timestamp": "2026-07-30T11:20:55.690849+00:00",
            }
        ],
        "success_rate": 1.0,
        "created_at": "2026-07-30T11:20:55.354211+00:00",
        "updated_at": "2026-07-30T11:20:55.690858+00:00",
        "key_objects": ["book", "desk"],
    }
    doc = migrate_legacy_card_dict(legacy)
    assert doc.plan.provenance.source_type == "LEGACY_IMPORTED"
    assert doc.diagnostics[0].provenance.trust_class == TRUST_FORBIDDEN_CAUSAL
    # Round-trip through store
    save_document(doc, str(tmp_path / "cards"))
    loaded = load_document(str(tmp_path / "cards"), "leg1")
    assert loaded is not None
    assert loaded.schema_version == SCHEMA_VERSION_CURRENT


# ---------------------------------------------------------------------------
# D. Domain filtering
# ---------------------------------------------------------------------------


def test_domain_isolation_same_goal() -> None:
    preds = {"IsOn(book,desk)"}
    now = _now()

    def card(bt_id: str, domain: str, successes: int) -> BTCard:
        hist = [
            ExecutionRecord(
                run_id=f"{bt_id}-{i}",
                outcome="SUCCESS",
                root_cause="IGNORED",
                merit_score=None,
                timestamp=now,
            )
            for i in range(successes)
        ]
        return BTCard(
            bt_id=bt_id,
            domain_id=domain,
            btml_path=f"/t/{bt_id}.btml",
            goal_predicates=set(preds),
            node_signature=set(),
            nl_description=bt_id,
            execution_history=hist,
            success_rate=1.0 if successes else 0.0,
            created_at=now,
            updated_at=now,
            key_objects=["book", "desk"],
        )

    a = card("a", "domain_a", 9)
    b = card("b", "domain_b", 9)
    # Query domain A → only A
    assert (
        find_best_match(
            preds,
            [a, b],
            threshold=0.5,
            request_key_objects=["book", "desk"],
            request_domain_id="domain_a",
        ).bt_id
        == "a"
    )
    # Domain mismatch → no hit even if B has higher history
    assert (
        find_best_match(
            preds,
            [b],
            threshold=0.5,
            request_key_objects=["book", "desk"],
            request_domain_id="domain_a",
        )
        is None
    )
    # UNKNOWN query → only UNKNOWN-domain cards
    unk = card("u", DOMAIN_UNKNOWN, 5)
    assert (
        find_best_match(
            preds,
            [a, unk],
            threshold=0.5,
            request_key_objects=["book", "desk"],
            request_domain_id=DOMAIN_UNKNOWN,
        ).bt_id
        == "u"
    )


# ---------------------------------------------------------------------------
# E. Validation
# ---------------------------------------------------------------------------


def test_validation_rejects_malformed_plan() -> None:
    now = _now()
    with pytest.raises(RegistryValidationError):
        validate_document(
            RegistryDocument(
                schema_version=SCHEMA_VERSION_CURRENT,
                plan=PlanRecord(
                    plan_id="",
                    domain_id="vh_symbolic",
                    btml_path="/x.btml",
                    goal_predicates=set(),
                    node_signature=set(),
                    nl_description="",
                    key_objects=None,
                    provenance=make_provenance(
                        source_type=SOURCE_GENERATED_UNVERIFIED,
                        domain_id="vh_symbolic",
                        created_at=now,
                    ),
                    created_at=now,
                    updated_at=now,
                ),
            )
        )


def test_validation_rejects_unsupported_schema() -> None:
    with pytest.raises(RegistryValidationError):
        bt_card_from_dict({"schema_version": 99, "plan": {}})


def test_validation_rejects_experience_with_root_cause_metadata(tmp_path: Path) -> None:
    register_plan(_plan("p", "vh_symbolic", {"IsOn(book,desk)"}), str(tmp_path))
    now = _now()
    with pytest.raises(RegistryValidationError):
        record_execution(
            ExperienceRecord(
                execution_id="e",
                plan_id="p",
                domain_id="vh_symbolic",
                outcome="SUCCESS",
                timestamp=now,
                provenance=observed_execution_provenance("vh_symbolic", created_at=now),
                metadata={"root_cause": "nope"},
            ),
            str(tmp_path),
        )


# ---------------------------------------------------------------------------
# F. Legacy compatibility
# ---------------------------------------------------------------------------


def test_legacy_btcard_json_loads_and_preserves_retrieval(tmp_path: Path) -> None:
    legacy = {
        "bt_id": "9ad16d14c5fef354",
        "domain_id": "vh_symbolic",
        "btml_path": "/tmp/9ad.btml",
        "goal_predicates": [
            "IsClose(kitchencabinet)",
            "IsIn(condimentshaker,kitchencabinet)",
            "IsOn(book,desk)",
        ],
        "node_signature": ["Walk(desk)", "LeftPut(book,desk)"],
        "nl_description": "IsIn_condimentshaker_kitchencabinet & IsClose_kitchencabinet & IsOn_book_desk",
        "execution_history": [],
        "success_rate": 0.0,
        "created_at": "2026-07-30T11:20:55.614688+00:00",
        "updated_at": "2026-07-30T11:20:55.614688+00:00",
        "key_objects": ["condimentshaker", "kitchencabinet", "book", "desk"],
    }
    (tmp_path / "cards").mkdir()
    (tmp_path / "cards" / "9ad16d14c5fef354.json").write_text(
        json.dumps(legacy), encoding="utf-8"
    )
    cards = load_all_cards(str(tmp_path / "cards"))
    assert len(cards) == 1
    query = set(legacy["goal_predicates"])
    hit = find_best_match(
        query,
        cards,
        threshold=0.6,
        request_key_objects=list(legacy["key_objects"]),
        request_domain_id="vh_symbolic",
    )
    assert hit is not None
    assert hit.bt_id == "9ad16d14c5fef354"
    # Re-save upgrades to v1
    save_card(hit, str(tmp_path / "cards"))
    raw = json.loads((tmp_path / "cards" / "9ad16d14c5fef354.json").read_text())
    assert raw["schema_version"] == SCHEMA_VERSION_CURRENT
    assert "plan" in raw
    assert "experiences" in raw
    assert "diagnostics" in raw


# ---------------------------------------------------------------------------
# G. Determinism
# ---------------------------------------------------------------------------


def test_deterministic_retrieval_under_insertion_order_permutation() -> None:
    preds = {"IsOn(book,desk)", "IsClose(cab)"}
    now = _now()

    def make(bt_id: str, successes: int, failures: int) -> BTCard:
        hist = []
        for i in range(successes):
            hist.append(
                ExecutionRecord(f"s{i}", "SUCCESS", None, None, now)
            )
        for i in range(failures):
            hist.append(
                ExecutionRecord(f"f{i}", "FAILURE", "IGNORED", None, now)
            )
        total = successes + failures
        return BTCard(
            bt_id=bt_id,
            domain_id="vh_symbolic",
            btml_path=f"/t/{bt_id}.btml",
            goal_predicates=set(preds),
            node_signature=set(),
            nl_description=bt_id,
            execution_history=hist,
            success_rate=(successes / total) if total else 0.0,
            created_at=now,
            updated_at=now,
            key_objects=["book", "desk", "cab"],
        )

    high = make("tree_high", 9, 1)
    low = make("tree_low", 1, 9)
    for order in ([low, high], [high, low], [low, high, low]):
        winner = find_best_match(
            preds,
            order,
            threshold=0.5,
            request_key_objects=["book", "desk", "cab"],
            request_domain_id="vh_symbolic",
        )
        assert winner is not None
        assert winner.bt_id == "tree_high"


def test_deterministic_serialization_sort_keys(tmp_path: Path) -> None:
    register_plan(_plan("ser", "vh_symbolic", {"IsOn(book,desk)"}), str(tmp_path))
    text1 = (tmp_path / "ser.json").read_text()
    doc = load_document(str(tmp_path), "ser")
    assert doc is not None
    save_document(doc, str(tmp_path))
    text2 = (tmp_path / "ser.json").read_text()
    assert text1 == text2
    payload = json.loads(text1)
    assert list(payload.keys()) == sorted(payload.keys())


# ---------------------------------------------------------------------------
# H. Forbidden flow / PASSIVE
# ---------------------------------------------------------------------------


def test_r0_poison_still_rejected_and_passive_ok() -> None:
    set_registry_mode(MODE_PASSIVE)
    with open_passive_session(plant_poison_card=True) as session:
        with pytest.raises(ForbiddenRegistryFlowError):
            assert_no_forbidden_causal_payload(session.causal_poison_payload())
        assert_no_forbidden_causal_payload(session.safe_reporting_view())


def test_diagnostic_payload_forbidden_in_causal_surface() -> None:
    with pytest.raises(ForbiddenRegistryFlowError):
        assert_no_forbidden_causal_payload(
            {
                "diagnostics": [
                    {"root_cause": "x", "causal_status": "CONFIRMED"}
                ]
            }
        )


# ---------------------------------------------------------------------------
# Success-rate ignores diagnostics
# ---------------------------------------------------------------------------


def test_success_rate_ignores_root_cause_changes(tmp_path: Path) -> None:
    register_plan(_plan("sr", "vh_symbolic", {"IsOn(book,desk)"}), str(tmp_path))
    now = _now()
    record_execution(
        ExperienceRecord(
            execution_id="e1",
            plan_id="sr",
            domain_id="vh_symbolic",
            outcome="SUCCESS",
            timestamp=now,
            provenance=observed_execution_provenance("vh_symbolic", created_at=now),
        ),
        str(tmp_path),
    )
    doc = load_document(str(tmp_path), "sr")
    assert doc is not None
    rate1 = doc.derived_success_rate()
    record_diagnostic(
        DiagnosticAnnotation(
            annotation_id="d1",
            execution_id="e1",
            plan_id="sr",
            diagnostic_system="btrace",
            diagnostic_version="t",
            root_cause="whatever",
            timestamp=now,
            provenance=diagnostic_provenance("vh_symbolic", created_at=now),
        ),
        str(tmp_path),
    )
    doc2 = load_document(str(tmp_path), "sr")
    assert doc2 is not None
    assert doc2.derived_success_rate() == rate1 == 1.0


def test_retrieval_timing_sanity(tmp_path: Path) -> None:
    preds = {"IsOn(book,desk)"}
    for i in range(40):
        register_plan(_plan(f"p{i:02d}", "vh_symbolic", preds), str(tmp_path))
    cards = load_all_cards(str(tmp_path))
    t0 = time.perf_counter()
    for _ in range(200):
        find_best_match(
            preds,
            cards,
            threshold=0.5,
            request_key_objects=["book", "desk"],
            request_domain_id="vh_symbolic",
        )
    elapsed = time.perf_counter() - t0
    assert elapsed < 2.0
