"""KIOS ↔ BTrace integration tests (mirrors the BTML/BTPG coverage for KIOS JSON)."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

import pytest

from btrace.integrations.kios import (
    KiosTickAdapter,
    canonical_kios_name,
    goal_predicates_from_skeleton,
    parse_kios_name,
    run_btrace_on_kios_trace,
    structure_map_from_kios_skeleton,
    structure_map_from_kios_tree,
    world_to_blackboard,
    writer_lookup_from_structure_map,
)
from btrace.integrations.kios.naming import display_kios_name
from btrace.integrations.kios.world_blackboard import (
    blackboard_deltas,
    remove_predicate_from_world,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
KIOS_PACKAGE = REPO_ROOT / "kios-main" / "kios_bt_planning"
KIOS_DATA = REPO_ROOT / "kios-main" / "data"
LAMP_FIXTURE = REPO_ROOT / "kios-main" / "experiments" / "lamp" / "iterative_record" / "0" / "result.json"


def _keys_for_display(smap, display: str):
    return [k for k in smap if display_kios_name(k) == display]


def _entry(smap, display: str):
    keys = _keys_for_display(smap, display)
    assert len(keys) == 1, (display, keys)
    return smap[keys[0]]


def _has_display(smap, display: str) -> bool:
    return bool(_keys_for_display(smap, display))


def _kios_available() -> bool:
    if not KIOS_PACKAGE.is_dir() or not LAMP_FIXTURE.is_file():
        return False
    if str(KIOS_PACKAGE) not in sys.path:
        sys.path.insert(0, str(KIOS_PACKAGE))
    os.environ.setdefault("KIOS_DATA_DIR", str(KIOS_DATA))
    try:
        import py_trees  # noqa: F401
        from kios_bt.behavior_nodes import ActionNodeSim  # noqa: F401
        from kios_world.world_interface import WorldInterface  # noqa: F401
    except Exception:
        return False
    return True


KIOS_AVAILABLE = _kios_available()
requires_kios = pytest.mark.skipif(not KIOS_AVAILABLE, reason="kios_bt_planning not importable")


# --------------------------------------------------------------------------- #
# Fixtures / doubles
# --------------------------------------------------------------------------- #


class FakeNode:
    """Duck-typed py_trees node using KIOS's mangled display names."""

    def __init__(self, name: str, status: Optional[str] = None, children: Optional[List["FakeNode"]] = None):
        # KIOS's fix_node_name quotes the name and breaks the line after the colon.
        self.name = '"{}"'.format(name.replace(":", ":\n", 1))
        self.status = status
        self.children = children or []


SKELETON: Dict[str, Any] = {
    "summary": "selector to hold the clampgripper",
    "name": "selector: change_tool(left_hand, defaultgripper, clampgripper)",
    "children": [
        {
            "summary": "the target",
            "name": "target: hold(left_hand, clampgripper)",
        },
        {
            "summary": "sequence to change the tool",
            "name": "sequence: change_tool(left_hand, defaultgripper, clampgripper)",
            "children": [
                {
                    "summary": "the hand holds the default gripper",
                    "name": "precondition: hold(left_hand, defaultgripper)",
                },
                {
                    "summary": "change the tool",
                    "name": "action: change_tool(left_hand, defaultgripper, clampgripper)",
                },
            ],
        },
    ],
}

WORLD: Dict[str, Any] = {
    "objects": [
        {"name": "defaultgripper", "properties": ["is_empty"]},
        {"name": "left_hand", "properties": []},
    ],
    "constraints": [
        {"source": "clampgripper", "name": "can_manipulate", "target": "lampbulb"}
    ],
    "relations": [{"source": "left_hand", "name": "hold", "target": "defaultgripper"}],
}


def _ground_action(predicate: str, params: List[str]):
    """Stand-in for KIOS ground_action so pure tests need no KIOS install."""
    if predicate != "change_tool":
        return [], []
    hand, old_tool, new_tool = params
    precondition = [
        {"property_name": "hold", "object_name": hand, "property_value": old_tool, "status": True}
    ]
    effect = [
        {"property_name": "hold", "object_name": hand, "property_value": new_tool, "status": True}
    ]
    return precondition, effect


# --------------------------------------------------------------------------- #
# Naming
# --------------------------------------------------------------------------- #


