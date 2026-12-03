#!/usr/bin/env python3
"""Single-command BTCause -> KIOS repair -> PyBullet pipeline for the lamp domain.

This module is intentionally an orchestration layer.  It reuses the repository's
KIOS symbolic runner, BTCause/BTRACE pipeline, KIOS live repair chain, real KIOS
robot-command generation, and opt-in PyBullet MIOS backend.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import importlib
import json
import math
import os
import re
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Optional

REPO_ROOT = Path(__file__).resolve().parents[2]
CORAL_ROOT = REPO_ROOT / "coral_pipeline"
KIOS_ROOT = REPO_ROOT / "kios-main"
KIOS_PYTHON = KIOS_ROOT / "kios_bt_planning"
KIOS_DATA = KIOS_ROOT / "data"
KIOS_SITE_PACKAGES = (
    KIOS_ROOT
    / ".venv"
    / "lib"
    / f"python{sys.version_info.major}.{sys.version_info.minor}"
    / "site-packages"
)
LAMP_FIXTURE = KIOS_ROOT / "experiments" / "lamp" / "iterative_record" / "0" / "result.json"
LAMP_SCENE = KIOS_ROOT / "experiments" / "demo" / "scene.json"
MIOS_BACKUP = KIOS_ROOT / "experiments" / "demo" / "mios_memory_backups" / "bu1.json"
WORLD_DEFINITION = KIOS_DATA / "world_definition.json"

for path in (str(REPO_ROOT), str(CORAL_ROOT), str(KIOS_PYTHON)):
    if path not in sys.path:
        sys.path.insert(0, path)
if KIOS_SITE_PACKAGES.is_dir() and str(KIOS_SITE_PACKAGES) not in sys.path:
    # The PyBullet environment intentionally does not duplicate KIOS-only
    # dependencies (pymongo/python-dotenv). Reuse the checked-in KIOS venv.
    sys.path.append(str(KIOS_SITE_PACKAGES))
os.environ.setdefault("KIOS_DATA_DIR", str(KIOS_DATA))

# Physical support is deliberately narrower than KIOS's symbolic vocabulary.
CONFIRMED_ACTION_SIGNATURES: dict[str, tuple[str, ...]] = {
    "change_tool": ("left_hand", "defaultgripper", "clampgripper"),
    "pick_up": ("left_hand", "clampgripper", "lampbulb"),
    "screw": ("left_hand", "clampgripper", "lampbulb", "lampbase"),
}
CONFIRMED_PHYSICAL_OBJECTS = frozenset({"lampbulb", "lampbase"})
RECORDED_LAMP_OBJECTS = frozenset({"lampbulb", "lampbase", "lampshade"})
CONFIRMED_TOOLS = frozenset({"defaultgripper", "clampgripper"})
STRUCTURAL_NODE_TYPES = frozenset({"selector", "sequence", "parallel"})
SEMANTIC_NODE_TYPES = frozenset({"action", "condition", "precondition", "target"})
_ACTION_RE = re.compile(r"^action:\s*([A-Za-z_]\w*)\s*\(([^)]*)\)\s*$")


class PipelineStop(RuntimeError):
    """A mandatory safety gate stopped the pipeline."""

    def __init__(self, stage: str, message: str, *, details: Any = None) -> None:
        super().__init__(message)
        self.stage = stage
        self.details = details


@dataclass
class InputBundle:
    tree: dict[str, Any]
    initial_world_state: dict[str, Any]
    target: str


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, default=str), encoding="utf-8")


def _walk_nodes(tree: Mapping[str, Any]) -> list[dict[str, Any]]:
    nodes: list[dict[str, Any]] = []
    stack: list[Any] = [tree]
    while stack:
        node = stack.pop()
        if not isinstance(node, dict):
            continue
        nodes.append(node)
        stack.extend(reversed(node.get("children") or []))
    return nodes


def load_input(path: Path) -> InputBundle:
    """Accept a bare BT, a result fixture, or a pipeline input envelope."""
    payload = _read_json(path)
    if not isinstance(payload, dict):
        raise PipelineStop("input", "input JSON must be an object")

    if isinstance(payload.get("behavior_tree"), dict):
        tree = payload["behavior_tree"]
    elif isinstance((payload.get("problem") or {}).get("result"), dict):
        tree = payload["problem"]["result"]
    elif isinstance(payload.get("name"), str):
        tree = payload
    else:
        raise PipelineStop("input", "could not find a behavior tree in input JSON")

    defaults = _read_json(LAMP_FIXTURE)
    problem = payload.get("problem") if isinstance(payload.get("problem"), dict) else {}
    initial = (
        payload.get("initial_world_state")
        or problem.get("initial_world_state")
        or defaults["problem"]["initial_world_state"]
    )
    target = (
        payload.get("target")
        or problem.get("target")
        or defaults["problem"]["target"]
    )
    if not isinstance(initial, dict) or not isinstance(target, str):
        raise PipelineStop("input", "lamp initial_world_state and target are required")
    return InputBundle(copy.deepcopy(tree), copy.deepcopy(initial), target)


def check_contract_coverage(tree: Mapping[str, Any]) -> dict[str, Any]:
    """Fail closed on unknown node syntax or ungrounded semantic leaf contracts.

    Composite nodes are explicitly covered by KIOS structural semantics; they do
    not have BehaviorContracts by design. Every semantic node must return a real
    contract from the same provider used by BTCause.
    """
    from btrace.integrations.kios.contracts import KiosBehaviorContractProvider
    from btrace.integrations.kios.structure_map import structure_map_from_kios_skeleton
    from btrace.integrations.kios.naming import parse_kios_node_type

    structure_map = structure_map_from_kios_skeleton(tree, ground_action=None)
    provider = KiosBehaviorContractProvider(
        world_definition_path=WORLD_DEFINITION,
        use_kios_runtime_grounder=False,
        structure_map=structure_map,
    )
    covered: list[str] = []
    structural: list[str] = []
    uncovered: list[dict[str, str]] = []
    for node in _walk_nodes(tree):
        name = str(node.get("name") or "")
        node_type = parse_kios_node_type(name)
        if node_type in STRUCTURAL_NODE_TYPES:
            if not isinstance(node.get("children"), list):
                uncovered.append({"name": name, "reason": "structural node has no children list"})
            else:
                structural.append(name)
            continue
        if node_type not in SEMANTIC_NODE_TYPES:
            uncovered.append({"name": name, "reason": "unrecognized KIOS node name/type"})
            continue
        contract = provider.get_contract(structure_map.get(name, name))
        if contract is None:
            uncovered.append({"name": name, "reason": "contract grounding returned no contract"})
        else:
            covered.append(name)
    result = {
        "passed": not uncovered,
        "node_count": len(_walk_nodes(tree)),
        "semantic_contract_count": len(covered),
        "structural_semantics_count": len(structural),
        "covered_semantic_nodes": covered,
        "covered_structural_nodes": structural,
        "uncovered_nodes": uncovered,
    }
    if uncovered:
        names = ", ".join(item["name"] or "<unnamed>" for item in uncovered)
        raise PipelineStop(
            "contract_coverage",
            f"BTCause diagnosis refused: uncovered input nodes: {names}",
            details=result,
        )
    return result


def check_action_support(tree: Mapping[str, Any]) -> dict[str, Any]:
    """Require exact signatures proven by the existing 29-call lamp replay."""
    supported: list[str] = []
    rejected: list[dict[str, Any]] = []
    for node in _walk_nodes(tree):
        name = str(node.get("name") or "")
        if not name.startswith("action:"):
            continue
        match = _ACTION_RE.match(name)
        if not match:
            rejected.append({"name": name, "reason": "malformed action name"})
            continue
        action = match.group(1)
        args = tuple(part.strip() for part in match.group(2).split(",") if part.strip())
        expected = CONFIRMED_ACTION_SIGNATURES.get(action)
        if expected is None:
            rejected.append(
                {
                    "name": name,
                    "reason": "action is not in confirmed PyBullet set",
                    "confirmed_actions": sorted(CONFIRMED_ACTION_SIGNATURES),
                }
            )
        elif args != expected:
            rejected.append(
                {
                    "name": name,
                    "reason": "binding/object tuple is not end-to-end confirmed",
                    "expected_args": expected,
                    "actual_args": args,
                }
            )
        else:
            supported.append(name)
    result = {
        "passed": bool(supported) and not rejected,
        "supported_actions": supported,
        "rejected_actions": rejected,
        "confirmed_physical_objects": sorted(CONFIRMED_PHYSICAL_OBJECTS),
        "confirmed_tools": sorted(CONFIRMED_TOOLS),
    }
    if rejected or not supported:
        reason = "no executable actions" if not supported and not rejected else "; ".join(
            f"{row['name']}: {row['reason']}" for row in rejected
        )
        raise PipelineStop(
            "action_support",
            f"PyBullet execution refused: {reason}",
            details=result,
        )
    return result


def _initial_true_facts(world_state: Mapping[str, Any]) -> set[str]:
    """Convert a KIOS world JSON object into canonical true predicate keys."""
    facts: set[str] = set()
    for obj in world_state.get("objects") or []:
        if not isinstance(obj, Mapping) or not obj.get("name"):
            continue
        for prop in obj.get("properties") or []:
            if isinstance(prop, str):
                facts.add(f"{prop}({obj['name']})")
            elif isinstance(prop, Mapping) and prop.get("name"):
                facts.add(f"{prop['name']}({obj['name']})")
    for collection in ("constraints", "relations"):
        for relation in world_state.get(collection) or []:
            if not isinstance(relation, Mapping):
                continue
            name = relation.get("name")
            source = relation.get("source")
            target = relation.get("target")
            if name and source and target:
                facts.add(f"{name}({source}, {target})")
    return facts


def check_repair_preflight(
    tree: Mapping[str, Any],
    initial_world_state: Mapping[str, Any],
) -> dict[str, Any]:
    """Check that each explicit precondition has an earlier possible producer.

    Initial-world facts count as established sources. Action effects are
    collected in behavior-tree traversal order using the same KIOS contracts
    consumed by BTCause. This is a conservative producer-availability check,
    not a replacement for physical execution.
    """
    from btrace.integrations.kios.contracts import KiosBehaviorContractProvider
    from btrace.integrations.kios.structure_map import structure_map_from_kios_skeleton
    from btrace.shared.state_model import EFFECT_ADD

    structure_map = structure_map_from_kios_skeleton(tree, ground_action=None)
    provider = KiosBehaviorContractProvider(
        world_definition_path=WORLD_DEFINITION,
        use_kios_runtime_grounder=False,
        structure_map=structure_map,
    )
    initial_facts = _initial_true_facts(initial_world_state)
    earlier_producers: dict[str, list[str]] = {}
    checked: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []

    def visit(node: Any, path: list[int]) -> None:
        if not isinstance(node, Mapping):
            return
        name = str(node.get("name") or "")
        contract = provider.get_contract(structure_map.get(name, name))
        if name.startswith("precondition:"):
            required = [predicate.key for predicate in (contract.requires if contract else [])]
            if not required:
                missing.append(
                    {
                        "precondition": name,
                        "predicate": name.split(":", 1)[-1].strip(),
                        "path": path,
                        "reason": "precondition contract has no grounded requirement",
                    }
                )
            for predicate in required:
                sources = list(earlier_producers.get(predicate) or [])
                if predicate in initial_facts:
                    sources.insert(0, "INITIAL_WORLD_STATE")
                row = {
                    "precondition": name,
                    "predicate": predicate,
                    "path": path,
                    "sources": sources,
                }
                checked.append(row)
                if not sources:
                    missing.append(
                        {
                            **row,
                            "reason": "no initial-state source or earlier action producer",
                        }
                    )
        if name.startswith("action:") and contract is not None:
            for effect in contract.provides:
                if effect.polarity == EFFECT_ADD:
                    earlier_producers.setdefault(effect.key, []).append(name)
        for index, child in enumerate(node.get("children") or []):
            visit(child, path + [index])

    visit(tree, [])
    result = {
        "passed": not missing,
        "precondition_count": len(checked),
        "checked_preconditions": checked,
        "missing_producers": missing,
    }
    if missing:
        descriptions = "; ".join(
            f"precondition {row['predicate']} has no producer in the repaired tree"
            for row in missing
        )
        raise PipelineStop(
            "repair_preflight",
            f"Repaired-tree preflight refused: {descriptions}",
            details=result,
        )
    return result


def _goal_predicate(target: str) -> str:
    return target.split(":", 1)[-1].strip()


def run_symbolic(bundle: InputBundle) -> Any:
    from btrace.integrations.kios.symbolic_runner import run_kios_skeleton

    return run_kios_skeleton(
        bundle.tree,
        bundle.initial_world_state,
        loop_max=40,
        exclude_node_types=["target"],
    )


def run_diagnosis(bundle: InputBundle, symbolic: Any, out_dir: Path) -> Any:
    """Run the evaluated BTCause implementation and adapt its fresh artifacts."""
    from btrace.integrations.kios.counterfactual_executor import make_kios_replay_context
    from btrace.integrations.kios.pipeline import run_btrace_on_kios_trace
    from btrace.integrations.kios_repair.diagnosis_adapter import (
        build_causal_diagnosis_package,
    )

    replay = make_kios_replay_context(
        skeleton=bundle.tree,
        world=bundle.initial_world_state,
        fault_kwargs={"exclude_node_types": ["target"]},
        loop_max=40,
        exclude_node_types=["target"],
        original_tick_records=symbolic.tick_records,
        original_mission_outcome="FAILURE",
        replay_structural_controls=False,
    )
    run_btrace_on_kios_trace(
        tick_records=symbolic.tick_records,
        structure_map=symbolic.structure_map,
        out_dir=out_dir,
        scenario_name="lamp_auto_pipeline",
        metadata={
            "kios_tree_result": symbolic.to_tree_result_json(),
            "goal_predicates": [_goal_predicate(bundle.target)],
            "pipeline": "lamp_auto_pipeline",
        },
        fault_type="none",
        openai_api_key=None,
        write_matrix=False,
        runtime_result=symbolic.result,
        replay_context=replay,
        behavior_tree=bundle.tree,
    )
    artifacts: dict[str, Any] = {
        "scenario_dir": str(out_dir),
        "scenario_id": "lamp_auto_pipeline",
    }
    for stem in (
        "step0_metadata",
        "step1_tick_capture",
        "step11_semantic_hypotheses",
        "step13_semantic_actual_causes",
        "step14_causal_evidence_ledger",
        "step15_executable_replay",
        "step15b_counterfactual_escalation",
        "step16_final_causal_diagnosis",
    ):
        path = out_dir / f"{stem}.json"
        if path.is_file():
            artifacts[stem] = _read_json(path)
    return build_causal_diagnosis_package(artifacts)


def run_kios_repair(
    bundle: InputBundle,
    symbolic: Any,
    diagnosis: Any,
    *,
    model: Optional[str],
    repair_fn: Optional[Callable[..., Any]] = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Invoke the repository's existing BTRACE-assisted KIOS repair adapter."""
    from integration.kios_registry_loop.execution_adapter import KIOSExecutionResult
    from integration.kios_registry_loop.repair_adapter import repair_kios_plan_from_btrace
    from integration.kios_registry_loop.validation_adapter import (
        validate_kios_repair_candidate,
    )

    execution = KIOSExecutionResult(
        status="FAILURE",
        mission_outcome="FAILURE",
        tree_status=symbolic.result,
        failed_node=symbolic.final_node,
        final_world_state=symbolic.world_state,
        trace=symbolic.tick_records,
        structure_map=symbolic.structure_map,
        loop_count=symbolic.tick_count,
        summary=symbolic.summary,
    )
    repair_diagnosis = copy.deepcopy(diagnosis)
    # The structural extension can contain the audit flag
    # ``no_reference_tree``. The existing prompt leakage guard correctly bans
    # the substring ``reference_tree`` from model input, so omit that
    # non-causal audit-only field at this export boundary.
    for intervention in repair_diagnosis.structural_interventions or []:
        provenance = getattr(intervention, "provenance", None)
        if provenance is not None and hasattr(provenance, "no_reference_tree"):
            provenance.no_reference_tree = None
    generation = repair_kios_plan_from_btrace(
        target=bundle.target,
        initial_world_state=bundle.initial_world_state,
        failed_tree=bundle.tree,
        execution=execution,
        diagnosis=repair_diagnosis,
        repair_fn=repair_fn,
        model=model,
        temperature=0.0,
    )
    if generation.status != "REPAIR_GENERATED" or generation.repaired_tree is None:
        raise PipelineStop(
            "kios_repair",
            f"KIOS did not generate a repaired tree: {generation.status}: {generation.error}",
            details={"status": generation.status, "error": generation.error},
        )
    validation = validate_kios_repair_candidate(generation.repaired_tree)
    if not validation.valid:
        raise PipelineStop(
            "kios_repair_validation",
            "KIOS repaired tree failed validation: " + "; ".join(validation.errors),
            details={"errors": validation.errors},
        )
    repaired = validation.normalized_tree or generation.repaired_tree
    return repaired, {
        "status": generation.status,
        "repair_run_id": generation.repair_run_id,
        "metadata": generation.repair_metadata,
    }


