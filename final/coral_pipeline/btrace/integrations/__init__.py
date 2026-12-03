"""External system adapters (e.g. BTPG symbolic execution → BTrace TickRecords)."""

from btrace.integrations import symbol_table
from btrace.integrations.btpg import (
    BTPGSymbolicTickAdapter,
    build_structure_map_aliases,
    canonical_node_name,
    is_synthetic_planner_node_name,
    raw_planner_node_label,
    structure_map_from_btml,
    validate_tick_records_against_structure_map,
)
from btrace.integrations.phase3_6_validation import print_phase36_validation_summary
from btrace.integrations.provenance_runner import ProvenanceBTRACERunner

__all__ = [
    "symbol_table",
    "BTPGSymbolicTickAdapter",
    "structure_map_from_btml",
    "build_structure_map_aliases",
    "canonical_node_name",
    "is_synthetic_planner_node_name",
    "raw_planner_node_label",
    "validate_tick_records_against_structure_map",
    "ProvenanceBTRACERunner",
    "print_phase36_validation_summary",
]
