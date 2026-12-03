#!/usr/bin/env python3
"""Single-command clean Gear 002 KIOS-to-PyBullet validation."""

from __future__ import annotations

import argparse
import asyncio
import copy
import hashlib
import importlib
import json
import os
import re
import sys
import threading
import time
from pathlib import Path
from typing import Any, Mapping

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
SOURCE_TREE = (
    KIOS_ROOT / "experiments" / "gearset1" / "iterative_record" / "2" / "result.json"
)
SOURCE_SCENE = KIOS_ROOT / "experiments" / "gearset1" / "scene.json"
SOURCE_BACKUP = (
    KIOS_ROOT / "experiments" / "gearset1" / "mios_memory_backups" / "exp.json"
)
CONFIG_PATH = Path(__file__).resolve().parent / "config" / "gear002.json"
_ACTION_RE = re.compile(r"^action:\s*([A-Za-z_]\w*)\s*\(([^)]*)\)\s*$")

for path in (str(REPO_ROOT), str(CORAL_ROOT), str(KIOS_PYTHON)):
    if path not in sys.path:
        sys.path.insert(0, path)
if KIOS_SITE_PACKAGES.is_dir() and str(KIOS_SITE_PACKAGES) not in sys.path:
    sys.path.append(str(KIOS_SITE_PACKAGES))
os.environ.setdefault("KIOS_DATA_DIR", str(KIOS_DATA))

from coral_pipeline.lamp_auto_pipeline.runner import (  # noqa: E402
    PipelineStop,
    check_contract_coverage,
    check_repair_preflight,
)
from coral_pipeline.tier_b_gear002.identity_task_factory import (  # noqa: E402
    IdentityAwareMiosTaskFactory,
)


def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _walk_actions(node: Mapping[str, Any]) -> list[tuple[str, tuple[str, ...]]]:
    actions: list[tuple[str, tuple[str, ...]]] = []
    match = _ACTION_RE.match(str(node.get("name", "")).strip())
    if match:
        actions.append(
            (
                match.group(1),
                tuple(part.strip() for part in match.group(2).split(",")),
            )
        )
    for child in node.get("children", []) or []:
        actions.extend(_walk_actions(child))
    return actions


def check_action_support(
    tree: Mapping[str, Any], config: Mapping[str, Any]
) -> dict[str, Any]:
    object_names = {item["name"] for item in config["objects"]}
    tool_names = {item["name"] for item in config["tools"]}
    expected = [
        ("pick_up", ("left_hand", "outwardgripper", "gear2")),
        ("insert", ("left_hand", "outwardgripper", "gear2", "shaft2")),
    ]
    actions = _walk_actions(tree)
    errors: list[str] = []
    if actions != expected:
        errors.append(f"action sequence is {actions!r}, expected {expected!r}")
    for name, args in actions:
        if name not in {"pick_up", "insert"}:
            errors.append(f"unsupported action {name}")
            continue
        if len(args) < 3 or args[1] not in tool_names:
            errors.append(f"{name} references an unconfigured tool")
        referenced_objects = args[2:] if name == "insert" else args[2:3]
        unknown = [item for item in referenced_objects if item not in object_names]
        if unknown:
            errors.append(f"{name} references unconfigured objects {unknown}")
    if errors:
        raise PipelineStop("action_support", "; ".join(errors), details={"errors": errors})
    return {
        "passed": True,
        "supported_actions": [
            {"name": name, "args": list(args)} for name, args in actions
        ],
        "capability_basis": "configured names plus exact clean Gear 002 bindings",
    }


def verify_provenance(
    source: Mapping[str, Any], config: Mapping[str, Any]
) -> dict[str, Any]:
    documents = {row["name"]: row for row in _read_json(SOURCE_BACKUP)}
    for item in config["objects"]:
        name = item["name"]
        if name not in documents:
            raise PipelineStop("provenance", f"{name} missing from {SOURCE_BACKUP}")
        if item["pose"] != documents[name]["O_T_TCP"]:
            raise PipelineStop("provenance", f"{name} pose differs from recorded O_T_TCP")
    scene = _read_json(SOURCE_SCENE)
    tool_source = {item["tool_name"]: item for item in scene["tools"]}
    for tool in config["tools"]:
        source_tool = tool_source.get(tool["name"])
        if source_tool is None or source_tool["EE_T_TCP"] != tool["EE_T_TCP"]:
            raise PipelineStop("provenance", f"{tool['name']} TCP differs from scene")
    if source["problem"]["target"] != "target: is_inserted_to(gear2, shaft2)":
        raise PipelineStop("provenance", "source target is not Gear 002")
    return {
        "passed": True,
        "scenario": config["scenario"],
        "source_tree": {
            "path": str(SOURCE_TREE.relative_to(REPO_ROOT)),
            "sha256": _sha256(SOURCE_TREE),
        },
        "pose_source": {
            "path": str(SOURCE_BACKUP.relative_to(REPO_ROOT)),
            "sha256": _sha256(SOURCE_BACKUP),
            "objects": {
                name: {
                    "field": "O_T_TCP",
                    "value": documents[name]["O_T_TCP"],
                    "geometry": documents[name]["geometry"],
                }
                for name in ("gear2", "shaft2")
            },
        },
        "tool_source": {
            "path": str(SOURCE_SCENE.relative_to(REPO_ROOT)),
            "sha256": _sha256(SOURCE_SCENE),
            "outwardgripper_EE_T_TCP": tool_source["outwardgripper"]["EE_T_TCP"],
        },
        "placeholder_geometry": {
            item["name"]: item["geometry"] for item in config["objects"]
        },
    }