def _build_recorded_scene() -> tuple[Any, dict[str, dict[str, Any]]]:
    import numpy as np
    from kios_robot.data_types import KiosObject, MiosObject, TaskScene, Toolbox

    documents = {row["name"]: row for row in _read_json(MIOS_BACKUP)}
    scene_data = _read_json(LAMP_SCENE)
    scene = TaskScene()
    for name in CONFIRMED_PHYSICAL_OBJECTS:
        if name not in documents:
            raise PipelineStop("scene", f"recorded pose missing for {name}")
        scene.object_map[name] = KiosObject.from_mios_object(
            MiosObject.from_json(documents[name])
        )
    for item in scene_data["tools"]:
        if item["tool_name"] not in CONFIRMED_TOOLS:
            continue
        scene.tool_map[item["tool_name"]] = Toolbox(
            name=item["tool_name"],
            EE_T_TCP=np.array(item["EE_T_TCP"]),
            EE_finger_width_max=item["EE_finger_width_max"],
            EE_finger_width_min=item["EE_finger_width_min"],
            tool_mass=item["tool_mass"],
            load_width=item["load_width"],
            unload_width=item["unload_width"],
        )
    return scene, documents


class _PyBulletServerThread:
    def __init__(self, *, gui: bool = False, start_hold_seconds: float = 0.0) -> None:
        # Dynamic opt-in import preserves mock_mios's repository-wide isolation
        # contract: importing this pipeline package does not import PyBullet.
        module = importlib.import_module("coral_pipeline.mock_mios.pybullet_server")
        PyBulletMiosServer = module.PyBulletMiosServer
        self.service = PyBulletMiosServer(gui=gui)
        self.start_hold_seconds = max(0.0, start_hold_seconds)
        self.loop = asyncio.new_event_loop()
        self.server: Any = None
        self.ready = threading.Event()
        self.error: Optional[BaseException] = None
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        asyncio.set_event_loop(self.loop)
        try:
            self.server = self.loop.run_until_complete(self.service.start())
            self.ready.set()
            self.loop.run_forever()
        except BaseException as exc:  # pragma: no cover - startup environment
            self.error = exc
            self.ready.set()

    def __enter__(self) -> "_PyBulletServerThread":
        self.thread.start()
        if not self.ready.wait(timeout=10) or self.error:
            raise PipelineStop("pybullet_start", f"unable to start PyBullet MIOS: {self.error}")
        if self.start_hold_seconds:
            time.sleep(self.start_hold_seconds)
        return self

    def __exit__(self, *_: Any) -> None:
        async def shutdown() -> None:
            self.server.close()
            await self.server.wait_closed()

        future = asyncio.run_coroutine_threadsafe(shutdown(), self.loop)
        future.result(timeout=10)
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(timeout=10)
        self.service.backend.close()
        self.loop.close()