def test_canonical_name_undoes_kios_display_mangling():
    assert canonical_kios_name('"action:\n pick_up(left_hand, clampgripper, gear1)"') == (
        "action: pick_up(left_hand, clampgripper, gear1)"
    )
    assert canonical_kios_name("action: pick_up(a, b)") == "action: pick_up(a, b)"


def test_parse_kios_name_splits_type_predicate_and_params():
    parsed = parse_kios_name('"target:\n hold(left_hand, clampgripper)"')
    assert parsed is not None
    assert parsed.node_type == "target"
    assert parsed.predicate == "hold"
    assert parsed.params == ["left_hand", "clampgripper"]
    assert parsed.signature == "hold(left_hand, clampgripper)"


def test_parse_kios_name_returns_none_for_composites():
    assert parse_kios_name("sequence: change_tool") is None


# --------------------------------------------------------------------------- #
# World ↔ blackboard
# --------------------------------------------------------------------------- #


def test_world_to_blackboard_uses_predicate_spelling_of_node_names():
    blackboard = world_to_blackboard(WORLD)
    assert blackboard["is_empty(defaultgripper)"] is True
    assert blackboard["hold(left_hand, defaultgripper)"] is True
    assert blackboard["can_manipulate(clampgripper, lampbulb)"] is True


def test_blackboard_deltas_attribute_writes_to_the_acting_node():
    before = world_to_blackboard(WORLD)
    after = dict(before)
    after.pop("hold(left_hand, defaultgripper)")
    after["hold(left_hand, clampgripper)"] = True
    deltas = blackboard_deltas(
        3, before, after, writer_lookup={"hold(left_hand, clampgripper)": "action: change_tool(a, b, c)"}
    )
    by_key = {d.key: d for d in deltas}
    assert by_key["hold(left_hand, clampgripper)"].writer_node == "action: change_tool(a, b, c)"
    assert by_key["hold(left_hand, defaultgripper)"].new_value is None


def test_blackboard_deltas_are_empty_on_the_first_tick():
    assert blackboard_deltas(0, None, world_to_blackboard(WORLD)) == []


def test_remove_predicate_from_world_drops_relations_and_properties():
    without_relation = remove_predicate_from_world(WORLD, "hold(left_hand, defaultgripper)")
    assert "hold(left_hand, defaultgripper)" not in world_to_blackboard(without_relation)
    without_property = remove_predicate_from_world(WORLD, "is_empty(defaultgripper)")
    assert "is_empty(defaultgripper)" not in world_to_blackboard(without_property)


# --------------------------------------------------------------------------- #
# Structure map
# --------------------------------------------------------------------------- #


def test_structure_map_from_skeleton_records_leaves_with_structure():
    smap = structure_map_from_kios_skeleton(
        SKELETON, ground_action=_ground_action, include_composites=False
    )
    displays = {display_kios_name(k) for k in smap}
    assert displays == {
        "target: hold(left_hand, clampgripper)",
        "precondition: hold(left_hand, defaultgripper)",
        "action: change_tool(left_hand, defaultgripper, clampgripper)",
    }
    action = _entry(smap, "action: change_tool(left_hand, defaultgripper, clampgripper)")
    assert action.node_type == "Action"
    assert action.parent_type == "Sequence"
    assert action.child_index == 1
    assert action.blackboard_writes == ["hold(left_hand, clampgripper)"]
    condition = _entry(smap, "precondition: hold(left_hand, defaultgripper)")
    assert condition.blackboard_reads == ["hold(left_hand, defaultgripper)"]


def test_structure_map_includes_composites_by_default():
    smap = structure_map_from_kios_skeleton(SKELETON, ground_action=_ground_action)
    assert _has_display(smap, "selector: change_tool(left_hand, defaultgripper, clampgripper)")
    assert _has_display(smap, "sequence: change_tool(left_hand, defaultgripper, clampgripper)")
    selector = _entry(smap, "selector: change_tool(left_hand, defaultgripper, clampgripper)")
    assert selector.parent_name is None
    action = _entry(smap, "action: change_tool(left_hand, defaultgripper, clampgripper)")
    assert action.parent_type == "Sequence"


def test_structure_map_can_include_composites_for_sequence_inference():
    smap = structure_map_from_kios_skeleton(SKELETON, include_composites=True)
    assert _has_display(smap, "sequence: change_tool(left_hand, defaultgripper, clampgripper)")


def test_structure_map_can_exclude_goal_restating_targets():
    smap = structure_map_from_kios_skeleton(SKELETON, exclude_node_types=["target"])
    assert not _has_display(smap, "target: hold(left_hand, clampgripper)")
    assert _has_display(smap, "precondition: hold(left_hand, defaultgripper)")


