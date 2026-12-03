from __future__ import annotations

from typing import Any, Dict, List

import networkx as nx

from btrace.shared.data_types import ChainOrderingResult, FailureNode


def build_chain_ordering(
    causal_graph: Any,
    confirmed_causes: List[FailureNode],
) -> ChainOrderingResult:
    """Topological order (restricted to confirmed), longest depths, downstream lists."""
    if causal_graph is None or not confirmed_causes:
        return ChainOrderingResult(
            topological_order=[],
            propagation_depth={},
            downstream_chain={},
        )

    G = causal_graph
    confirmed_set = {f.node_name for f in confirmed_causes}

    topo: List[str] = []
    if nx.is_directed_acyclic_graph(G):
        full_topo = list(nx.topological_sort(G))
        topo = [n for n in full_topo if n in confirmed_set]

    propagation_depth: Dict[str, int] = {}
    downstream_chain: Dict[str, List[str]] = {}

    for f in confirmed_causes:
        n = f.node_name
        if n not in G:
            propagation_depth[n] = 0
            downstream_chain[n] = []
            continue
        desc = sorted(nx.descendants(G, n))
        downstream_chain[n] = list(desc)
        if not desc:
            propagation_depth[n] = 0
            continue
        sub_nodes = set(desc) | {n}
        sub = G.subgraph(sub_nodes).copy()
        if nx.is_directed_acyclic_graph(sub):
            propagation_depth[n] = nx.dag_longest_path_length(sub)
        else:
            lengths = nx.single_source_shortest_path_length(G, n)
            propagation_depth[n] = max(lengths.values()) if lengths else 0

    return ChainOrderingResult(
        topological_order=topo,
        propagation_depth=propagation_depth,
        downstream_chain=downstream_chain,
    )
