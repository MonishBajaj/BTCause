from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Dict, List

from btrace.shared.data_types import (
    BlackboardDelta,
    BlackboardReadRef,
    ControlFlowEntry,
    FailureNode,
    NodeEvent,
    TickRecord,
)


@dataclass
class TreeDefinition:
    name: str
    description: str
    known_root_cause: str
    expected_recursion_depth: int
    expected_provenance_edge_count: int
    expected_concurrent_causes: List[str]
    tick_records: List[TickRecord]
    structure_map: Dict[str, FailureNode]
    known_structure_root: str


def _repeat_cycle(base_records: List[TickRecord], n_cycles: int) -> List[TickRecord]:
    if not base_records:
        return []
    cycle_length = len(base_records)
    out: List[TickRecord] = []
    for cycle in range(n_cycles):
        offset = cycle * cycle_length
        for rec in base_records:
            new_rec = copy.deepcopy(rec)
            new_rec.tick = rec.tick + offset
            new_updates: List[BlackboardDelta] = []
            for delta in new_rec.blackboard_updates:
                new_updates.append(
                    BlackboardDelta(
                        tick=delta.tick + offset,
                        key=delta.key,
                        new_value=delta.new_value,
                        old_value=delta.old_value,
                        writer_node=delta.writer_node,
                    )
                )
            new_rec.blackboard_updates = new_updates
            out.append(new_rec)
    return out


def make_tree1() -> TreeDefinition:
    base_records: List[TickRecord] = []
    for tick in range(1, 11):
        base_records.append(
            TickRecord(
                tick=tick,
                node_events=[
                    NodeEvent("CheckPower", "Condition", "FAILURE"),
                    NodeEvent("MissionRoot", "Sequence", "FAILURE"),
                ],
                control_flow=[
                    ControlFlowEntry(
                        "PreflightSeq",
                        "Sequence",
                        ["CheckPower", "CheckComms"],
                        "FAILURE",
                        "CheckPower",
                    ),
                    ControlFlowEntry(
                        "MissionRoot",
                        "Sequence",
                        ["PreflightSeq"],
                        "FAILURE",
                        "PreflightSeq",
                    ),
                ],
                blackboard_state={"power_level": 12},
                blackboard_updates=[
                    BlackboardDelta(
                        tick=tick,
                        key="power_level",
                        new_value=12,
                        old_value=None,
                        writer_node="CheckPower",
                    )
                ],
                blackboard_reads=[],
            )
        )

    return TreeDefinition(
        name="SimpleSequence",
        description="Single failing condition in sequence with blocked sibling.",
        known_root_cause="CheckPower",
        expected_recursion_depth=0,
        expected_provenance_edge_count=0,
        expected_concurrent_causes=[],
        tick_records=_repeat_cycle(base_records, 10),
        structure_map={
            "MissionRoot": FailureNode(
                "MissionRoot",
                -1,
                "Sequence",
                0,
                0,
                1,
                None,
                None,
                [],
                [],
            ),
            "CheckPower": FailureNode(
                "CheckPower",
                -1,
                "Condition",
                2,
                0,
                2,
                "PreflightSeq",
                "Sequence",
                [],
                ["power_level"],
            ),
            "CheckComms": FailureNode(
                "CheckComms",
                -1,
                "Condition",
                2,
                1,
                2,
                "PreflightSeq",
                "Sequence",
                [],
                [],
            ),
        },
        known_structure_root="MissionRoot",
    )


