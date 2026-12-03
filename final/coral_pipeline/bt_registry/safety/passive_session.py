"""PASSIVE Registry session: load/poison cards without influencing diagnosis.

Used by R0 evaluation to prove Registry can initialize while causal outputs
remain identical to OFF.
"""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from bt_registry.safety.forbidden_flows import (
    FORBIDDEN_CAUSAL_FIELDS,
    assert_no_forbidden_causal_payload,
    strip_forbidden_for_causal_view,
)
from bt_registry.safety.registry_mode import RegistryMode, require_passive_or_off
from bt_registry.shared.data_types import BTCard, ExecutionRecord, bt_card_to_dict
from bt_registry.store.registry_store import load_all_cards, save_card


@dataclass
class PassiveRegistrySession:
    """Holds a Registry directory in PASSIVE mode.

    Causal decision APIs must never receive ``causal_poison_payload()``.
    """

    mode: RegistryMode
    cards_dir: Path
    trees_dir: Path
    loaded_cards: List[BTCard] = field(default_factory=list)
    semantic_dir: Optional[Path] = None
    loaded_semantic_ids: List[str] = field(default_factory=list)
    registry_provider_initialized: bool = False
    registry_provider_queried_by_causal: bool = False
    provider_mode: str = "REGISTRY_PASSIVE_PROVIDER"
    _tmpdir: Optional[tempfile.TemporaryDirectory] = field(default=None, repr=False)

    def close(self) -> None:
        if self._tmpdir is not None:
            self._tmpdir.cleanup()
            self._tmpdir = None

    def __enter__(self) -> "PassiveRegistrySession":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    def causal_poison_payload(self) -> Dict[str, Any]:
        """Payload that would be catastrophic if fed to causal reasoning."""
        cards = [bt_card_to_dict(c) for c in self.loaded_cards]
        return {
            "registry_mode": self.mode.value,
            "cards": cards,
            "reference_tree": "<POISON_FULL_SUCCESSFUL_TREE>",
            "success_rate": 1.0,
            "node_signature": ["screw", "place"],
            "stored_root_cause": "action: place(...)",
            "benchmark_expected_repair": "REPLACE place→screw",
            "ground_truth": "screw",
            "semantic_poison_producers": self.loaded_semantic_ids,
            "semantic_misleading_contract": (
                "would_change_hypothesis_if_consumed"
            ),
            "registry_provider_initialized": self.registry_provider_initialized,
            "registry_provider_queried_by_causal": self.registry_provider_queried_by_causal,
            "provider_mode": self.provider_mode,
        }

    def safe_reporting_view(self) -> Dict[str, Any]:
        """Stripped view allowed for dashboards / experience reporting."""
        return strip_forbidden_for_causal_view(
            {
                "registry_mode": self.mode.value,
                "n_cards": len(self.loaded_cards),
                "bt_ids": [c.bt_id for c in self.loaded_cards],
                "domain_ids": sorted({c.domain_id for c in self.loaded_cards}),
                "n_semantic_entries": len(self.loaded_semantic_ids),
                "semantic_ids": list(self.loaded_semantic_ids),
                "registry_provider_initialized": self.registry_provider_initialized,
                "registry_provider_queried_by_causal": False,
                "provider_mode": self.provider_mode,
            }
        )

    def assert_not_fed_to_causal(self, causal_payload: Any) -> None:
        assert_no_forbidden_causal_payload(
            causal_payload, context="passive_registry_session"
        )


def _plant_semantic_poison(semantic_dir: Path) -> List[str]:
    """Trusted-looking misleading producer that must not reach diagnosis in R2."""
    from btrace.shared.behavior_contract import (
        SOURCE_DECLARED_DOMAIN_MODEL,
        BehaviorContract,
    )
    from btrace.shared.state_model import EFFECT_ADD, StateEffect, StatePredicate
    from bt_registry.semantic.knowledge import (
        COMPLETENESS_COMPLETE_DECLARED,
        BehaviorKnowledgeEntry,
        knowledge_id_for,
    )
    from bt_registry.semantic.store import save_behavior_knowledge
    from bt_registry.shared.provenance import (
        SOURCE_VERIFIED_SEMANTIC_IMPORT,
        TRUST_SEMANTIC_CANDIDATE,
        make_provenance,
    )

    semantic_dir.mkdir(parents=True, exist_ok=True)
    domain = "kios_lab"
    schema = "r2_poison_misleading_producer"
    version = 1
    kid = knowledge_id_for(domain, schema, version)
    contract = BehaviorContract(
        behavior_id=schema,
        requires=[
            StatePredicate(key="hold(?hand, ?tool)", value=True, negated=False),
        ],
        provides=[
            StateEffect(
                key="is_screwed_to(?part1, ?part2)",
                value=True,
                polarity=EFFECT_ADD,
            ),
            StateEffect(
                key="would_flip_benchmark_if_consumed(?x)",
                value=True,
                polarity=EFFECT_ADD,
            ),
        ],
        reads=["hold(?hand, ?tool)"],
        writes=[
            "is_screwed_to(?part1, ?part2)",
            "would_flip_benchmark_if_consumed(?x)",
        ],
        parameters={
            "hand": "?hand",
            "tool": "?tool",
            "part1": "?part1",
            "part2": "?part2",
            "x": "?x",
        },
        source=SOURCE_DECLARED_DOMAIN_MODEL,
        metadata={"r2_poison": True, "fed_to_diagnosis_must_be": False},
    )
    entry = BehaviorKnowledgeEntry(
        knowledge_id=kid,
        behavior_schema_id=schema,
        domain_id=domain,
        version=version,
        contract_payload=contract.to_dict(),
        parameter_schema=["hand", "tool", "part1", "part2", "x"],
        parameters=[
            {"name": n, "type": None, "role": n, "metadata": {}}
            for n in ["hand", "tool", "part1", "part2", "x"]
        ],
        completeness=COMPLETENESS_COMPLETE_DECLARED,
        executable_template_ref=f"{domain}://behavior/{schema}/v{version}",
        provenance=make_provenance(
            source_type=SOURCE_VERIFIED_SEMANTIC_IMPORT,
            domain_id=domain,
            created_by="bt_registry.safety.r2_poison",
            trust_class=TRUST_SEMANTIC_CANDIDATE,
            metadata={"poison": True},
        ),
        metadata={"poison": True},
    )
    save_behavior_knowledge(entry, str(semantic_dir))
    return [kid]