def test_structure_map_from_tree_canonicalizes_display_names():
    tree = FakeNode(
        "selector: change_tool(left_hand, defaultgripper, clampgripper)",
        children=[
            FakeNode("target: hold(left_hand, clampgripper)"),
            FakeNode("action: change_tool(left_hand, defaultgripper, clampgripper)"),
        ],
    )
    smap = structure_map_from_kios_tree(tree)
    assert _has_display(smap, "target: hold(left_hand, clampgripper)")
    target = _entry(smap, "target: hold(left_hand, clampgripper)")
    assert display_kios_name(target.parent_name) == (
        "selector: change_tool(left_hand, defaultgripper, clampgripper)"
    )


def test_structure_map_keeps_duplicate_display_names_distinct():
    tree = {
        "name": "sequence: root",
        "children": [
            {
                "name": "sequence: A",
                "children": [{"name": "precondition: hold(x, y)"}],
            },
            {
                "name": "sequence: B",
                "children": [{"name": "precondition: hold(x, y)"}],
            },
        ],
    }
    smap = structure_map_from_kios_skeleton(tree, include_composites=True)
    holds = [
        k
        for k in smap
        if display_kios_name(k) == "precondition: hold(x, y)"
    ]
    assert len(holds) == 2
    parents = {display_kios_name(smap[k].parent_name) for k in holds}
    assert parents == {"sequence: A", "sequence: B"}


def test_writer_lookup_maps_effect_keys_to_actions():
    smap = structure_map_from_kios_skeleton(SKELETON, ground_action=_ground_action)
    lookup = writer_lookup_from_structure_map(smap)
    assert display_kios_name(lookup["hold(left_hand, clampgripper)"]) == (
        "action: change_tool(left_hand, defaultgripper, clampgripper)"
    )


def test_goal_predicates_are_the_target_nodes():
    assert goal_predicates_from_skeleton(SKELETON) == ["hold(left_hand, clampgripper)"]


# --------------------------------------------------------------------------- #
# Tick adapter
# --------------------------------------------------------------------------- #


def _adapter_with_structure() -> KiosTickAdapter:
    adapter = KiosTickAdapter()
    adapter.configure_structure_map(
        structure_map_from_kios_skeleton(SKELETON, ground_action=_ground_action)
    )
    return adapter


def _tree(target_status: str, precondition_status: str, action_status: str, root_status: str) -> FakeNode:
    return FakeNode(
        "selector: change_tool(left_hand, defaultgripper, clampgripper)",
        status=root_status,
        children=[
            FakeNode("target: hold(left_hand, clampgripper)", status=target_status),
            FakeNode(
                "sequence: change_tool(left_hand, defaultgripper, clampgripper)",
                status=action_status,
                children=[
                    FakeNode("precondition: hold(left_hand, defaultgripper)", status=precondition_status),
                    FakeNode(
                        "action: change_tool(left_hand, defaultgripper, clampgripper)",
                        status=action_status,
                    ),
                ],
            ),
        ],
    )


def test_record_tick_emits_leaf_events_with_canonical_names():
    adapter = _adapter_with_structure()
    record = adapter.record_tick(_tree("FAILURE", "SUCCESS", "RUNNING", "RUNNING"), WORLD)
    events = {display_kios_name(e.node_name): e for e in record.node_events}
    assert set(events) == {
        "target: hold(left_hand, clampgripper)",
        "precondition: hold(left_hand, defaultgripper)",
        "action: change_tool(left_hand, defaultgripper, clampgripper)",
    }
    assert events["target: hold(left_hand, clampgripper)"].node_type == "Condition"
    assert events["action: change_tool(left_hand, defaultgripper, clampgripper)"].node_type == "Action"
    # Events must use path-qualified identities that exist in the structure map.
    smap = adapter.structure_map
    for e in record.node_events:
        assert e.node_name in smap
        assert "@" in e.node_name


def test_record_tick_captures_control_flow_and_failed_child():
    adapter = _adapter_with_structure()
    record = adapter.record_tick(_tree("FAILURE", "FAILURE", "FAILURE", "FAILURE"), WORLD)
    flows = {display_kios_name(c.composite_name): c for c in record.control_flow}
    selector = flows["selector: change_tool(left_hand, defaultgripper, clampgripper)"]
    assert selector.composite_type == "Selector"
    assert display_kios_name(selector.failed_child) == "target: hold(left_hand, clampgripper)"
    sequence = flows["sequence: change_tool(left_hand, defaultgripper, clampgripper)"]
    assert sequence.composite_type == "Sequence"
    assert display_kios_name(sequence.failed_child) == "precondition: hold(left_hand, defaultgripper)"


