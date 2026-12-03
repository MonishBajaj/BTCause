"""KIOS semantic ontology adapter.

KIOS world_definition names action parameters (hand, tool, part) but does not
declare object types. Constants such as assembly parts are not typed here.
"""

from __future__ import annotations

from typing import List, Optional

from btrace.shared.semantic_ontology import InMemorySemanticOntology
from btrace.shared.semantic_types import TYPE_UNKNOWN, SymbolType


class KiosSemanticOntology(InMemorySemanticOntology):
    """Recoverable metadata only. Missing facts stay UNKNOWN."""

    def __init__(self) -> None:
        super().__init__()
        self.provenance = {
            "parameter_roles": "world_definition.action.template placeholders",
            "object_types": "not_declared_in_world_definition",
            "predicate_argument_roles": "not_unique_for_overloaded_relations",
        }

    def type_of(self, symbol: str) -> Optional[SymbolType]:
        return None

    def compatible_types(self, declared: Optional[str], observed: Optional[str]) -> str:
        if not declared or not observed:
            return TYPE_UNKNOWN
        return super().compatible_types(declared, observed)

    def predicate_argument_roles(self, predicate: str) -> Optional[List[str]]:
        # ``hold`` is used both as hold(hand, tool) and hold(tool, part).
        return None

    def predicate_argument_types(self, predicate: str) -> Optional[List[Optional[str]]]:
        return None
