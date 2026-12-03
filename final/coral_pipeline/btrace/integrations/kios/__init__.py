"""
KIOS ↔ BTrace integration (JSON behavior trees, assembly domain).

Mirrors the responsibilities of :mod:`btrace.integrations.btpg` for KIOS:
structure map, tick capture, symbolic runtime, and artifact export.  The BTML /
BTPG path is untouched; both integrations feed the same core pipeline.

Only :mod:`btrace.integrations.kios.symbolic_runner` and
:mod:`btrace.integrations.kios.stewardship_hook` need kios-main installed; the
naming, blackboard, structure-map, tick-adapter, and pipeline modules work from
KIOS JSON alone.
"""

from btrace.integrations.kios.naming import (
    ParsedKiosName,
    btrace_node_type,
    canonical_kios_name,
    parse_kios_name,
    parse_kios_node_type,
)
from btrace.integrations.kios.contracts import (
    KiosBehaviorContractProvider,
    ground_from_world_definition,
    load_world_definition,
)
from btrace.integrations.kios.domain_catalogue import KiosDomainBehaviorCatalogue
from btrace.integrations.kios.ontology import KiosSemanticOntology
from btrace.integrations.kios.pipeline import (
    KiosBtraceArtifacts,
    run_btrace_on_kios_trace,
)
from btrace.integrations.kios.structure_map import (
    goal_predicates_from_skeleton,
    structure_map_from_kios_skeleton,
    structure_map_from_kios_tree,
    writer_lookup_from_structure_map,
)
from btrace.integrations.kios.tick_adapter import KiosTickAdapter, status_name
from btrace.integrations.kios.world_blackboard import (
    blackboard_deltas,
    object_property_key,
    predicate_key,
    remove_predicate_from_world,
    world_to_blackboard,
)

__all__ = [
    "KiosBehaviorContractProvider",
    "KiosDomainBehaviorCatalogue",
    "KiosSemanticOntology",
    "KiosBtraceArtifacts",
    "KiosTickAdapter",
    "ParsedKiosName",
    "blackboard_deltas",
    "btrace_node_type",
    "canonical_kios_name",
    "goal_predicates_from_skeleton",
    "ground_from_world_definition",
    "load_world_definition",
    "object_property_key",
    "parse_kios_name",
    "parse_kios_node_type",
    "predicate_key",
    "remove_predicate_from_world",
    "run_btrace_on_kios_trace",
    "status_name",
    "structure_map_from_kios_skeleton",
    "structure_map_from_kios_tree",
    "world_to_blackboard",
    "writer_lookup_from_structure_map",
]