def _build_kios_scene(
    config: Mapping[str, Any],
) -> tuple[Any, dict[str, dict[str, Any]]]:
    import numpy as np
    from kios_robot.data_types import KiosObject, MiosObject, TaskScene, Toolbox

    documents = {row["name"]: row for row in _read_json(SOURCE_BACKUP)}
    scene = TaskScene()
    for item in config["objects"]:
        name = item["name"]
        scene.object_map[name] = KiosObject.from_mios_object(
            MiosObject.from_json(documents[name])
        )
    for item in config["tools"]:
        scene.tool_map[item["name"]] = Toolbox(
            name=item["name"],
            EE_T_TCP=np.array(item["EE_T_TCP"]),
            EE_finger_width_max=item["finger_width_max"],
            EE_finger_width_min=item["finger_width_min"],
            tool_mass=item.get("mass", 0.0),
            load_width=item.get("load_width", item["finger_width_max"]),
            unload_width=item.get("unload_width", 0.08),
        )
    return scene, documents


class _ServerThread:
    def __init__(
        self,
        config: Mapping[str, Any],
        *,
        gui: bool,
        start_hold_seconds: float,
    ) -> None:
        module = importlib.import_module(
            "coral_pipeline.mock_mios.configurable_pybullet_server"
        )
        server_type = module.ConfigurablePyBulletMiosServer
        self.service = server_type(config, gui=gui)
        self.start_hold_seconds = max(0.0, start_hold_seconds)
        self.loop = asyncio.new_event_loop()
        self.server: Any = None
        self.ready = threading.Event()
        self.error: BaseException | None = None
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        asyncio.set_event_loop(self.loop)
        try:
            self.server = self.loop.run_until_complete(self.service.start())
            self.ready.set()
            self.loop.run_forever()
        except BaseException as exc:
            self.error = exc
            self.ready.set()

    def __enter__(self) -> "_ServerThread":
        self.thread.start()
        if not self.ready.wait(timeout=10) or self.error:
            raise PipelineStop("pybullet_start", f"unable to start server: {self.error}")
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


def execute_tree(
    tree: Mapping[str, Any],
    initial_world_state: Mapping[str, Any],
    config: Mapping[str, Any],
    *,
    gui: bool = False,
    start_hold_seconds: float = 0.0,
    final_hold_seconds: float = 0.0,
) -> dict[str, Any]:
    import py_trees
    from kios_bt.bt_factory import BehaviorTreeFactory
    from kios_bt.bt_stewardship import BehaviorTreeStewardship
    from kios_robot.data_types import KiosObject, MiosObject
    from kios_robot.robot_interface import RobotInterface
    from kios_world.world_interface import WorldInterface

    py_trees.logging.level = py_trees.logging.Level.ERROR
    scene, documents = _build_kios_scene(config)
    with _ServerThread(
        config, gui=gui, start_hold_seconds=start_hold_seconds
    ) as server:
        robot = RobotInterface("127.0.0.1", 12000)
        robot.setup_scene(scene)
        robot.mios_task_factory = IdentityAwareMiosTaskFactory(
            scene, robot_interface=robot
        )

        def refresh(target_scene: Any, object_name: str) -> bool:
            if object_name not in documents:
                return False
            target_scene.object_map[object_name] = KiosObject.from_mios_object(
                MiosObject.from_json(documents[object_name])
            )
            return True

        robot.proprioceptor.update_scene_object_from_mios = refresh
        robot.proprioceptor.update_load_mass_to_mongodb = (
            lambda target_scene, tool_name: tool_name in target_scene.tool_map
        )
        world = WorldInterface()
        world.load_world_from_json(dict(initial_world_state))
        factory = BehaviorTreeFactory(world_interface=world, robot_interface=robot)
        steward = BehaviorTreeStewardship(
            behaviortree_factory=factory,
            world_interface=world,
            robot_interface=robot,
        )
        steward.generate_behavior_tree_from_skeleton(copy.deepcopy(dict(tree)))
        steward.setup_behavior_tree()
        steward.tick_tree(period_msec=25, timeout_sec=20)
        result = steward.tree_result.to_json()
        time.sleep(0.05)
        snapshot = server.service.backend.snapshot()
        rpc_sequence = copy.deepcopy(server.service.backend.call_log)
        if final_hold_seconds:
            time.sleep(max(0.0, final_hold_seconds))
    goal = config["goal"]
    relation = snapshot["active_relation"]
    identity_passed = (
        any(
            call["method"] == "grasp"
            and call["request"].get("object") == goal["insertable"]
            for call in rpc_sequence
        )
        and any(
            call["method"] == "start_task"
            and call["request"]
            .get("parameters", {})
            .get("parameters", {})
            .get("skill_names")
            == ["insert"]
            and call["request"]["parameters"]["skills"]["insert"]["skill"]["objects"]
            == {
                "Insertable": goal["insertable"],
                "Container": goal["container"],
            }
            for call in rpc_sequence
        )
    )
    physical_passed = (
        relation is not None
        and relation["insertable"] == goal["insertable"]
        and relation["container"] == goal["container"]
        and relation["distance"] <= float(goal["distance_tolerance"])
        and snapshot["held_object"] is None
    )
    return {
        "kios_tree_result": result,
        "pybullet_snapshot": snapshot,
        "rpc_sequence": rpc_sequence,
        "identity_propagation_passed": identity_passed,
        "physical_goal_passed": physical_passed,
        "success": (
            str(result.get("result")).lower() == "success"
            and identity_passed
            and physical_passed
        ),
    }