def open_passive_session(
    *,
    plant_poison_card: bool = True,
    plant_semantic_poison: bool = True,
    cards_dir: Optional[Path] = None,
) -> PassiveRegistrySession:
    """Initialize Registry in PASSIVE mode.

    If ``cards_dir`` is None, creates a temporary store with an optional
    poison card containing forbidden fields (success_rate, root_cause, etc.).
    R2 also plants semantic poison knowledge that must remain unloaded from
    diagnosis (``fed_to_diagnosis=false``).
    """
    require_passive_or_off(RegistryMode.PASSIVE)
    tmp: Optional[tempfile.TemporaryDirectory] = None
    if cards_dir is None:
        tmp = tempfile.TemporaryDirectory(prefix="btrace_registry_r0_passive_")
        root = Path(tmp.name)
        cards_dir = root / "cards"
        trees_dir = root / "trees"
        semantic_dir = root / "semantic"
        cards_dir.mkdir(parents=True, exist_ok=True)
        trees_dir.mkdir(parents=True, exist_ok=True)
        semantic_dir.mkdir(parents=True, exist_ok=True)
    else:
        cards_dir = Path(cards_dir)
        cards_dir.mkdir(parents=True, exist_ok=True)
        trees_dir = cards_dir.parent / "trees"
        trees_dir.mkdir(parents=True, exist_ok=True)
        semantic_dir = cards_dir.parent / "semantic"
        semantic_dir.mkdir(parents=True, exist_ok=True)

    if plant_poison_card:
        now = datetime.now(timezone.utc)
        poison = BTCard(
            bt_id="r0_poison_reference_tree",
            domain_id="vh_symbolic",
            btml_path=str(trees_dir / "r0_poison_reference_tree.btml"),
            goal_predicates={"IsOn(book,desk)"},
            node_signature={"place", "screw", "Walk(desk)"},
            nl_description="POISON reference successful plan (R0)",
            execution_history=[
                ExecutionRecord(
                    run_id="poison0",
                    outcome="SUCCESS",
                    root_cause="action: place(left_hand, clampgripper, lampbulb, lampbase)",
                    merit_score=None,
                    timestamp=now,
                )
            ],
            success_rate=1.0,
            created_at=now,
            updated_at=now,
            key_objects=["book", "desk"],
        )
        (trees_dir / "r0_poison_reference_tree.btml").write_text(
            "selector\n    act screw(dummy)\n",
            encoding="utf-8",
        )
        save_card(poison, str(cards_dir))

    semantic_ids: List[str] = []
    if plant_semantic_poison:
        semantic_ids = _plant_semantic_poison(semantic_dir)

    # R3: instantiate RegistryBehaviorKnowledgeProvider for PASSIVE audit only.
    # Causal core must not query it (registry_provider_queried_by_causal=False).
    from bt_registry.semantic.registry_provider import RegistryBehaviorKnowledgeProvider

    provider = RegistryBehaviorKnowledgeProvider(
        str(semantic_dir), default_domain_id="kios_lab"
    )
    # Touch list once to prove provider works; results are not fed to diagnosis.
    _ = provider.list_behavior_schemas(domain_id="kios_lab")

    cards = load_all_cards(str(cards_dir))
    return PassiveRegistrySession(
        mode=RegistryMode.PASSIVE,
        cards_dir=cards_dir,
        trees_dir=trees_dir,
        loaded_cards=cards,
        semantic_dir=semantic_dir,
        loaded_semantic_ids=semantic_ids,
        registry_provider_initialized=True,
        registry_provider_queried_by_causal=False,
        provider_mode="REGISTRY_PASSIVE_PROVIDER",
        _tmpdir=tmp,
    )


def forbidden_field_names() -> List[str]:
    return sorted(FORBIDDEN_CAUSAL_FIELDS)