def execute_real_kios_in_pybullet(
    repaired_tree: Mapping[str, Any],
    initial_world_state: Mapping[str, Any],
    *,
    gui: bool = False,
    start_hold_seconds: float = 0.0,
    final_hold_seconds: float = 0.0,
) -> dict[str, Any]:
    """Execute through KIOS ActionNode/RobotCommand/MiosTaskFactory over WebSocket."""
    import py_trees
    from kios_bt.bt_factory import BehaviorTreeFactory
    from kios_bt.bt_stewardship import BehaviorTreeStewardship
    from kios_robot.robot_interface import RobotInterface
    from kios_world.world_interface import WorldInterface

    py_trees.logging.level = py_trees.logging.Level.ERROR
    scene, documents = _build_recorded_scene()
    with _PyBulletServerThread(
        gui=gui, start_hold_seconds=start_hold_seconds
    ) as server:
        robot = RobotInterface("127.0.0.1", 12000)
        robot.setup_scene(scene)

        def recorded_object_refresh(target_scene: Any, object_name: str) -> bool:
            if object_name not in documents:
                return False
            from kios_robot.data_types import KiosObject, MiosObject

            target_scene.object_map[object_name] = KiosObject.from_mios_object(
                MiosObject.from_json(documents[object_name])
            )
            return True

        def recorded_load_update(target_scene: Any, tool_name: str) -> bool:
            return tool_name in target_scene.tool_map

        # MongoDB bookkeeping is replaced only with the same recorded backup data.
        robot.proprioceptor.update_scene_object_from_mios = recorded_object_refresh
        robot.proprioceptor.update_load_mass_to_mongodb = recorded_load_update
        world = WorldInterface()
        world.load_world_from_json(dict(initial_world_state))
        factory = BehaviorTreeFactory(world_interface=world, robot_interface=robot)
        steward = BehaviorTreeStewardship(
            behaviortree_factory=factory,
            world_interface=world,
            robot_interface=robot,
        )
        steward.generate_behavior_tree_from_skeleton(copy.deepcopy(dict(repaired_tree)))
        steward.setup_behavior_tree()
        steward.tick_tree(period_msec=25, timeout_sec=15)
        result = steward.tree_result.to_json()
        # Give the final WebSocket response/log append a chance to settle.
        time.sleep(0.05)
        snapshot = server.service.backend.snapshot()
        rpc_sequence = copy.deepcopy(server.service.backend.call_log)
        if final_hold_seconds:
            time.sleep(max(0.0, final_hold_seconds))
    return {
        "kios_tree_result": result,
        "pybullet_snapshot": snapshot,
        "rpc_sequence": rpc_sequence,
        "success": (
            str(result.get("result")).lower() == "success"
            and snapshot["rpc_count"] == len(rpc_sequence)
            and snapshot["gripper_open"] is True
            and math.isclose(
                float(snapshot["bulb_base_distance"]), 0.02, abs_tol=1e-6
            )
        ),
    }