def make_tree2() -> TreeDefinition:
    base_records: List[TickRecord] = []
    for tick in range(1, 11):
        node_events = [NodeEvent("ReadSensor", "Action", "FAILURE")]
        blackboard_reads: List[BlackboardReadRef] = []
        if tick >= 2:
            node_events.append(NodeEvent("ValidateData", "Action", "FAILURE"))
            blackboard_reads = [BlackboardReadRef("ValidateData", "sensor_data")]
        node_events.append(NodeEvent("MissionRoot", "Sequence", "FAILURE"))
        base_records.append(
            TickRecord(
                tick=tick,
                node_events=node_events,
                control_flow=[
                    ControlFlowEntry(
                        "SensorPipeline",
                        "Sequence",
                        ["ReadSensor", "ValidateData", "ComputeResult"],
                        "FAILURE",
                        "ReadSensor",
                    ),
                    ControlFlowEntry(
                        "MissionRoot",
                        "Sequence",
                        ["SensorPipeline"],
                        "FAILURE",
                        "SensorPipeline",
                    ),
                ],
                blackboard_state={"sensor_data": None},
                blackboard_updates=[
                    BlackboardDelta(
                        tick=tick,
                        key="sensor_data",
                        new_value=None,
                        old_value=None,
                        writer_node="ReadSensor",
                    )
                ],
                blackboard_reads=blackboard_reads,
            )
        )

    return TreeDefinition(
        name="ChainedDependency",
        description="Writer failure propagates to reader, then blocked tail action.",
        known_root_cause="ReadSensor",
        expected_recursion_depth=0,
        expected_provenance_edge_count=9,
        expected_concurrent_causes=[],
        tick_records=_repeat_cycle(base_records, 10),
        structure_map={
            "MissionRoot": FailureNode(
                "MissionRoot",
                -1,
                "Sequence",
                0,
                0,
                1,
                None,
                None,
                [],
                [],
            ),
            "ReadSensor": FailureNode(
                "ReadSensor",
                -1,
                "Action",
                2,
                0,
                3,
                "SensorPipeline",
                "Sequence",
                [],
                ["sensor_data"],
            ),
            "ValidateData": FailureNode(
                "ValidateData",
                -1,
                "Action",
                2,
                1,
                3,
                "SensorPipeline",
                "Sequence",
                ["sensor_data"],
                [],
            ),
            "ComputeResult": FailureNode(
                "ComputeResult",
                -1,
                "Action",
                2,
                2,
                3,
                "SensorPipeline",
                "Sequence",
                [],
                [],
            ),
        },
        known_structure_root="MissionRoot",
    )


def make_tree3() -> TreeDefinition:
    base_records: List[TickRecord] = []
    for tick in range(1, 11):
        node_events = [
            NodeEvent("InitSystem", "Action", "FAILURE"),
        ]
        blackboard_reads: List[BlackboardReadRef] = []
        control_flow = [
            ControlFlowEntry(
                "MissionRoot",
                "Sequence",
                ["InitSystem", "ConcurrentOps"],
                "FAILURE",
                "InitSystem",
            ),
            ControlFlowEntry(
                "ConcurrentOps",
                "Parallel",
                ["OpAlpha", "BranchBeta"],
                "FAILURE",
                None,
            ),
        ]
        if tick >= 2:
            node_events.append(NodeEvent("OpAlpha", "Action", "FAILURE"))
            blackboard_reads.append(BlackboardReadRef("OpAlpha", "system_ready"))
        if tick >= 3:
            node_events.append(NodeEvent("CheckBeta", "Condition", "FAILURE"))
            blackboard_reads.append(BlackboardReadRef("CheckBeta", "system_ready"))
            control_flow.append(
                ControlFlowEntry(
                    "BranchBeta",
                    "Sequence",
                    ["CheckBeta", "ExecBeta"],
                    "FAILURE",
                    "CheckBeta",
                )
            )
        node_events.append(NodeEvent("MissionRoot", "Sequence", "FAILURE"))
        base_records.append(
            TickRecord(
                tick=tick,
                node_events=node_events,
                control_flow=control_flow,
                blackboard_state={"system_ready": False},
                blackboard_updates=[
                    BlackboardDelta(
                        tick=tick,
                        key="system_ready",
                        new_value=False,
                        old_value=None if tick == 1 else False,
                        writer_node="InitSystem",
                    )
                ],
                blackboard_reads=blackboard_reads,
            )
        )

    return TreeDefinition(
        name="ParallelWithChain",
        description="Sequence leads to parallel branch; InitSystem is confirmed root via data propagation to parallel children.",
        known_root_cause="InitSystem",
        expected_recursion_depth=0,
        expected_provenance_edge_count=8,
        expected_concurrent_causes=[],
        tick_records=_repeat_cycle(base_records, 10),
        structure_map={
            "MissionRoot": FailureNode(
                "MissionRoot",
                -1,
                "Sequence",
                0,
                0,
                1,
                None,
                None,
                [],
                [],
            ),
            "InitSystem": FailureNode(
                "InitSystem",
                -1,
                "Action",
                1,
                0,
                2,
                "MissionRoot",
                "Sequence",
                [],
                ["system_ready"],
            ),
            "OpAlpha": FailureNode(
                "OpAlpha",
                -1,
                "Action",
                2,
                0,
                2,
                "ConcurrentOps",
                "Parallel",
                ["system_ready"],
                [],
            ),
            "CheckBeta": FailureNode(
                "CheckBeta",
                -1,
                "Condition",
                3,
                0,
                2,
                "BranchBeta",
                "Sequence",
                ["system_ready"],
                [],
            ),
            "ExecBeta": FailureNode(
                "ExecBeta",
                -1,
                "Action",
                3,
                1,
                2,
                "BranchBeta",
                "Sequence",
                [],
                [],
            ),
        },
        known_structure_root="MissionRoot",
    )


