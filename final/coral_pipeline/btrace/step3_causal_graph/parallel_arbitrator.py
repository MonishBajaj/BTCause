from __future__ import annotations

import warnings
from typing import Any, Dict, List, Set, Tuple

import networkx as nx

from btrace.shared.data_types import ProvenanceEdge


def arbitrate_parallel_failures(
    parallel_children: List[str],
    provenance_edges: List[ProvenanceEdge],
    dag: nx.DiGraph,
) -> Dict[str, Any]:
    """Determine causal ordering among failing children of a Parallel node.

    Builds a local directed dependency graph restricted to *parallel_children*
    using provenance edges (tick-precise write→read links), then classifies
    each node as belonging to one of three categories:

    ``"ordered"``
        ``List[Tuple[str, str]]`` — (upstream, downstream) pairs where a
        shared-state dependency was found.  An edge exists because the
        upstream node wrote a blackboard key that the downstream node read,
        establishing a causal ordering within the Parallel group.

    ``"concurrent"``
        ``List[str]`` — nodes with no provenance dependency on any other
        member of the group.  These are genuine co-root-causes with no
        evidence of ordering between them.

    ``"ambiguous"``
        ``List[str]`` — nodes involved in a dependency cycle (A writes a key
        B reads, and B writes a key A reads).  Cycle edges are removed and
        the participants are treated as concurrent causes with a warning.

    Parameters
    ----------
    parallel_children:
        Names of the failing nodes that share a Parallel parent.
    provenance_edges:
        Tick-precise write→read edges from ``build_provenance_edges``.
        Only edges where both endpoints are in *parallel_children* are used.
    dag:
        The current causal graph DiGraph (read-only; reserved for future
        cross-group lookups).
    """
    child_set: Set[str] = set(parallel_children)

    # Build a local dependency graph restricted to the parallel children.
    local_G: nx.DiGraph = nx.DiGraph()
    local_G.add_nodes_from(parallel_children)

    for pe in provenance_edges:
        if (
            pe.writer_node in child_set
            and pe.reader_node in child_set
            and pe.writer_node != pe.reader_node
        ):
            local_G.add_edge(pe.writer_node, pe.reader_node)

    # Detect cycles; remove cycle edges and record participants as ambiguous.
    ambiguous: List[str] = []
    if not nx.is_directed_acyclic_graph(local_G):
        cycles = list(nx.simple_cycles(local_G))
        warnings.warn(
            f"Dependency cycle(s) detected among parallel failure children "
            f"{parallel_children}: {cycles}. "
            f"Cycle participants will be treated as concurrent causes.",
            stacklevel=3,
        )
        cycle_participants: Set[str] = set()
        for cycle in cycles:
            cycle_participants.update(cycle)
        ambiguous = sorted(cycle_participants)

        # Remove all edges that involve a cycle participant so the remaining
        # graph is guaranteed acyclic before we extract ordered pairs.
        cycle_edges = [
            (u, v)
            for u, v in list(local_G.edges())
            if u in cycle_participants or v in cycle_participants
        ]
        local_G.remove_edges_from(cycle_edges)

    # Ordered pairs: edges surviving cycle removal.
    ordered: List[Tuple[str, str]] = list(local_G.edges())

    # Concurrent: nodes with no dependency edges remaining and not ambiguous.
    ambiguous_set: Set[str] = set(ambiguous)
    concurrent: List[str] = [
        n
        for n in local_G.nodes()
        if local_G.in_degree(n) == 0
        and local_G.out_degree(n) == 0
        and n not in ambiguous_set
    ]

    return {
        "ordered": ordered,
        "concurrent": concurrent,
        "ambiguous": ambiguous,
    }
