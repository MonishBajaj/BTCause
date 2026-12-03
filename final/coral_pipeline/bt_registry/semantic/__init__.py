"""Behavior-level semantic knowledge package (Registry R2/R3/R4/R5)."""

from bt_registry.semantic.api import (
    BehaviorSemanticStore,
    eligible_for_future_btrace_semantic_use,
    find_consumers,
    find_producers,
    get_behavior_knowledge,
    get_executable_template_ref,
    get_parameter_roles,
)
from bt_registry.semantic.catalogue_provider import DomainCatalogueKnowledgeProvider
from bt_registry.semantic.candidate_discovery import (
    DISCOVERY_CATALOGUE_ONLY,
    DISCOVERY_CATALOGUE_PLUS_REGISTRY,
    RegistryDiscoveryCatalogue,
)
from bt_registry.semantic.knowledge import (
    COMPLETENESS_COMPLETE_DECLARED,
    COMPLETENESS_INFERRED,
    COMPLETENESS_PARTIAL_DECLARED,
    COMPLETENESS_UNKNOWN,
    BehaviorKnowledgeEntry,
)
from bt_registry.semantic.provider import (
    FORBIDDEN_PROVIDER_METHODS,
    BehaviorKnowledgeProvider,
    KnowledgeAudit,
)
from bt_registry.semantic.registry_provider import RegistryBehaviorKnowledgeProvider
from bt_registry.semantic.store import SemanticConflictError
from bt_registry.semantic.template import (
    MATERIALIZER_EXISTING,
    MATERIALIZER_REGISTRY,
    assert_frozen_intervention,
    get_template_materializer_mode,
    parse_template_ref,
    reset_template_query_stats,
    template_query_stats,
)
from bt_registry.semantic.template_materializer import (
    RegistryTemplateMaterializer,
    try_registry_materialize,
)
from bt_registry.semantic.index import (
    rebuild_semantic_indexes,
    predicate_functor_key,
)

__all__ = [
    "BehaviorKnowledgeEntry",
    "BehaviorKnowledgeProvider",
    "BehaviorSemanticStore",
    "COMPLETENESS_COMPLETE_DECLARED",
    "COMPLETENESS_INFERRED",
    "COMPLETENESS_PARTIAL_DECLARED",
    "COMPLETENESS_UNKNOWN",
    "DomainCatalogueKnowledgeProvider",
    "DISCOVERY_CATALOGUE_ONLY",
    "DISCOVERY_CATALOGUE_PLUS_REGISTRY",
    "FORBIDDEN_PROVIDER_METHODS",
    "KnowledgeAudit",
    "MATERIALIZER_EXISTING",
    "MATERIALIZER_REGISTRY",
    "RegistryBehaviorKnowledgeProvider",
    "RegistryDiscoveryCatalogue",
    "RegistryTemplateMaterializer",
    "SemanticConflictError",
    "assert_frozen_intervention",
    "eligible_for_future_btrace_semantic_use",
    "find_consumers",
    "find_producers",
    "get_behavior_knowledge",
    "get_executable_template_ref",
    "get_parameter_roles",
    "get_template_materializer_mode",
    "parse_template_ref",
    "predicate_functor_key",
    "rebuild_semantic_indexes",
    "reset_template_query_stats",
    "template_query_stats",
    "try_registry_materialize",
]