def run_pipeline(
    input_path: Path,
    *,
    out_dir: Path,
    model: Optional[str] = None,
    repair_fn: Optional[Callable[..., Any]] = None,
    pybullet_gui: bool = False,
    pybullet_start_hold: float = 0.0,
    pybullet_final_hold: float = 0.0,
) -> dict[str, Any]:
    out_dir = Path(out_dir)
    report: dict[str, Any] = {
        "input": str(Path(input_path).resolve()),
        "out_dir": str(out_dir.resolve()),
        "status": "RUNNING",
        "pybullet_capture": {
            "gui": pybullet_gui,
            "start_hold_seconds": pybullet_start_hold,
            "final_hold_seconds": pybullet_final_hold,
        },
    }
    try:
        bundle = load_input(Path(input_path))
        _write_json(out_dir / "input_tree.json", bundle.tree)
        report["contract_coverage"] = check_contract_coverage(bundle.tree)

        symbolic = run_symbolic(bundle)
        report["symbolic_execution"] = symbolic.to_tree_result_json()
        if symbolic.result == "success":
            raise PipelineStop("symbolic_execution", "input tree did not reproduce a fault")

        diagnosis = run_diagnosis(bundle, symbolic, out_dir / "btcause")
        report["diagnosis"] = diagnosis.to_dict()
        _write_json(out_dir / "diagnosis_package.json", report["diagnosis"])

        repaired, repair_meta = run_kios_repair(
            bundle, symbolic, diagnosis, model=model, repair_fn=repair_fn
        )
        report["kios_repair"] = repair_meta
        _write_json(out_dir / "repaired_tree.json", repaired)

        report["action_support"] = check_action_support(repaired)
        report["repair_preflight"] = check_repair_preflight(
            repaired, bundle.initial_world_state
        )
        execution = execute_real_kios_in_pybullet(
            repaired,
            bundle.initial_world_state,
            gui=pybullet_gui,
            start_hold_seconds=pybullet_start_hold,
            final_hold_seconds=pybullet_final_hold,
        )
        report["execution"] = execution
        _write_json(out_dir / "rpc_sequence.json", execution["rpc_sequence"])
        report["status"] = "SUCCESS" if execution["success"] else "EXECUTION_FAILURE"
    except PipelineStop as exc:
        report["status"] = "STOPPED"
        report["stop"] = {
            "stage": exc.stage,
            "message": str(exc),
            "details": exc.details,
        }
    except Exception as exc:
        report["status"] = "ERROR"
        report["error"] = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        _write_json(out_dir / "report.json", report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Diagnose, repair, and execute a faulty lamp-domain KIOS BT"
    )
    parser.add_argument("input_json", type=Path)
    parser.add_argument("--out", type=Path, default=Path("lamp_pipeline_run"))
    parser.add_argument("--model", default=None)
    parser.add_argument(
        "--pybullet-gui",
        action="store_true",
        help="show the clean, smoothly interpolated PyBullet viewport",
    )
    parser.add_argument("--pybullet-start-hold", type=float, default=0.0)
    parser.add_argument("--pybullet-final-hold", type=float, default=0.0)
    args = parser.parse_args()
    report = run_pipeline(
        args.input_json,
        out_dir=args.out,
        model=args.model,
        pybullet_gui=args.pybullet_gui,
        pybullet_start_hold=args.pybullet_start_hold,
        pybullet_final_hold=args.pybullet_final_hold,
    )
    print(json.dumps(report, indent=2, default=str))
    return 0 if report["status"] == "SUCCESS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
