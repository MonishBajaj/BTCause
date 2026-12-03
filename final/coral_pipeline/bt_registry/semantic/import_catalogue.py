"""Import trusted DomainBehaviorCatalogue entries into Registry semantics (R2).

Registry-side only. Does not modify the source catalogue. Conflicts are
reported; identical fingerprints are idempotent.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import List, Optional, Sequence

from btrace.shared.domain_catalogue import CatalogueEntry, DomainBehaviorCatalogue

from bt_registry.semantic.knowledge import BehaviorKnowledgeEntry
from bt_registry.semantic.store import SemanticConflictError, save_behavior_knowledge
from bt_registry.shared.provenance import (
    SOURCE_VERIFIED_SEMANTIC_IMPORT,
    TRUST_SEMANTIC_CANDIDATE,
    make_provenance,
)

# Default domain id for KIOS world-definition imports
KIOS_DOMAIN_ID = "kios_lab"


@dataclass
class ImportReport:
    imported: List[str] = field(default_factory=list)
    skipped_identical: List[str] = field(default_factory=list)
    conflicts: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.conflicts and not self.errors

    def to_dict(self) -> dict:
        return {
            "imported": list(self.imported),
            "skipped_identical": list(self.skipped_identical),
            "conflicts": list(self.conflicts),
            "errors": list(self.errors),
            "n_imported": len(self.imported),
            "n_skipped_identical": len(self.skipped_identical),
            "n_conflicts": len(self.conflicts),
            "n_errors": len(self.errors),
            "ok": self.ok,
        }


def catalogue_entry_to_knowledge(
    entry: CatalogueEntry,
    *,
    domain_id: str,
    version: int = 1,
    created_at: Optional[datetime] = None,
) -> BehaviorKnowledgeEntry:
    now = created_at or datetime.now(timezone.utc)
    return BehaviorKnowledgeEntry.from_catalogue_entry(
        entry,
        domain_id=domain_id,
        version=version,
        provenance=make_provenance(
            source_type=SOURCE_VERIFIED_SEMANTIC_IMPORT,
            domain_id=domain_id,
            created_by="bt_registry.semantic.import_catalogue",
            source_id=f"catalogue:{entry.behavior_id}",
            trust_class=TRUST_SEMANTIC_CANDIDATE,
            created_at=now,
            metadata={
                "import_path": "DomainBehaviorCatalogue",
                "catalogue_source": entry.source,
            },
        ),
        created_at=now,
    )


def import_catalogue(
    catalogue: DomainBehaviorCatalogue,
    semantic_dir: str,
    *,
    domain_id: str,
    version: int = 1,
    entries: Optional[Sequence[CatalogueEntry]] = None,
    stop_on_conflict: bool = False,
) -> ImportReport:
    """Import catalogue entries as BehaviorKnowledgeEntry records.

    Idempotent for identical fingerprints. Conflicting fingerprints are
    recorded (and optionally abort). Never silent-merge.
    """
    report = ImportReport()
    rows = list(entries) if entries is not None else catalogue.iter_behaviors()
    rows = sorted(rows, key=lambda e: e.behavior_id)
    for cat_entry in rows:
        knowledge = catalogue_entry_to_knowledge(
            cat_entry, domain_id=domain_id, version=version
        )
        try:
            from bt_registry.semantic.store import load_behavior_knowledge

            existing = load_behavior_knowledge(
                semantic_dir,
                knowledge.domain_id,
                knowledge.behavior_schema_id,
                version=knowledge.version,
            )
            save_behavior_knowledge(knowledge, semantic_dir)
            if existing is not None and existing.fingerprint() == knowledge.fingerprint():
                report.skipped_identical.append(knowledge.knowledge_id)
            else:
                report.imported.append(knowledge.knowledge_id)
        except SemanticConflictError as exc:
            report.conflicts.append(f"{knowledge.knowledge_id}: {exc}")
            if stop_on_conflict:
                return report
        except Exception as exc:  # noqa: BLE001 — collect and continue
            report.errors.append(f"{knowledge.knowledge_id}: {exc}")
            if stop_on_conflict:
                return report
    return report


def import_kios_world_catalogue(
    semantic_dir: str,
    *,
    domain_id: str = KIOS_DOMAIN_ID,
    version: int = 1,
    world_definition=None,
    world_definition_path=None,
) -> ImportReport:
    """Bootstrap from KiosDomainBehaviorCatalogue.from_world_definition()."""
    from btrace.integrations.kios.domain_catalogue import KiosDomainBehaviorCatalogue

    catalogue = KiosDomainBehaviorCatalogue.from_world_definition(
        world_definition,
        world_definition_path=world_definition_path,
    )
    return import_catalogue(
        catalogue, semantic_dir, domain_id=domain_id, version=version
    )