def make_tree4() -> TreeDefinition:
    base_records: List[TickRecord] = []
    for tick in range(1, 11):
        node_events = [
            NodeEvent("AcquireLock", "Action", "FAILURE"),
        ]
        control_flow = [
            ControlFlowEntry(
                "PrimaryPath",
                "Sequence",
                ["AcquireLock", "ExecuteTask"],
                "FAILURE",
                "AcquireLock",
            ),
            ControlFlowEntry(
                "RecoverySelector",
                "Selector",
                ["PrimaryPath", "FallbackPath"],
                "FAILURE",
                "PrimaryPath",
            ),
            ControlFlowEntry(
                "MissionRoot",
                "Sequence",
                ["RecoverySelector"],
                "FAILURE",
                "RecoverySelector",
            ),
        ]
        blackboard_reads: List[BlackboardReadRef] = []
        if tick >= 2:
            node_events.append(NodeEvent("CheckFallback", "Condition", "FAILURE"))
            blackboard_reads = [BlackboardReadRef("CheckFallback", "lock_token")]
            control_flow.insert(
                1,
                ControlFlowEntry(
                    "FallbackPath",
                    "Sequence",
                    ["CheckFallback", "RunFallback"],
                    "FAILURE",
                    "CheckFallback",
                ),
            )
        node_events.append(NodeEvent("MissionRoot", "Sequence", "FAILURE"))
        base_records.append(
            TickRecord(
                tick=tick,
                node_events=node_events,
                control_flow=control_flow,
                blackboard_state={"lock_token": None},
                blackboard_updates=[
                    BlackboardDelta(
                        tick=tick,
                        key="lock_token",
                        new_value=None,
                        old_value=None,
                        writer_node="AcquireLock",
                    )
                ],
                blackboard_reads=blackboard_reads,
            )
        )

    return TreeDefinition(
        name="SelectorFallback",
        description="Selector tries primary then fallback; both fail through data dependency.",
        known_root_cause="AcquireLock",
        expected_recursion_depth=0,
        expected_provenance_edge_count=9,
        expected_concurrent_causes=[],
        tick_records=_repeat_cycle(base_records, 10),
        structure_map={
            "MissionRoot": FailureNode(
                "MissionRoot",
                -1,
                "Sequence",
                0,
                0,
                1,
                None,
                None,
                [],
                [],
            ),
            "AcquireLock": FailureNode(
                "AcquireLock",
                -1,
                "Action",
                3,
                0,
                2,
                "PrimaryPath",
                "Sequence",
                [],
                ["lock_token"],
            ),
            "ExecuteTask": FailureNode(
                "ExecuteTask",
                -1,
                "Action",
                3,
                1,
                2,
                "PrimaryPath",
                "Sequence",
                [],
                [],
            ),
            "CheckFallback": FailureNode(
                "CheckFallback",
                -1,
                "Condition",
                3,
                0,
                2,
                "FallbackPath",
                "Sequence",
                ["lock_token"],
                [],
            ),
            "RunFallback": FailureNode(
                "RunFallback",
                -1,
                "Action",
                3,
                1,
                2,
                "FallbackPath",
                "Sequence",
                [],
                [],
            ),
        },
        known_structure_root="MissionRoot",
    )


