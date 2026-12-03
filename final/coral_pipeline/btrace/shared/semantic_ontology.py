"""Optional semantic ontology. Absence yields UNKNOWN type/role status."""

from __future__ import annotations

from typing import Dict, List, Mapping, Optional, Protocol

from btrace.shared.semantic_types import (
    TYPE_UNKNOWN,
    SymbolType,
    compatible_types,
)


class SemanticOntologyProvider(Protocol):
    def type_of(self, symbol: str) -> Optional[SymbolType]:
        ...

    def compatible_types(self, declared: Optional[str], observed: Optional[str]) -> str:
        ...

    def predicate_argument_roles(self, predicate: str) -> Optional[List[str]]:
        ...

    def predicate_argument_types(self, predicate: str) -> Optional[List[Optional[str]]]:
        ...


class InMemorySemanticOntology:
    """Generic test ontology. Names remain opaque."""

    def __init__(
        self,
        *,
        symbol_types: Optional[Mapping[str, SymbolType]] = None,
        type_registry: Optional[Mapping[str, SymbolType]] = None,
        predicate_roles: Optional[Mapping[str, List[str]]] = None,
        predicate_types: Optional[Mapping[str, List[Optional[str]]]] = None,
    ) -> None:
        self._symbol_types = dict(symbol_types or {})
        self._registry = dict(type_registry or {})
        for spec in self._symbol_types.values():
            self._registry.setdefault(spec.name, spec)
        self._predicate_roles = {k: list(v) for k, v in (predicate_roles or {}).items()}
        self._predicate_types = {k: list(v) for k, v in (predicate_types or {}).items()}

    def type_of(self, symbol: str) -> Optional[SymbolType]:
        return self._symbol_types.get(str(symbol))

    def compatible_types(self, declared: Optional[str], observed: Optional[str]) -> str:
        if not declared or not observed:
            return TYPE_UNKNOWN
        return compatible_types(declared, observed, self._registry)

    def predicate_argument_roles(self, predicate: str) -> Optional[List[str]]:
        roles = self._predicate_roles.get(str(predicate))
        return None if roles is None else list(roles)

    def predicate_argument_types(self, predicate: str) -> Optional[List[Optional[str]]]:
        types = self._predicate_types.get(str(predicate))
        return None if types is None else list(types)
