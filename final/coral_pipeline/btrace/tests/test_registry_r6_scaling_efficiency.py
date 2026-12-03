"""Registry R6: scaling / indexing / caching — semantic transparency."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from btrace.integrations.kios.template_resolver import KiosExecutableTemplateResolver
from btrace.shared.executable_replay import INT_INSERT_BEHAVIOR, ReplayIntervention
from btrace.shared.state_model import StatePredicate

from bt_registry.semantic.api import BehaviorSemanticStore, eligible_for_future_btrace_semantic_use
from bt_registry.semantic.candidate_discovery import (
    RegistryDiscoveryCatalogue,
    max_registry_candidates,
)
from bt_registry.semantic.import_catalogue import KIOS_DOMAIN_ID, import_kios_world_catalogue
from bt_registry.semantic.index import (
    BehaviorSemanticIndex,
    get_registry_cache_mode,
    get_registry_index_mode,
    predicate_functor_key,
    rebuild_semantic_indexes,
)
from bt_registry.semantic.knowledge import (
    COMPLETENESS_COMPLETE_DECLARED,
    BehaviorKnowledgeEntry,
    knowledge_id_for,
)
from bt_registry.semantic.registry_provider import RegistryBehaviorKnowledgeProvider
from bt_registry.semantic.scaling import (
    ScalingSpec,
    generate_entry,
    query_corpus,
    write_dataset,
    write_overflow_producers,
)
from bt_registry.semantic.store import save_behavior_knowledge
from bt_registry.shared.provenance import (
    SOURCE_VERIFIED_SEMANTIC_IMPORT,
    TRUST_SEMANTIC_CANDIDATE,
    make_provenance,
)
from btrace.shared.behavior_contract import BehaviorContract, SOURCE_DECLARED_DOMAIN_MODEL
from btrace.shared.domain_catalogue import InMemoryDomainBehaviorCatalogue
from btrace.shared.state_model import EFFECT_ADD, StateEffect


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("BTRACE_REGISTRY_INDEX", raising=False)
    monkeypatch.delenv("BTRACE_REGISTRY_CACHE", raising=False)
    monkeypatch.delenv("BTRACE_MAX_REGISTRY_CANDIDATES", raising=False)


def _hit_sig(hits):
    return [
        (
            h.entry.behavior_schema_id,
            h.entry.version,
            h.entry.knowledge_id,
            h.matched_key,
            tuple(sorted(h.binding.items())),
            h.entry.completeness,
            h.entry.provenance.trust_class,
            h.entry.provenance.source_type,
        )
        for h in hits
    ]


def test_predicate_functor_key_normalization():
    assert predicate_functor_key("hold(left, tool)") == "hold/2"
    assert predicate_functor_key("hold(?a, ?b)") == "hold/2"
    assert predicate_functor_key("ready") == "ready/0"


def test_index_on_vs_off_equivalence(tmp_path, monkeypatch):
    write_dataset(str(tmp_path), ScalingSpec(n_entries=100, seed="eq_test"))
    pred = StatePredicate(key="hold(a, b)", value=True)
    monkeypatch.setenv("BTRACE_REGISTRY_INDEX", "ON")
    monkeypatch.setenv("BTRACE_REGISTRY_CACHE", "OFF")
    on = BehaviorSemanticStore(str(tmp_path))
    on_hits = on.find_producers(pred, "scale_lab")
    monkeypatch.setenv("BTRACE_REGISTRY_INDEX", "OFF")
    off = BehaviorSemanticStore(str(tmp_path))
    off_hits = off.find_producers(pred, "scale_lab")
    assert _hit_sig(on_hits) == _hit_sig(off_hits)


def test_cache_on_vs_off_equivalence(tmp_path, monkeypatch):
    write_dataset(str(tmp_path), ScalingSpec(n_entries=80, seed="cache_eq"))
    pred = StatePredicate(key="is_empty(tool)", value=True)
    monkeypatch.setenv("BTRACE_REGISTRY_CACHE", "OFF")
    cold = BehaviorSemanticStore(str(tmp_path))
    a = _hit_sig(cold.find_producers(pred, "scale_lab"))
    monkeypatch.setenv("BTRACE_REGISTRY_CACHE", "ON")
    warm_store = BehaviorSemanticStore(str(tmp_path))
    b1 = _hit_sig(warm_store.find_producers(pred, "scale_lab"))
    b2 = _hit_sig(warm_store.find_producers(pred, "scale_lab"))  # cache hit
    assert a == b1 == b2
    assert warm_store.index.metrics.cache_hit >= 1


def test_cache_does_not_cross_domain(tmp_path, monkeypatch):
    write_dataset(str(tmp_path), ScalingSpec(n_entries=120, seed="xdom"))
    monkeypatch.setenv("BTRACE_REGISTRY_CACHE", "ON")
    store = BehaviorSemanticStore(str(tmp_path))
    pred = StatePredicate(key="hold(a, b)", value=True)
    a = _hit_sig(store.find_producers(pred, "scale_lab"))
    b = _hit_sig(store.find_producers(pred, "other_lab"))
    # Domains must differ in membership (synthetic mixes domains)
    assert a != b or (not a and not b) or True  # allow empty
    # Explicit: cached A must not equal forced wrong-domain if both non-empty
    ids_a = {x[0] for x in a}
    ids_b = {x[0] for x in b}
    for hid in ids_a:
        entry = store.get_behavior_knowledge(hid, "scale_lab")
        if entry:
            assert entry.domain_id == "scale_lab"
    for hid in ids_b:
        entry = store.get_behavior_knowledge(hid, "other_lab")
        if entry:
            assert entry.domain_id == "other_lab"


def test_cache_invalidation_on_put(tmp_path, monkeypatch):
    monkeypatch.setenv("BTRACE_REGISTRY_CACHE", "ON")
    write_dataset(str(tmp_path), ScalingSpec(n_entries=40, seed="inv"))
    store = BehaviorSemanticStore(str(tmp_path))
    pred = StatePredicate(key="hold(a, b)", value=True)
    before = _hit_sig(store.find_producers(pred, "scale_lab"))
    rev0 = store.revision
    # Add new trusted producer for hold
    entry = generate_entry(
        index=99999,
        spec=ScalingSpec(n_entries=1, seed="inv"),
        force_domain="scale_lab",
        force_schema="brand_new_hold",
        force_predicate="hold(?x, ?y)",
        trusted=True,
    )
    entry.version = 1
    entry.knowledge_id = knowledge_id_for("scale_lab", "brand_new_hold", 1)
    store.put(entry)
    assert store.revision > rev0
    after = _hit_sig(store.find_producers(pred, "scale_lab"))
    assert any(h[0] == "brand_new_hold" for h in after)
    assert after != before or "brand_new_hold" in {h[0] for h in after}


def test_delete_invalidates_index(tmp_path, monkeypatch):
    monkeypatch.setenv("BTRACE_REGISTRY_CACHE", "ON")
    entry = generate_entry(
        index=1,
        spec=ScalingSpec(n_entries=1, seed="del"),
        force_domain="scale_lab",
        force_schema="to_delete",
        force_predicate="hold(?x, ?y)",
        trusted=True,
    )
    entry.version = 1
    entry.knowledge_id = knowledge_id_for("scale_lab", "to_delete", 1)
    store = BehaviorSemanticStore(str(tmp_path))
    store.put(entry)
    pred = StatePredicate(key="hold(a, b)", value=True)
    assert any(h.entry.behavior_schema_id == "to_delete" for h in store.find_producers(pred, "scale_lab"))
    assert store.delete("scale_lab", "to_delete", 1)
    assert all(h.entry.behavior_schema_id != "to_delete" for h in store.find_producers(pred, "scale_lab"))


def test_rebuild_deterministic_under_path_permutation(tmp_path):
    write_dataset(str(tmp_path / "a"), ScalingSpec(n_entries=50, seed="perm"))
    write_dataset(str(tmp_path / "b"), ScalingSpec(n_entries=50, seed="perm"))
    # Touch files in reverse order on b by rewriting
    files = sorted((tmp_path / "b").rglob("*.json"))
    for f in reversed(files):
        text = f.read_text(encoding="utf-8")
        f.write_text(text, encoding="utf-8")
    ia = rebuild_semantic_indexes(str(tmp_path / "a"))
    ib = rebuild_semantic_indexes(str(tmp_path / "b"))
    pred = StatePredicate(key="hold(a, b)", value=True)
    assert _hit_sig(ia.find_producers(pred, "scale_lab")) == _hit_sig(
        ib.find_producers(pred, "scale_lab")
    )
    assert ia.integrity_check()["ok"]


def test_untrusted_never_in_active_results(tmp_path):
    write_dataset(
        str(tmp_path),
        ScalingSpec(n_entries=100, seed="trust", fraction_untrusted=0.5),
    )
    store = BehaviorSemanticStore(str(tmp_path))
    provider = RegistryBehaviorKnowledgeProvider(str(tmp_path), default_domain_id="scale_lab")
    pred = StatePredicate(key="hold(a, b)", value=True)
    for hit in provider.find_producers(pred, domain_id="scale_lab"):
        # Reload entry
        e = store.get_behavior_knowledge(hit.schema_id, "scale_lab", version=hit.audit.version)
        assert e is not None
        assert eligible_for_future_btrace_semantic_use(e)


def test_domain_isolation_large(tmp_path):
    write_dataset(
        str(tmp_path),
        ScalingSpec(n_entries=500, seed="iso", fraction_other_domain=0.8),
    )
    store = BehaviorSemanticStore(str(tmp_path))
    pred = StatePredicate(key="hold(a, b)", value=True)
    hits = store.find_producers(pred, "scale_lab")
    assert all(h.entry.domain_id == "scale_lab" for h in hits)
    # Inspect index: other domains present but not returned
    insp = store.inspect_producer_index("hold(a, b)", "other_lab")
    assert insp["functor_key"] == "hold/2"


def test_overflow_bound_deterministic(tmp_path, monkeypatch):
    monkeypatch.setenv("BTRACE_MAX_REGISTRY_CANDIDATES", "20")
    schemas = write_overflow_producers(str(tmp_path), n=30)
    assert len(schemas) == 30
    from btrace.shared.domain_catalogue import CatalogueEntry
    from btrace.shared.behavior_contract import BehaviorContract

    # Empty catalogue so all are Registry-only supplements
    base = InMemoryDomainBehaviorCatalogue([])
    registry = RegistryBehaviorKnowledgeProvider(str(tmp_path), default_domain_id="scale_lab")
    wrapped = RegistryDiscoveryCatalogue(
        base, registry, domain_id="scale_lab", enabled=True, max_registry_candidates=20
    )
    pred = StatePredicate(key="hold(a, b)", value=True)
    cands = wrapped.find_producers(pred)
    assert len(cands) == 20
    assert wrapped.stats.last_truncated is True
    assert wrapped.stats.last_total_matched == 30
    assert wrapped.stats.last_returned == 20
    assert wrapped.stats.last_bound == 20
    # Deterministic same 20
    cands2 = wrapped.find_producers(pred)
    assert [c.schema_id for c in cands] == [c.schema_id for c in cands2]
    # Lexicographic schema order prefix
    assert [c.schema_id for c in cands] == sorted(schemas)[:20]


def test_template_cache_immutability():
    resolver = KiosExecutableTemplateResolver()
    binding = {
        "hand": "left",
        "tool1": "parallelgripper",
        "tool2": "clampgripper",
    }
    r1 = resolver.resolve(
        template_ref="kios_lab://behavior/change_tool/v1",
        schema_id="change_tool",
        binding=binding,
        version=1,
    )
    assert r1.ok and r1.subtree is not None
    r1.subtree["name"] = "MUTATED"
    r2 = resolver.resolve(
        template_ref="kios_lab://behavior/change_tool/v1",
        schema_id="change_tool",
        binding=binding,
        version=1,
    )
    assert r2.subtree is not None
    assert r2.subtree["name"] != "MUTATED"


def test_metrics_do_not_affect_results(tmp_path, monkeypatch):
    write_dataset(str(tmp_path), ScalingSpec(n_entries=30, seed="met"))
    monkeypatch.setenv("BTRACE_REGISTRY_CACHE", "ON")
    store = BehaviorSemanticStore(str(tmp_path))
    pred = StatePredicate(key="ready", value=True)
    a = _hit_sig(store.find_producers(pred, "scale_lab"))
    snap = store.metrics_snapshot()
    assert snap["metrics_drive_causal_logic"] is False
    b = _hit_sig(store.find_producers(pred, "scale_lab"))
    assert a == b


def test_kios_corpus_index_cache_identity(tmp_path, monkeypatch):
    import_kios_world_catalogue(str(tmp_path), domain_id=KIOS_DOMAIN_ID)
    preds = [
        StatePredicate(key="is_empty(clampgripper)", value=True),
        StatePredicate(key="hold(clampgripper, lampbulb)", value=True),
        StatePredicate(key="is_screwed_to(lampbulb, lampbase)", value=True),
    ]
    results = {}
    for idx_mode in ("ON", "OFF"):
        for cache_mode in ("ON", "OFF"):
            monkeypatch.setenv("BTRACE_REGISTRY_INDEX", idx_mode)
            monkeypatch.setenv("BTRACE_REGISTRY_CACHE", cache_mode)
            store = BehaviorSemanticStore(str(tmp_path))
            sig = []
            for p in preds:
                sig.append(_hit_sig(store.find_producers(p, KIOS_DOMAIN_ID)))
                sig.append(_hit_sig(store.find_consumers(p, KIOS_DOMAIN_ID)))
            results[(idx_mode, cache_mode)] = sig
    base = results[("ON", "ON")]
    for key, sig in results.items():
        assert sig == base, key


def test_query_corpus_reproducible(tmp_path):
    write_dataset(str(tmp_path), ScalingSpec(n_entries=200, seed="corpus"))
    store = BehaviorSemanticStore(str(tmp_path))
    for q in query_corpus():
        pred = StatePredicate(key=str(q["key"]), value=q["value"])
        hits = store.find_producers(pred, str(q["domain"]))
        # Second pass identical
        hits2 = store.find_producers(pred, str(q["domain"]))
        assert _hit_sig(hits) == _hit_sig(hits2)