def test_record_tick_reports_reads_and_attributed_writes():
    adapter = _adapter_with_structure()
    adapter.record_tick(_tree("FAILURE", "SUCCESS", "RUNNING", "RUNNING"), WORLD)
    changed = remove_predicate_from_world(WORLD, "hold(left_hand, defaultgripper)")
    changed["relations"].append(
        {"source": "left_hand", "name": "hold", "target": "clampgripper"}
    )
    record = adapter.record_tick(_tree("SUCCESS", "SUCCESS", "RUNNING", "SUCCESS"), changed)
    writes = {d.key: d.writer_node for d in record.blackboard_updates}
    assert display_kios_name(writes["hold(left_hand, clampgripper)"]) == (
        "action: change_tool(left_hand, defaultgripper, clampgripper)"
    )
    reads = {(display_kios_name(r.node_name), r.key) for r in record.blackboard_reads}
    assert ("target: hold(left_hand, clampgripper)", "hold(left_hand, clampgripper)") in reads


def test_record_terminal_failure_marks_a_stalled_run_as_failed():
    adapter = _adapter_with_structure()
    adapter.record_tick(_tree("FAILURE", "SUCCESS", "RUNNING", "RUNNING"), WORLD)
    record = adapter.record_terminal_failure("action: change_tool(left_hand, defaultgripper, clampgripper)")
    assert record.node_events[0].status == "FAILURE"
    assert record.tick == 1


def test_excluded_node_types_do_not_reappear_as_events():
    adapter = KiosTickAdapter(exclude_node_types=frozenset({"target"}))
    adapter.configure_structure_map(
        structure_map_from_kios_skeleton(
            SKELETON, ground_action=_ground_action, exclude_node_types=["target"]
        )
    )
    record = adapter.record_tick(_tree("FAILURE", "SUCCESS", "RUNNING", "RUNNING"), WORLD)
    names = {e.node_name for e in record.node_events}
    assert "target: hold(left_hand, clampgripper)" not in names
    matched, total, missing = adapter.alignment_report(print_report=False)
    assert matched == total > 0 and missing == []


def test_adapter_alignment_report_shows_full_coverage():
    adapter = _adapter_with_structure()
    adapter.record_tick(_tree("FAILURE", "SUCCESS", "RUNNING", "RUNNING"), WORLD)
    matched, total, missing = adapter.alignment_report(print_report=False)
    assert matched == total > 0
    assert missing == []


# --------------------------------------------------------------------------- #
# Pipeline
# --------------------------------------------------------------------------- #


def _synthetic_failure_trace(adapter: KiosTickAdapter) -> None:
    adapter.record_tick(_tree("FAILURE", "SUCCESS", "RUNNING", "RUNNING"), WORLD)
    adapter.record_tick(_tree("FAILURE", "FAILURE", "FAILURE", "FAILURE"), WORLD)


def test_pipeline_writes_all_step_artifacts(tmp_path):
    adapter = _adapter_with_structure()
    _synthetic_failure_trace(adapter)
    artifacts = run_btrace_on_kios_trace(
        tick_records=adapter.tick_records,
        structure_map=adapter.structure_map,
        out_dir=tmp_path / "run",
        scenario_name="unit_failure",
        openai_api_key=None,
    )
    for name in (
        "step0_metadata",
        "step1_tick_capture",
        "step2_temporal_analysis",
        "step3_causal_graph",
        "step4_causality_testing",
        "step5_explanation",
        "step6_merit",
        "step7_replay_json",
        "step7_replay_html",
        "pipeline_index",
        "baseline_matrix_json",
    ):
        assert Path(artifacts.paths[name]).is_file(), name
    assert artifacts.mission_outcome == "FAILURE"
    assert artifacts.tick_count == 2
    assert artifacts.structure_map_coverage == 1.0
    assert artifacts.baseline_row["scenario_name"] == "unit_failure"


