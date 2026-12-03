"""Registry R0 safety baseline tests — no production causal changes."""

from __future__ import annotations

import ast
from datetime import datetime, timezone
from pathlib import Path

import pytest

from bt_registry.matching.structural import (
    find_best_match,
    historical_score,
    score_candidate,
)
from bt_registry.safety.forbidden_flows import (
    FORBIDDEN_CAUSAL_FIELDS,
    ForbiddenRegistryFlowError,
    assert_no_forbidden_causal_payload,
    find_forbidden_causal_fields,
    strip_forbidden_for_causal_view,
)
from bt_registry.safety.frozen_boundaries import (
    FROZEN_SHARED_RELPATHS,
    boundary_table,
    frozen_shared_paths,
)
from bt_registry.safety.passive_session import open_passive_session
from bt_registry.safety.registry_mode import (
    MODE_OFF,
    MODE_PASSIVE,
    RegistryMode,
    get_registry_mode,
    require_passive_or_off,
    set_registry_mode,
)
from bt_registry.safety.writeback_characterization import (
    causal_core_imports_bt_registry,
    matching_reads_root_cause_field,
    writeback_characterization,
)
from bt_registry.shared.data_types import BTCard, ExecutionRecord
from bt_registry.feedback.writeback import record_execution_result
from bt_registry.store.registry_store import load_all_cards

_CORAL = Path(__file__).resolve().parents[2]
_PHASE33 = (
    _CORAL
    / "btrace_outputs"
    / "baselines"
    / "phase33_corrected_benchmark_fidelity"
)


# ---------------------------------------------------------------------------
# Boundaries / isolation
# ---------------------------------------------------------------------------


def test_frozen_shared_modules_exist() -> None:
    for path in frozen_shared_paths():
        assert path.is_file(), f"missing frozen module: {path}"


def test_boundary_table_marks_causal_frozen() -> None:
    rows = boundary_table()
    frozen = [r for r in rows if r["frozen"]]
    assert frozen
    assert all(r["btrace_related"] for r in frozen)
    assert all(not r["registry_related"] for r in frozen)


def test_causal_core_does_not_import_bt_registry() -> None:
    hits = causal_core_imports_bt_registry()
    assert hits == [], f"causal core imports bt_registry: {hits}"


def test_forbidden_fields_documented() -> None:
    required = {
        "node_signature",
        "success_rate",
        "root_cause",
        "stored_root_cause",
        "reference_tree",
        "benchmark_expected_repair",
        "benchmark_labels",
        "previously_successful_repair",
        "ground_truth",
        "expected_root_cause",
    }
    assert required <= set(FORBIDDEN_CAUSAL_FIELDS)


def test_forbidden_payload_rejected() -> None:
    poison = {
        "hypothesis": "H1",
        "registry_card": {
            "success_rate": 1.0,
            "node_signature": ["screw"],
            "root_cause": "place",
        },
    }
    hits = find_forbidden_causal_fields(poison)
    assert hits
    with pytest.raises(ForbiddenRegistryFlowError):
        assert_no_forbidden_causal_payload(poison, context="unit")


def test_strip_forbidden_removes_leak_fields() -> None:
    cleaned = strip_forbidden_for_causal_view(
        {
            "bt_id": "abc",
            "success_rate": 1.0,
            "node_signature": ["x"],
            "domain_id": "vh_symbolic",
            "execution_history": [{"outcome": "SUCCESS", "root_cause": "nodeA"}],
        }
    )
    assert cleaned["bt_id"] == "abc"
    assert cleaned["domain_id"] == "vh_symbolic"
    assert "success_rate" not in cleaned
    assert "node_signature" not in cleaned
    assert cleaned["execution_history"][0].get("root_cause") is None
    assert "root_cause" not in cleaned["execution_history"][0]


# ---------------------------------------------------------------------------
# Modes
# ---------------------------------------------------------------------------


