from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from btrace.shared.effect_commit import BehaviorEffectCommit

_ALLOWED_NODE_TYPES = frozenset(
    {"Action", "Condition", "Sequence", "Selector", "Parallel", "Decorator"}
)
_ALLOWED_STATUS = frozenset({"SUCCESS", "FAILURE", "RUNNING"})

ANONYMOUS_NODE_SENTINEL_DEPTH = 999


@dataclass
class NodeEvent:
    node_name: str
    node_type: str
    status: str

    def __post_init__(self) -> None:
        if self.node_type not in _ALLOWED_NODE_TYPES:
            raise ValueError(f"Unsupported node_type: {self.node_type}")
        if self.status not in _ALLOWED_STATUS:
            raise ValueError(f"Unsupported status: {self.status}")


@dataclass
class ControlFlowEntry:
    composite_name: str
    composite_type: str
    children: List[str]
    final_status: str
    failed_child: Optional[str] = None


@dataclass
class BlackboardDelta:
    tick: int
    key: str
    new_value: Any
    old_value: Optional[Any] = None
    writer_node: Optional[str] = None


@dataclass
class BlackboardReadRef:
    node_name: str
    key: str


@dataclass
class TickRecord:
    tick: int
    node_events: List[NodeEvent]
    control_flow: List[ControlFlowEntry]
    blackboard_state: Dict[str, Any] = field(default_factory=dict)
    blackboard_updates: List[BlackboardDelta] = field(default_factory=list)
    blackboard_reads: List[BlackboardReadRef] = field(default_factory=list)
    effect_commits: List[BehaviorEffectCommit] = field(default_factory=list)


@dataclass
class FailureNode:
    node_name: str
    tick: int
    node_type: str
    depth: int
    child_index: int
    sibling_count: int
    parent_name: Optional[str] = None
    parent_type: Optional[str] = None
    blackboard_reads: List[str] = field(default_factory=list)
    blackboard_writes: List[str] = field(default_factory=list)


@dataclass
class FrequentPattern:
    pattern: List[Tuple[str, Optional[str], str]]
    support: int
    tick_ranges: List[Tuple[int, int]]


@dataclass
class ChangePoint:
    tick: int
    magnitude: float
    before_mean: float
    after_mean: float


@dataclass
class ProvenanceEdge:
    """Tick-precise write→read link between two blackboard-accessing nodes.

    Produced by ``build_provenance_edges`` in structure_extractor.py using
    last-write-wins semantics: for each read of key K at tick T, the writer
    is the node that most recently wrote K strictly before T.
    """
    writer_node: str
    reader_node: str
    key: str
    write_tick: int
    read_tick: int


@dataclass
class CausalGraphResult:
    graph: Any = field(default=None, repr=False)
    failure_nodes: List[FailureNode] = field(default_factory=list)
    edge_evidence: Dict = field(default_factory=dict)
    concurrent_causes: List[str] = field(default_factory=list)

    def get_candidates(self) -> List[FailureNode]:
        """Failure nodes that are sinks (out_degree 0) in the causal graph."""
        import networkx as nx

        if self.graph is None:
            return []
        by_name: Dict[str, FailureNode] = {f.node_name: f for f in self.failure_nodes}
        sinks = [n for n in self.graph.nodes() if self.graph.out_degree(n) == 0]
        out: List[FailureNode] = []
        for n in sinks:
            if n in by_name:
                out.append(by_name[n])
        return out


@dataclass
class ConcurrentRootCause:
    """Two or more upstream nodes that simultaneously pass HP — concurrent root causes."""
    node_names: List[str]
    proximate_cause: str


@dataclass
class RootCauseResult:
    """Result of the upstream DAG recursion triggered after HP confirms a proximate cause."""
    root_cause: str
    proximate_cause: str
    is_concurrent: bool = False
    concurrent_root_cause: Optional[ConcurrentRootCause] = None
    recursion_depth: int = 0
    unresolvable_predecessors: List[str] = field(default_factory=list)


@dataclass
class CausalityResult:
    node_name: str
    tick: int
    is_actual_cause: bool
    responsibility: float
    contingency_set: List[str]
    ac1_passed: bool
    ac2_passed: bool
    ac3_passed: bool
    intervention_result: str
    root_cause_result: Optional[RootCauseResult] = None
    counterfactual_method: Optional[str] = None
    counterfactual_root_status: Optional[str] = None
    counterfactual_outcome: Optional[str] = None
    intervention_taxonomy: Optional[str] = None
    observed_status: Optional[str] = None
    intervened_status: Optional[str] = None
    unknown_node_count: Optional[int] = None
    newly_reachable_count: Optional[int] = None


@dataclass
class ChainOrderingResult:
    topological_order: List[str]
    propagation_depth: Dict[str, int]
    downstream_chain: Dict[str, List[str]]


@dataclass
class MissionExplanation:
    mission_outcome: str
    root_cause: Optional[dict]
    causal_chain: List[dict]
    node_summaries: List[dict]
    timeline: List[dict]
    temporal_context: dict
    blackboard_narrative: List[str]


@dataclass
class MERITResult:
    temporal_accuracy: float
    causal_consistency: float
    composite: float
    details: Dict[str, Any]