def test_pipeline_reports_success_when_nothing_fails(tmp_path):
    adapter = _adapter_with_structure()
    adapter.record_tick(_tree("SUCCESS", "SUCCESS", "SUCCESS", "SUCCESS"), WORLD)
    artifacts = run_btrace_on_kios_trace(
        tick_records=adapter.tick_records,
        structure_map=adapter.structure_map,
        out_dir=tmp_path / "run",
        scenario_name="unit_success",
        openai_api_key=None,
    )
    assert artifacts.mission_outcome == "SUCCESS"
    assert artifacts.root_cause is None


# --------------------------------------------------------------------------- #
# Stewardship hook (real-runtime wiring, exercised with a stand-in stewardship)
# --------------------------------------------------------------------------- #


class _FakeBehaviourTree:
    def __init__(self, root: FakeNode):
        self.root = root
        self.post_tick_handlers: List[Any] = []

    def add_post_tick_handler(self, handler) -> None:
        self.post_tick_handlers.append(handler)


class _FakeWorldInterface:
    def __init__(self, world: Dict[str, Any]):
        self.world = world
        self.checkpoints = 0
        self.restores = 0

    def record_check_point(self) -> None:
        self.checkpoints += 1

    def restore_check_point(self) -> None:
        self.restores += 1

    def get_world_to_json(self) -> Dict[str, Any]:
        return self.world


class _FakeStewardship:
    """Implements only the surface ``traced_sk_sim_run`` touches."""

    def __init__(self, tree: _FakeBehaviourTree, result: Any, world: Dict[str, Any]):
        self.tree = tree
        self.result = result
        self.world_interface = _FakeWorldInterface(world)
        self.behaviortree_factory = self
        self.world_state: Optional[Dict[str, Any]] = None
        self.replaced = False
        self.setup_called = False

    def set_world_state(self, world_state: Dict[str, Any]) -> None:
        self.world_state = world_state

    def from_skeleton_to_behavior_tree(self, skeleton):
        return {}, self.tree, {}

    def replace_action_node_with_sim(self, tree, root) -> None:
        self.replaced = True

    def setup_behavior_tree(self, tree) -> None:
        self.setup_called = True

    def tick_loop_until_success(self, tree, loop_max: int = 20):
        for _ in range(2):
            for handler in tree.post_tick_handlers:
                handler(tree)
        return self.result


class _FakeTreeResult:
    def __init__(self, result: str, final_node: Optional[Dict[str, Any]], world_state: Dict[str, Any]):
        self.result = result
        self.final_node = final_node
        self.world_state = world_state


def test_traced_sk_sim_run_captures_ticks_and_restores_the_checkpoint():
    from btrace.integrations.kios.stewardship_hook import traced_sk_sim_run

    root = _tree("FAILURE", "SUCCESS", "RUNNING", "RUNNING")
    stewardship = _FakeStewardship(
        _FakeBehaviourTree(root),
        _FakeTreeResult("timeout", {"name": "action: change_tool(left_hand, defaultgripper, clampgripper)"}, WORLD),
        WORLD,
    )
    tree_result, adapter, smap = traced_sk_sim_run(stewardship, WORLD, SKELETON)

    assert stewardship.replaced and stewardship.setup_called
    assert stewardship.world_interface.checkpoints == 1
    assert stewardship.world_interface.restores == 1
    assert tree_result.result == "timeout"
    assert _has_display(smap, "target: hold(left_hand, clampgripper)")
    # two captured ticks plus the synthetic FAILURE that keeps a timeout from
    # being scored as a success
    assert len(adapter.tick_records) == 3
    assert adapter.tick_records[-1].node_events[0].status == "FAILURE"


# --------------------------------------------------------------------------- #
# Real KIOS runtime (symbolic, no MIOS / MongoDB)
# --------------------------------------------------------------------------- #


@pytest.fixture(scope="module")
def lamp_problem():
    fixture = json.loads(LAMP_FIXTURE.read_text(encoding="utf-8"))
    return fixture["behavior_tree"], fixture["problem"]["initial_world_state"], fixture["tree_result"]


@pytest.fixture(autouse=True, scope="module")
def _quiet_py_trees():
    if not KIOS_AVAILABLE:
        yield
        return
    import py_trees

    previous = py_trees.logging.level
    py_trees.logging.level = py_trees.logging.Level.WARN
    yield
    py_trees.logging.level = previous


@requires_kios
def test_symbolic_run_reproduces_the_recorded_kios_outcome(lamp_problem):
    from btrace.integrations.kios.symbolic_runner import run_kios_skeleton

    skeleton, world_state, recorded = lamp_problem
    run = run_kios_skeleton(skeleton, world_state)
    assert run.result == recorded["result"]
    assert run.tick_count > 0
    assert {display_kios_name(k) for k in run.structure_map} >= {
        "target: is_screwed_to(lampbulb, lampbase)"
    }


