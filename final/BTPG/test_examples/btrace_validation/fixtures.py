"""
fixtures.py — Shared test data rebuilt from REAL codebase output.

Key facts confirmed from real system inspection:

1. Structure map has NO null-root node.
   Every node has parent_name="Sequence" (string). _infer_root_name Option 1
   never fires. It always falls to frequency/depth heuristics.

2. Tick records use RUNNING for all action steps during execution.
   No SUCCESS events for actions. The final tick (tick 11 in baseline) is a
   GOAL CHECK node with a compound name like:
   "IsClose(microwave) & IsIn(cutlets,microwave) & IsSwitchedOn(computer) & IsSwitchedOn(tv)"
   with status SUCCESS. This is what recompute_mission_outcome sees.

3. For block_action faults: RUNNING tick for the action, then a synthetic
   FAILURE tick for the same action on the next tick number.

4. For remove_predicate faults: RUNNING ticks up to the point of failure,
   then an anonymous "?fails" Condition FAILURE tick.

5. The goal check node name is NOT in the structure_map (confirmed by
   structure_map coverage: 11/12, unique_missing=1).
   recompute_mission_outcome finds it in the last tick and returns SUCCESS
   because its status is SUCCESS. This is how baseline SUCCESS is detected.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

# ── Standalone dataclass stubs (replaced by real imports when available) ───────
@dataclass
class NodeEvent:
    node_name: str
    node_type: str
    status: str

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
    control_flow: list = field(default_factory=list)
    blackboard_state: Dict[str, Any] = field(default_factory=dict)
    blackboard_updates: List[BlackboardDelta] = field(default_factory=list)
    blackboard_reads: List[BlackboardReadRef] = field(default_factory=list)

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


# ── Real goal-check node name (tick 11 in baseline) ───────────────────────────
# This is the compound name the planner emits when the goal is checked.
# It appears in the last tick with status=SUCCESS for a successful run.
GOAL_CHECK_NODE = (
    "IsClose(microwave) & IsIn(cutlets,microwave) "
    "& IsSwitchedOn(computer) & IsSwitchedOn(tv)"
)


# ── Real structure map ─────────────────────────────────────────────────────────
# Built from btrace_outputs/vh/structure_map.json
# ALL nodes have parent_name="Sequence" — no null root exists.

def make_real_structure_map() -> Dict[str, FailureNode]:
    nodes = [
        # (name, node_type, depth, child_index, sibling_count)
        ("IsSwitchedOn(tv)",               "Action", 5, 0, 6),
        ("IsSwitchedOn(computer)",         "Action", 5, 2, 6),
        ("IsClose(microwave)",             "Action", 3, 2, 5),
        ("IsIn(cutlets,microwave)",        "Action", 5, 3, 6),
        ("IsSwitchedOff(computer)",        "Action", 3, 0, 5),
        ("IsLeftHandEmpty(self)",          "Action", 3, 1, 5),
        ("IsNear(self,computer)",          "Action", 5, 5, 6),
        ("SwitchOn(microwave)",            "Action", 4, 1, 2),
        ("IsStanding(self)",               "Action", 3, 4, 5),
        ("Walk(computer)",                 "Action", 4, 1, 2),
        ("SwitchOn(computer)",             "Action", 2, 1, 2),
        ("IsOpen(microwave)",              "Action", 5, 1, 5),
        ("IsNear(self,microwave)",         "Action", 5, 5, 6),
        ("Close(microwave)",               "Action", 2, 1, 2),
        ("IsSwitchedOn(microwave)",        "Action", 5, 6, 7),
        ("SwitchOff(microwave)",           "Action", 4, 1, 2),
        ("IsNear(self,tv)",                "Action", 5, 4, 6),
        ("IsSwitchedOff(tv)",              "Action", 3, 3, 5),
        ("SwitchOn(tv)",                   "Action", 2, 1, 2),
        ("Walk(cutlets)",                  "Action", 2, 1, 2),
        ("Walk(microwave)",                "Action", 2, 1, 2),
        ("Walk(tv)",                       "Action", 4, 1, 2),
        ("SwitchOff(computer)",            "Action", 4, 1, 2),
        ("IsLeftHolding(self,cutlets)",    "Action", 5, 2, 5),
        ("LeftPutIn(cutlets,microwave)",   "Action", 2, 1, 2),
        ("IsRightHolding(self,cutlets)",   "Action", 5, 3, 7),
        ("RightPutIn(cutlets,microwave)",  "Action", 4, 1, 2),
        ("IsNear(self,cutlets)",           "Action", 5, 4, 7),
        ("LeftGrab(cutlets)",              "Action", 2, 1, 2),
        ("IsRightHandEmpty(self)",         "Action", 5, 3, 7),
        ("RightGrab(cutlets)",             "Action", 4, 1, 2),
        ("Open(microwave)",                "Action", 2, 1, 2),
        ("SwitchOff(tv)",                  "Action", 4, 1, 2),
    ]
    smap: Dict[str, FailureNode] = {}
    for name, ntype, depth, cidx, scount in nodes:
        smap[name] = FailureNode(
            node_name=name, tick=-1, node_type=ntype,
            depth=depth, child_index=cidx, sibling_count=scount,
            parent_name="Sequence",  # real value — NOT None
            parent_type="Sequence",
            blackboard_reads=[], blackboard_writes=[],
        )
    return smap

# Alias
def make_vh_structure_map() -> Dict[str, FailureNode]:
    return make_real_structure_map()


# ── Tick helpers ───────────────────────────────────────────────────────────────

def _running(tick: int, name: str,
             reads: List[BlackboardReadRef] = None,
             updates: List[BlackboardDelta] = None) -> TickRecord:
    return TickRecord(
        tick=tick,
        node_events=[NodeEvent(name, "Action", "RUNNING")],
        blackboard_reads=reads or [],
        blackboard_updates=updates or [],
    )

def _failure(tick: int, name: str, ntype: str = "Action") -> TickRecord:
    return TickRecord(tick=tick,
                      node_events=[NodeEvent(name, ntype, "FAILURE")])

def _goal_success(tick: int) -> TickRecord:
    """Real final tick in a successful baseline run — goal check node."""
    return TickRecord(tick=tick,
                      node_events=[NodeEvent(GOAL_CHECK_NODE, "Condition", "SUCCESS")])

def _anon_failure(tick: int) -> TickRecord:
    """Anonymous ?fails node — emitted by planner on predicate removal failure."""
    return TickRecord(tick=tick,
                      node_events=[NodeEvent("?fails", "Condition", "FAILURE")])


# ── BASELINE — verified from real run (12 ticks, SUCCESS) ─────────────────────

def make_baseline_ticks() -> List[TickRecord]:
    """
    Exact tick format from real baseline run.
    Ticks 0-10: action RUNNING events.
    Tick 11: goal-check Condition node with status SUCCESS.
    recompute_mission_outcome finds this node, sees SUCCESS, returns SUCCESS.
    """
    actions = [
        "Walk(microwave)", "Open(microwave)", "Walk(cutlets)",
        "LeftGrab(cutlets)", "Walk(microwave)", "LeftPutIn(cutlets,microwave)",
        "Close(microwave)", "Walk(tv)", "SwitchOn(tv)",
        "Walk(computer)", "SwitchOn(computer)",
    ]
    ticks = [_running(i, name) for i, name in enumerate(actions)]
    ticks.append(_goal_success(11))
    return ticks


# ── block_open_microwave — VERIFIED from real run (3 ticks, FAILURE) ──────────

def make_block_open_microwave_ticks() -> List[TickRecord]:
    return [
        _running(0, "Walk(microwave)",
                 reads=[BlackboardReadRef("Walk(microwave)", "IsStanding(self)")]),
        _running(1, "Open(microwave)",
                 reads=[
                     BlackboardReadRef("Open(microwave)", "IsClose(microwave)"),
                     BlackboardReadRef("Open(microwave)", "IsNear(self,microwave)"),
                     BlackboardReadRef("Open(microwave)", "IsLeftHandEmpty(self)"),
                 ],
                 updates=[BlackboardDelta(1, "IsNear(self,microwave)", True, None, "Walk(microwave)")]),
        _failure(2, "Open(microwave)"),
    ]


# ── block_walk_microwave (2 ticks, FAILURE) ────────────────────────────────────

def make_block_walk_microwave_ticks() -> List[TickRecord]:
    return [
        _running(0, "Walk(microwave)",
                 reads=[BlackboardReadRef("Walk(microwave)", "IsStanding(self)")]),
        _failure(1, "Walk(microwave)"),
    ]


# ── block_leftgrab_cutlets (5 ticks, FAILURE) ─────────────────────────────────

def make_block_leftgrab_cutlets_ticks() -> List[TickRecord]:
    return [
        _running(0, "Walk(microwave)"),
        _running(1, "Open(microwave)",
                 updates=[BlackboardDelta(1, "IsNear(self,microwave)", True, None, "Walk(microwave)")]),
        _running(2, "Walk(cutlets)"),
        _running(3, "LeftGrab(cutlets)"),
        _failure(4, "LeftGrab(cutlets)"),
    ]


# ── block_close_microwave (8 ticks, FAILURE) — Gap 2 ─────────────────────────

def make_block_close_microwave_ticks() -> List[TickRecord]:
    return [
        _running(0, "Walk(microwave)"),
        _running(1, "Open(microwave)"),
        _running(2, "Walk(cutlets)"),
        _running(3, "LeftGrab(cutlets)"),
        _running(4, "Walk(microwave)"),          # second Walk(microwave) — causes freq tie
        _running(5, "LeftPutIn(cutlets,microwave)"),
        _running(6, "Close(microwave)"),
        _failure(7, "Close(microwave)"),
    ]


# ── block_switchon_tv (10 ticks, FAILURE) — Gap 2 ────────────────────────────

def make_block_switchon_tv_ticks() -> List[TickRecord]:
    return [
        _running(0, "Walk(microwave)"),
        _running(1, "Open(microwave)"),
        _running(2, "Walk(cutlets)"),
        _running(3, "LeftGrab(cutlets)"),
        _running(4, "Walk(microwave)"),          # second Walk(microwave)
        _running(5, "LeftPutIn(cutlets,microwave)"),
        _running(6, "Close(microwave)"),
        _running(7, "Walk(tv)"),
        _running(8, "SwitchOn(tv)"),
        _failure(9, "SwitchOn(tv)"),
    ]


# ── remove_isopen_microwave_t3 (5 ticks, ?fails) — Gap 1 ─────────────────────

def make_remove_isopen_microwave_ticks() -> List[TickRecord]:
    return [
        _running(0, "Walk(microwave)"),
        _running(1, "Open(microwave)"),
        _running(2, "Walk(cutlets)"),
        _running(3, "LeftGrab(cutlets)"),
        _anon_failure(4),    # ?fails — NOT in structure_map
    ]


# ── remove_isleftholding_t4 (6 ticks, ?fails) — Gap 1 ────────────────────────

def make_remove_isleftholding_ticks() -> List[TickRecord]:
    return [
        _running(0, "Walk(microwave)"),
        _running(1, "Open(microwave)"),
        _running(2, "Walk(cutlets)"),
        _running(3, "LeftGrab(cutlets)"),
        _running(4, "Walk(microwave)"),
        _anon_failure(5),
    ]


# ── Negative controls ─────────────────────────────────────────────────────────

def make_noop_fridge_ticks() -> List[TickRecord]:
    return make_baseline_ticks()


# ── Scenario registry ─────────────────────────────────────────────────────────

SCENARIOS = {
    "baseline":               (make_baseline_ticks,              "SUCCESS", None,                  None),
    "block_walk_microwave":   (make_block_walk_microwave_ticks,  "FAILURE", "Walk(microwave)",     None),
    "block_open_microwave":   (make_block_open_microwave_ticks,  "FAILURE", "Open(microwave)",     None),
    "block_leftgrab_cutlets": (make_block_leftgrab_cutlets_ticks,"FAILURE", "LeftGrab(cutlets)",   None),
    "block_close_microwave":  (make_block_close_microwave_ticks, "FAILURE", "Close(microwave)",    "GAP2"),
    "block_switchon_tv":      (make_block_switchon_tv_ticks,     "FAILURE", "SwitchOn(tv)",        "GAP2"),
    "remove_isopen_microwave":(make_remove_isopen_microwave_ticks,"FAILURE",None,                  "GAP1"),
    "remove_isleftholding":   (make_remove_isleftholding_ticks,  "FAILURE", None,                  "GAP1"),
    "noop_fridge":            (make_noop_fridge_ticks,           "SUCCESS", None,                  None),
}

# ── Structural facts about the real system ────────────────────────────────────
REAL_SYSTEM_FACTS = {
    "structure_map_has_no_null_root": True,
    "action_ticks_use_running_status": True,
    "baseline_last_tick_is_goal_check_success": True,
    "goal_check_node_not_in_structure_map": True,
    "goal_check_node_name": GOAL_CHECK_NODE,
}