def make_tree5() -> TreeDefinition:
    base_records: List[TickRecord] = []
    for tick in range(1, 11):
        node_events = [
            NodeEvent("ReadGPS", "Action", "FAILURE"),
        ]
        control_flow = [
            ControlFlowEntry(
                "EnvScan",
                "Sequence",
                ["ReadGPS", "ReadLidar"],
                "FAILURE",
                "ReadGPS",
            ),
            ControlFlowEntry(
                "PlanningPhase",
                "Sequence",
                ["EnvScan", "TaskSelector"],
                "FAILURE",
                "EnvScan",
            ),
            ControlFlowEntry(
                "MissionRoot",
                "Sequence",
                ["PlanningPhase"],
                "FAILURE",
                "PlanningPhase",
            ),
        ]
        blackboard_reads: List[BlackboardReadRef] = []
        if tick >= 2:
            node_events.append(NodeEvent("CheckGPS", "Condition", "FAILURE"))
            blackboard_reads.append(BlackboardReadRef("CheckGPS", "gps_fix"))
            control_flow.insert(
                1,
                ControlFlowEntry(
                    "NominalTask",
                    "Sequence",
                    ["CheckGPS", "Navigate"],
                    "FAILURE",
                    "CheckGPS",
                ),
            )
            control_flow.insert(
                2,
                ControlFlowEntry(
                    "TaskSelector",
                    "Selector",
                    ["NominalTask", "SafetyTask"],
                    "FAILURE",
                    "NominalTask",
                ),
            )
        if tick >= 3:
            node_events.append(NodeEvent("VerifyGPS", "Condition", "FAILURE"))
            blackboard_reads.append(BlackboardReadRef("VerifyGPS", "gps_fix"))
            control_flow.insert(
                2,
                ControlFlowEntry(
                    "SafetyTask",
                    "Sequence",
                    ["VerifyGPS", "HoldPos"],
                    "FAILURE",
                    "VerifyGPS",
                ),
            )
        node_events.append(NodeEvent("MissionRoot", "Sequence", "FAILURE"))
        base_records.append(
            TickRecord(
                tick=tick,
                node_events=node_events,
                control_flow=control_flow,
                blackboard_state={"gps_fix": False},
                blackboard_updates=[
                    BlackboardDelta(
                        tick=tick,
                        key="gps_fix",
                        new_value=False,
                        old_value=None if tick == 1 else False,
                        writer_node="ReadGPS",
                    )
                ],
                blackboard_reads=blackboard_reads,
            )
        )

    return TreeDefinition(
        name="DeepCascade",
        description="Deep sequence-selector cascade with dual downstream readers.",
        known_root_cause="ReadGPS",
        expected_recursion_depth=0,
        expected_provenance_edge_count=8,
        expected_concurrent_causes=[],
        tick_records=_repeat_cycle(base_records, 10),
        structure_map={
            "MissionRoot": FailureNode(
                "MissionRoot",
                -1,
                "Sequence",
                0,
                0,
                1,
                None,
                None,
                [],
                [],
            ),
            "ReadGPS": FailureNode(
                "ReadGPS",
                -1,
                "Action",
                3,
                0,
                2,
                "EnvScan",
                "Sequence",
                [],
                ["gps_fix"],
            ),
            "ReadLidar": FailureNode(
                "ReadLidar",
                -1,
                "Condition",
                3,
                1,
                2,
                "EnvScan",
                "Sequence",
                [],
                [],
            ),
            "CheckGPS": FailureNode(
                "CheckGPS",
                -1,
                "Condition",
                4,
                0,
                2,
                "NominalTask",
                "Sequence",
                ["gps_fix"],
                [],
            ),
            "Navigate": FailureNode(
                "Navigate",
                -1,
                "Action",
                4,
                1,
                2,
                "NominalTask",
                "Sequence",
                [],
                [],
            ),
            "VerifyGPS": FailureNode(
                "VerifyGPS",
                -1,
                "Condition",
                4,
                0,
                2,
                "SafetyTask",
                "Sequence",
                ["gps_fix"],
                [],
            ),
            "HoldPos": FailureNode(
                "HoldPos",
                -1,
                "Action",
                4,
                1,
                2,
                "SafetyTask",
                "Sequence",
                [],
                [],
            ),
        },
        known_structure_root="MissionRoot",
    )


def build_tree1_simple() -> tuple[List[TickRecord], Dict[str, FailureNode], str]:
    tree = make_tree1()
    return tree.tick_records, tree.structure_map, tree.known_structure_root


def build_tree2_chained() -> tuple[List[TickRecord], Dict[str, FailureNode], str]:
    tree = make_tree2()
    return tree.tick_records, tree.structure_map, tree.known_structure_root


def build_tree3_parallel() -> tuple[List[TickRecord], Dict[str, FailureNode], str]:
    tree = make_tree3()
    return tree.tick_records, tree.structure_map, tree.known_structure_root


def build_tree4_selector() -> tuple[List[TickRecord], Dict[str, FailureNode], str]:
    tree = make_tree4()
    return tree.tick_records, tree.structure_map, tree.known_structure_root


def build_tree5_deep() -> tuple[List[TickRecord], Dict[str, FailureNode], str]:
    tree = make_tree5()
    return tree.tick_records, tree.structure_map, tree.known_structure_root