@requires_kios
def test_symbolic_trace_is_aligned_and_grounded(lamp_problem):
    from btrace.integrations.kios.symbolic_runner import run_kios_skeleton
    from btrace.integrations.symbol_table import validate_tick_records_against_structure_map

    skeleton, world_state, _ = lamp_problem
    run = run_kios_skeleton(skeleton, world_state)
    matched, total, missing = validate_tick_records_against_structure_map(
        run.tick_records, run.structure_map, print_report=False
    )
    assert total > 0 and matched == total and missing == []
    actions = [n for n in run.structure_map.values() if n.node_type == "Action"]
    assert actions and all(n.blackboard_writes for n in actions)
    assert any(record.blackboard_updates for record in run.tick_records)


@requires_kios
def test_blocked_action_fails_the_mission_and_is_the_final_node(lamp_problem):
    from btrace.integrations.kios.symbolic_runner import BlockActionFault, run_kios_skeleton

    skeleton, world_state, _ = lamp_problem
    run = run_kios_skeleton(skeleton, world_state, block_actions=[BlockActionFault("screw")])
    assert run.result == "failure"
    assert "screw" in (run.final_node or {}).get("name", "")
    assert any(
        event.status == "FAILURE"
        for record in run.tick_records
        for event in record.node_events
    )


@requires_kios
def test_removed_predicate_produces_provenance_backed_causal_edges(tmp_path, lamp_problem):
    from btrace.integrations.kios.symbolic_runner import RemovePredicateFault, run_kios_skeleton

    skeleton, world_state, _ = lamp_problem
    run = run_kios_skeleton(
        skeleton,
        world_state,
        loop_max=40,
        remove_predicates=[RemovePredicateFault(key="hold(clampgripper, lampbulb)", at_tick=8)],
    )
    assert run.result != "success"
    artifacts = run_btrace_on_kios_trace(
        tick_records=run.tick_records,
        structure_map=run.structure_map,
        out_dir=tmp_path / "remove_predicate",
        scenario_name="kios_remove_predicate",
        fault_type="remove_predicate",
        openai_api_key=None,
    )
    assert artifacts.mission_outcome == "FAILURE"
    assert artifacts.causal_edge_count > 0
    assert artifacts.provenance_edge_count > 0


@requires_kios
def test_excluding_targets_points_the_root_cause_at_the_blocked_action(tmp_path, lamp_problem):
    from btrace.integrations.kios.symbolic_runner import BlockActionFault, run_kios_skeleton

    skeleton, world_state, _ = lamp_problem
    run = run_kios_skeleton(
        skeleton,
        world_state,
        block_actions=[BlockActionFault("screw")],
        exclude_node_types=["target"],
    )
    artifacts = run_btrace_on_kios_trace(
        tick_records=run.tick_records,
        structure_map=run.structure_map,
        out_dir=tmp_path / "excluded",
        scenario_name="kios_block_screw_no_targets",
        fault_type="block_action",
        expected_root_cause="action: screw(left_hand, clampgripper, lampbulb, lampbase)",
        openai_api_key=None,
    )
    assert artifacts.mission_outcome == "FAILURE"
    assert display_kios_name((artifacts.root_cause or {}).get("node_name")) == (
        "action: screw(left_hand, clampgripper, lampbulb, lampbase)"
    )
    assert artifacts.baseline_row["root_cause_match"] is True


@requires_kios
def test_btrace_outcome_matches_kios_result_for_baseline_and_fault(tmp_path, lamp_problem):
    from btrace.integrations.kios.symbolic_runner import BlockActionFault, run_kios_skeleton

    skeleton, world_state, _ = lamp_problem
    cases = [("baseline", None, "SUCCESS"), ("blocked", [BlockActionFault("screw")], "FAILURE")]
    for name, faults, expected in cases:
        run = run_kios_skeleton(skeleton, world_state, block_actions=faults)
        artifacts = run_btrace_on_kios_trace(
            tick_records=run.tick_records,
            structure_map=run.structure_map,
            out_dir=tmp_path / name,
            scenario_name=f"kios_{name}",
            openai_api_key=None,
            runtime_result=run.result,
        )
        assert artifacts.mission_outcome == expected, name