def run(
    out_dir: Path,
    *,
    gui: bool = False,
    start_hold_seconds: float = 0.0,
    final_hold_seconds: float = 0.0,
) -> dict[str, Any]:
    out_dir = Path(out_dir)
    source = _read_json(SOURCE_TREE)
    config = _read_json(CONFIG_PATH)
    tree = source["behavior_tree"]
    initial = source["problem"]["initial_world_state"]
    report: dict[str, Any] = {
        "scenario": "gearset1_problem_002",
        "status": "RUNNING",
        "scope_statement": (
            "Validates shared identity propagation and scripted insert plumbing; "
            "does not validate a frozen benchmark scenario or put_down."
        ),
        "stages": [],
        "btcause_diagnosis": {"status": "NOT_APPLICABLE_CLEAN_VALIDATION"},
        "kios_repair": {"status": "NOT_APPLICABLE_CLEAN_VALIDATION"},
    }
    try:
        _write_json(out_dir / "tree.json", tree)
        _write_json(out_dir / "initial_world_state.json", initial)
        _write_json(out_dir / "scene_config.json", config)

        provenance = verify_provenance(source, config)
        report["provenance"] = provenance
        report["stages"].append({"stage": "provenance", "status": "PASS"})

        report["contract_coverage"] = check_contract_coverage(tree)
        report["stages"].append({"stage": "contract_coverage", "status": "PASS"})

        report["action_support"] = check_action_support(tree, config)
        report["stages"].append({"stage": "action_support", "status": "PASS"})

        report["repair_preflight"] = check_repair_preflight(tree, initial)
        report["stages"].append({"stage": "producer_preflight", "status": "PASS"})

        execution = execute_tree(
            tree,
            initial,
            config,
            gui=gui,
            start_hold_seconds=start_hold_seconds,
            final_hold_seconds=final_hold_seconds,
        )
        report["execution"] = execution
        _write_json(out_dir / "rpc_sequence.json", execution["rpc_sequence"])
        report["stages"].append(
            {
                "stage": "identity_propagation",
                "status": (
                    "PASS" if execution["identity_propagation_passed"] else "FAIL"
                ),
            }
        )
        report["stages"].append(
            {
                "stage": "pybullet_execution",
                "status": "PASS" if execution["success"] else "FAIL",
                "rpc_count": len(execution["rpc_sequence"]),
                "relation": execution["pybullet_snapshot"]["active_relation"],
            }
        )
        report["status"] = "SUCCESS" if execution["success"] else "EXECUTION_FAILURE"
    except PipelineStop as error:
        report["status"] = "STOPPED"
        report["stopped_at"] = error.stage
        report["error"] = str(error)
        report["details"] = error.details
        report["stages"].append(
            {"stage": error.stage, "status": "FAIL", "reason": str(error)}
        )
    except Exception as error:
        report["status"] = "ERROR"
        report["error"] = f"{type(error).__name__}: {error}"
        report["stages"].append(
            {"stage": "unexpected_error", "status": "FAIL", "reason": str(error)}
        )
    _write_json(out_dir / "report.json", report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--gui", action="store_true")
    parser.add_argument("--start-hold", type=float, default=0.0)
    parser.add_argument("--final-hold", type=float, default=0.0)
    args = parser.parse_args()
    report = run(
        args.out_dir,
        gui=args.gui,
        start_hold_seconds=args.start_hold,
        final_hold_seconds=args.final_hold,
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "out_dir": str(args.out_dir.resolve()),
                "stages": report["stages"],
            },
            indent=2,
        )
    )
    return 0 if report["status"] == "SUCCESS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