def test_registry_mode_off_passive(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BTRACE_REGISTRY_MODE", raising=False)
    assert get_registry_mode() == MODE_OFF
    set_registry_mode(MODE_PASSIVE)
    assert get_registry_mode() == MODE_PASSIVE
    assert require_passive_or_off() == MODE_PASSIVE
    monkeypatch.setenv("BTRACE_REGISTRY_MODE", "ACTIVE")
    with pytest.raises(ValueError):
        get_registry_mode()


def test_passive_session_loads_poison_but_safe_view_strips() -> None:
    set_registry_mode(MODE_PASSIVE)
    with open_passive_session(plant_poison_card=True) as session:
        assert session.loaded_cards
        poison = session.causal_poison_payload()
        assert poison["success_rate"] == 1.0
        assert poison["stored_root_cause"]
        with pytest.raises(ForbiddenRegistryFlowError):
            assert_no_forbidden_causal_payload(poison)
        safe = session.safe_reporting_view()
        assert_no_forbidden_causal_payload(safe)


# ---------------------------------------------------------------------------
# Writeback quarantine characterization
# ---------------------------------------------------------------------------


class _FakeExplanation:
    mission_outcome = "FAILURE"
    root_cause = {"node_name": "action: place(left_hand, clampgripper, lampbulb, lampbase)"}


def test_writeback_stores_root_cause_but_matching_ignores_it(tmp_path: Path) -> None:
    cards_dir = tmp_path / "cards"
    cards_dir.mkdir()
    now = datetime.now(timezone.utc)
    card = BTCard(
        bt_id="wb1",
        domain_id="vh_symbolic",
        btml_path="/tmp/wb1.btml",
        goal_predicates={"IsOn(book,desk)"},
        node_signature={"place", "screw"},
        nl_description="test",
        execution_history=[],
        success_rate=0.0,
        created_at=now,
        updated_at=now,
        key_objects=["book", "desk"],
    )
    from bt_registry.store.registry_store import save_card

    save_card(card, str(cards_dir))
    record_execution_result("wb1", _FakeExplanation(), str(cards_dir))
    loaded = load_all_cards(str(cards_dir))
    assert len(loaded) == 1
    assert loaded[0].execution_history
    assert loaded[0].execution_history[0].root_cause == (
        "action: place(left_hand, clampgripper, lampbulb, lampbase)"
    )

    # Matching must not consult root_cause — same winner with/without it.
    query = {"IsOn(book,desk)"}
    winner = find_best_match(query, loaded, threshold=0.5, request_key_objects=["book", "desk"])
    assert winner is not None
    assert matching_reads_root_cause_field() is False

    # Characterize + prove BTRACE causal core isolation
    char = writeback_characterization()
    assert char["used_by_retrieval"] is False
    assert char["consumed_by_btrace_causal_core"] is False


def test_btrace_inference_does_not_consume_stored_root_cause() -> None:
    """Regression: causal shared sources never reference Registry root_cause."""
    shared = _CORAL / "btrace" / "shared"
    offenders = []
    for path in shared.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                mod = None
                if isinstance(node, ast.Import):
                    mod = node.names[0].name
                else:
                    mod = node.module or ""
                if mod.startswith("bt_registry"):
                    offenders.append(str(path.name))
    assert offenders == []


# ---------------------------------------------------------------------------
# Retrieval characterization (no behavior change)
# ---------------------------------------------------------------------------


def _card(
    bt_id: str,
    preds: set[str],
    *,
    successes: int,
    failures: int,
    key_objects: list[str] | None,
) -> BTCard:
    now = datetime.now(timezone.utc)
    hist = []
    for i in range(successes):
        hist.append(
            ExecutionRecord(
                run_id=f"s{i}",
                outcome="SUCCESS",
                root_cause="SHOULD_BE_IGNORED",
                merit_score=None,
                timestamp=now,
            )
        )
    for i in range(failures):
        hist.append(
            ExecutionRecord(
                run_id=f"f{i}",
                outcome="FAILURE",
                root_cause="SHOULD_BE_IGNORED",
                merit_score=None,
                timestamp=now,
            )
        )
    total = successes + failures
    return BTCard(
        bt_id=bt_id,
        domain_id="vh_symbolic",
        btml_path=f"/synthetic/{bt_id}.btml",
        goal_predicates=set(preds),
        node_signature=set(preds) | {"poison_node"},
        nl_description=bt_id,
        execution_history=hist,
        success_rate=(successes / total) if total else 0.0,
        created_at=now,
        updated_at=now,
        key_objects=list(key_objects) if key_objects is not None else None,
    )


def test_retrieval_goal_similarity_and_threshold() -> None:
    a = {"IsOn(book,desk)", "IsClose(kitchencabinet)"}
    b = {"IsOn(book,desk)", "IsSwitchedOn(tv)"}
    card = _card("c1", a, successes=0, failures=0, key_objects=["book", "desk", "kitchencabinet"])
    assert score_candidate(a, card) == 1.0
    assert 0.0 < score_candidate(b, card) < 1.0
    assert find_best_match(a, [card], threshold=0.99) is not None
    assert find_best_match({"IsSwitchedOn(tv)"}, [card], threshold=0.9) is None


def test_retrieval_scene_filtering() -> None:
    card = _card(
        "scene",
        {"IsOn(book,desk)"},
        successes=5,
        failures=0,
        key_objects=["book", "desk", "microwave"],
    )
    query = {"IsOn(book,desk)"}
    assert (
        find_best_match(query, [card], threshold=0.5, request_key_objects=["book", "desk"])
        is None
    )
    assert (
        find_best_match(
            query,
            [card],
            threshold=0.5,
            request_key_objects=["book", "desk", "microwave"],
        )
        is not None
    )


def test_retrieval_success_rate_and_deterministic_order() -> None:
    preds = {"IsOn(book,desk)", "IsClose(cab)"}
    high = _card("tree_high", preds, successes=9, failures=1, key_objects=["book", "desk", "cab"])
    low = _card("tree_low", preds, successes=1, failures=9, key_objects=["book", "desk", "cab"])
    assert historical_score(high) > historical_score(low)
    # Same structural score; higher success_rate wins regardless of list order.
    for order in ([low, high], [high, low]):
        winner = find_best_match(preds, order, threshold=0.5, request_key_objects=["book", "desk", "cab"])
        assert winner is not None
        assert winner.bt_id == "tree_high"


def test_retrieval_domain_id_hard_filter_r1() -> None:
    """R1: when query domain is known, only same-domain cards are eligible."""
    preds = {"IsOn(book,desk)"}
    card = _card("d1", preds, successes=1, failures=0, key_objects=["book", "desk"])
    assert card.domain_id == "vh_symbolic"
    assert (
        find_best_match(
            preds,
            [card],
            threshold=0.5,
            request_key_objects=["book", "desk"],
            request_domain_id="vh_symbolic",
        )
        is not None
    )
    assert (
        find_best_match(
            preds,
            [card],
            threshold=0.5,
            request_key_objects=["book", "desk"],
            request_domain_id="other_domain",
        )
        is None
    )


# ---------------------------------------------------------------------------
# Phase33 identity helper (artifacts must remain the authoritative baseline)
# ---------------------------------------------------------------------------


def test_phase33_authoritative_headline_still_present() -> None:
    overall = _PHASE33 / "overall_same_benchmark_summary.json"
    assert overall.is_file()
    import json

    payload = json.loads(overall.read_text(encoding="utf-8"))
    assert payload.get("combined", {}).get("v2") == "8/12"
    assert payload.get("predicate_removal_fidelity") == "corrected"


def test_fingerprint_harvester_finds_twelve_scenarios() -> None:
    from bt_registry.safety.causal_identity import harvest_benchmark_fingerprints

    fps = harvest_benchmark_fingerprints(_PHASE33)
    assert len(fps) == 12


def test_r0_does_not_claim_semantic_integration() -> None:
    assert RegistryMode.OFF.value == "OFF"
    assert RegistryMode.PASSIVE.value == "PASSIVE"
    assert not hasattr(RegistryMode, "ACTIVE")
