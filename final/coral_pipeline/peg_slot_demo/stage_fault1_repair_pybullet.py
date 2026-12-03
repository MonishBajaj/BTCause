#!/usr/bin/env python3
"""
Fault #1 only — diagnosis → repair guidance → repaired BT → PyBullet (3 peg/slot).

Does not batch other faults. Exports every intermediate artifact under
``captures/fault1_repair_pybullet_<stamp>/``.

Deviations (reported in the run report JSON):
  - BTRACE guidance is STATE_INITIALIZATION_REPAIR on seating_confirmed, not
    REMOVE_NODE — so LLM-assisted KIOS repair (if available) would be pointed
    at world-state init, not deleting the orphan precondition.
  - Live KIOS LLM repair is eligible and may return REPAIR_GENERATED, but
    STATE_INITIALIZATION guidance typically leaves the orphan precondition in
    place; apply ground-truth REMOVE_NODE surgically (hero Stage-5 analogue)
    for the mission-capable tree executed in PyBullet.
  - PyBullet scene is newly authored (no prior peg/slot config); collision
    disabled on pegs/slots (gear002 kinematic pattern) for the multi-pair
    load check.
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

_DEMO = Path(__file__).resolve().parent
_CORAL = _DEMO.parent
_REPO = _CORAL.parent
_KIOS = _REPO / "kios-main" / "kios_bt_planning"
_PY = f"python{sys.version_info.major}.{sys.version_info.minor}"
_KIOS_SITES = [
    _REPO / "kios-main" / ".venv" / "lib" / _PY / "site-packages",
    Path.home() / "Documents" / "kios-main" / ".venv" / "lib" / _PY / "site-packages",
]
for p in (_CORAL, _KIOS, _REPO):
    if p.is_dir() and str(p) not in sys.path:
        sys.path.insert(0, str(p))
for site in _KIOS_SITES:
    if site.is_dir() and str(site) not in sys.path:
        sys.path.append(str(site))
os.environ.setdefault("KIOS_DATA_DIR", str(_REPO / "kios-main" / "data"))

from peg_slot_demo.base_tree import (  # noqa: E402
    SEATING_CHECK_NODE,
    SEATING_CONFIRMED,
    build_clean_tree,
    make_clean_world,
)
from peg_slot_demo.faults import (  # noqa: E402
    GT_FAULT1,
    build_fault1_tree,
    run_fault1,
)

CAPTURES = _DEMO / "captures"
CONFIG_PATH = _DEMO / "config" / "peg_slot_pybullet.json"
IDENTITY = [
    1.0, 0.0, 0.0, 0.0,
    0.0, 1.0, 0.0, 0.0,
    0.0, 0.0, 1.0, 0.0,
    0.0, 0.0, 0.0, 1.0,
]


def _write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, default=str) + "\n", encoding="utf-8")


def _pose_from_config(pose16: Sequence[float]) -> List[float]:
    return [float(x) for x in pose16]


def _synthetic_mios_doc(name: str, pose16: Sequence[float]) -> Dict[str, Any]:
    pose = _pose_from_config(pose16)
    return {
        "name": name,
        "mass": 0.05,
        "grasp_force": 20.0,
        "grasp_width": 0.04,
        "geometry": {},
        "OB_I": [0.0] * 9,
        "OB_T_TCP": list(IDENTITY),
        "OB_T_gp": list(IDENTITY),
        "O_T_OB": list(IDENTITY),
        "O_T_TCP": pose,
        "q": [0.0] * 7,
    }


def apply_remove_node_repair(tree: Dict[str, Any], subject: str) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Surgical REMOVE_NODE (hero Stage-5 / counterfactual_executor path)."""
    from btrace.integrations.kios.counterfactual_executor import remove_node_at_position

    repaired = copy.deepcopy(tree)
    meta = remove_node_at_position(repaired, subject)
    if meta is None:
        raise RuntimeError(f"REMOVE_NODE failed for subject={subject!r}")
    return repaired, meta


def build_diagnosis_package():
    from btrace.integrations.kios_repair.diagnosis_adapter import (
        build_causal_diagnosis_package,
        load_scenario_artifacts,
    )

    arts = load_scenario_artifacts(
        "fault1_structural_seating_check", root=CAPTURES
    )
    return build_causal_diagnosis_package(arts), arts


def attempt_kios_llm_repair(
    pkg: Any,
    faulty_tree: Mapping[str, Any],
    world: Mapping[str, Any],
    run: Any,
) -> Dict[str, Any]:
    from integration.kios_registry_loop.execution_adapter import KIOSExecutionResult
    from integration.kios_registry_loop.repair_adapter import (
        collect_repair_provenance_metadata,
        is_repair_eligible,
        repair_kios_plan_from_btrace,
    )
    from btrace.integrations.kios_repair.assisted_prompt import compose_assisted_target
    from btrace.integrations.kios_repair.guidance import resolve_assisted_authority

    auth = resolve_assisted_authority(pkg)
    eligible = is_repair_eligible(pkg)
    try:
        assisted_target = compose_assisted_target(
            "is_inserted_to(peg_green, slot_green)", pkg, authority=auth
        )
    except Exception as exc:  # noqa: BLE001
        assisted_target = f"<compose failed: {exc}>"

    execution = KIOSExecutionResult(
        status="FAILURE",
        mission_outcome="FAILURE",
        tree_status=run.result,
        failed_node=run.final_node,
        final_world_state=run.world_state,
        trace=run.tick_records,
        structure_map=run.structure_map,
        loop_count=run.tick_count,
        summary=run.summary,
    )
    generation = repair_kios_plan_from_btrace(
        target="is_inserted_to(peg_green, slot_green)",
        initial_world_state=dict(world),
        failed_tree=dict(faulty_tree),
        execution=execution,
        diagnosis=pkg,
    )
    llm_tree = generation.repaired_tree
    seating_still_present = (
        SEATING_CHECK_NODE in json.dumps(llm_tree) if llm_tree else None
    )
    return {
        "eligible": eligible,
        "guidance_status": auth.guidance_status,
        "provenance": collect_repair_provenance_metadata(pkg),
        "confirmed_display": getattr(pkg.confirmed_root_cause, "display", None),
        "confirmed_intervention": getattr(
            pkg.confirmed_root_cause, "validated_intervention_kind", None
        ),
        "assisted_target_preview": assisted_target[:4000],
        "llm_repair_status": generation.status,
        "llm_repair_error": generation.error,
        "llm_repaired_tree_present": llm_tree is not None,
        "llm_repaired_tree": llm_tree,
        "llm_tree_still_has_seating_precondition": seating_still_present,
        "openai_key_present": bool(os.environ.get("OPENAI_API_KEY")),
    }


def _install_pybullet_block_actions(
    root: Any, block_actions: Sequence[str]
) -> List[str]:
    """Force named actions to FAILURE (PyBullet analogue of BlockActionFault).

    Wraps matching behaviour ``initialise``/``update`` so the skill never starts
    and the node reports FAILURE — same locus as symbolic BlockActionFault.
    """
    from btrace.integrations.kios.symbolic_runner import BlockActionFault

    faults = [BlockActionFault(a) for a in block_actions]
    blocked: List[str] = []

    def walk(node: Any) -> None:
        name = str(
            getattr(node, "name", None)
            or getattr(node, "behavior_name", None)
            or ""
        )
        if name and any(f.matches(name) for f in faults):
            blocked.append(name)

            def _init_noop(_self: Any = node) -> None:
                return None

            def _update_fail(_self: Any = node) -> Any:
                import py_trees

                return py_trees.common.Status.FAILURE

            node.initialise = _init_noop  # type: ignore[method-assign]
            node.update = _update_fail  # type: ignore[method-assign]
        for child in getattr(node, "children", None) or []:
            walk(child)

    walk(root)
    return blocked


def execute_repaired_on_pybullet(
    tree: Mapping[str, Any],
    world: Mapping[str, Any],
    config: Mapping[str, Any],
    *,
    frames_dir: Path,
    timeout_sec: float = 90.0,
    block_actions: Optional[Sequence[str]] = None,
    frame_every_n_ticks: int = 2,
) -> Dict[str, Any]:
    """Run KIOS tree against ConfigurablePyBulletBackend; dump frames + stitch later.

    Always captures frames through success, failure, or timeout so failed
    missions still yield ``08_pybullet_run.mp4``.

    ``frame_every_n_ticks`` controls mid-run sampling (1 = every tick). Insert
    events are tagged so callers can hold a clear before/after around the
    kinematic teleport without inventing interpolated motion.
    """
    import numpy as np
    import py_trees
    import pybullet as p
    from kios_bt.bt_factory import BehaviorTreeFactory
    from kios_bt.bt_stewardship import BehaviorTreeStewardship
    from kios_robot.data_types import KiosObject, MiosObject, TaskScene, Toolbox
    from kios_robot.robot_interface import RobotInterface
    from kios_world.world_interface import WorldInterface
    from coral_pipeline.tier_b_gear002.identity_task_factory import (
        IdentityAwareMiosTaskFactory,
    )
    from coral_pipeline.tier_b_gear002.runner import _ServerThread

    py_trees.logging.level = py_trees.logging.Level.ERROR
    frames_dir.mkdir(parents=True, exist_ok=True)

    documents = {
        item["name"]: _synthetic_mios_doc(item["name"], item["pose"])
        for item in config["objects"]
    }
    scene = TaskScene()
    for name, doc in documents.items():
        scene.object_map[name] = KiosObject.from_mios_object(MiosObject.from_json(doc))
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

    frame_paths: List[str] = []
    frame_tags: List[str] = []
    insert_hold_indices: List[Dict[str, Any]] = []
    blocked_installed: List[str] = []
    tick_i = 0
    last_status = ""
    motion_frame_i = 0
    pending_place_before: Optional[int] = None
    import threading

    capture_lock = threading.Lock()
    place_barrier = threading.Lock()
    result: Dict[str, Any] = {
        "result": "error",
        "summary": "pybullet capture did not complete",
        "final_node": None,
        "world_state": dict(world),
    }
    world_final: Dict[str, Any] = dict(world)
    snapshot: Dict[str, Any] = {}
    rpc_sequence: List[Any] = []
    event_log: List[Any] = []
    run_error: Optional[str] = None
    n_ticks = max(1, int(frame_every_n_ticks))

    def _capture(backend: Any, tag: str) -> int:
        cam = config.get("camera") or {}
        view = p.computeViewMatrixFromYawPitchRoll(
            cameraTargetPosition=cam.get("target", [0.5, 0.0, 0.3]),
            distance=float(cam.get("distance", 1.3)),
            yaw=float(cam.get("yaw", 45)),
            pitch=float(cam.get("pitch", -35)),
            roll=0.0,
            upAxisIndex=2,
            physicsClientId=backend.client,
        )
        fov = float(cam.get("fov", 60))
        width = int(cam.get("width", 640))
        height = int(cam.get("height", 480))
        aspect = width / float(max(1, height))
        proj = p.computeProjectionMatrixFOV(
            fov=fov, aspect=aspect, nearVal=0.05, farVal=3.0
        )
        w, h, rgba, _, _ = p.getCameraImage(
            width,
            height,
            viewMatrix=view,
            projectionMatrix=proj,
            physicsClientId=backend.client,
        )
        out = frames_dir / f"{tag}.png"
        try:
            from PIL import Image

            arr = np.array(rgba, dtype=np.uint8).reshape(h, w, 4)[:, :, :3]
            Image.fromarray(arr).save(out)
        except Exception:
            raw = frames_dir / f"{tag}.rgba"
            raw.write_bytes(
                bytes(rgba) if not isinstance(rgba, (bytes, bytearray)) else rgba
            )
            out = raw
        with capture_lock:
            frame_paths.append(str(out))
            frame_tags.append(tag)
            return len(frame_paths) - 1

    def _motion_hook(kind: str) -> None:
        """Called on the MIOS server thread during scripted motion / place."""
        nonlocal motion_frame_i, pending_place_before
        motion_frame_i += 1
        if kind == "before_place":
            # Hold barrier across before→after so mid-tick captures cannot
            # interleave (RPC and the BT tick loop can race).
            place_barrier.acquire()
            idx = _capture(backend_ref[0], f"place_{motion_frame_i:04d}_before_insert")
            pending_place_before = idx
            return
        if kind == "after_place":
            try:
                idx = _capture(
                    backend_ref[0], f"place_{motion_frame_i:04d}_after_insert"
                )
                insert_hold_indices.append(
                    {
                        "before_index": pending_place_before,
                        "after_index": idx,
                        "tick": tick_i,
                        "inserts": [{"event": "insert", "via": "place_hook"}],
                        "note": (
                            "Kinematic single-tick teleport — "
                            "hold before/after; do not interpolate."
                        ),
                    }
                )
                pending_place_before = None
            finally:
                if place_barrier.locked():
                    place_barrier.release()
            return
        _capture(backend_ref[0], f"motion_{motion_frame_i:04d}_{kind}")

    backend_ref: List[Any] = [None]

    try:
        with _ServerThread(config, gui=False, start_hold_seconds=0.5) as server:
            backend = server.service.backend
            backend_ref[0] = backend
            backend.motion_frame_hook = _motion_hook
            # Dense enough for ~8–10 fps playback of arm sweeps (config motion
            # is ~24 IK substeps; stride 2 → ~12 captures per reach).
            backend.motion_capture_stride = max(
                1, int((config.get("motion") or {}).get("capture_stride", 2))
            )
            _capture(backend, "00_initial_scene")

            try:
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
                world_if = WorldInterface()
                world_if.load_world_from_json(dict(world))
                factory = BehaviorTreeFactory(
                    world_interface=world_if, robot_interface=robot
                )
                steward = BehaviorTreeStewardship(
                    behaviortree_factory=factory,
                    world_interface=world_if,
                    robot_interface=robot,
                )
                steward.generate_behavior_tree_from_skeleton(copy.deepcopy(dict(tree)))
                steward.setup_behavior_tree()
                if block_actions:
                    blocked_installed.extend(
                        _install_pybullet_block_actions(
                            steward.behavior_tree.root, list(block_actions)
                        )
                    )

                from kios_bt.bt_stewardship import TreeResult

                period_sec = 0.025
                t0 = time.time()
                frame_i = 0
                seen_events = len(getattr(backend, "event_log", []) or [])
                while True:
                    if time.time() - t0 > timeout_sec:
                        tip = steward.behavior_tree.root.tip()
                        steward.tree_result = TreeResult(
                            result="timeout",
                            summary="timeout in peg_slot capture loop",
                            final_node=(
                                steward.extract_node_metadata(tip).to_json()
                                if tip
                                else None
                            ),
                            world_state=world_if.get_world_to_json(),
                        )
                        break
                    live_log = list(getattr(backend, "event_log", []) or [])
                    seen_events = len(live_log)

                    steward.behavior_tree.tick()
                    tick_i += 1
                    status = steward.behavior_tree.root.status
                    live_log = list(getattr(backend, "event_log", []) or [])
                    new_events = live_log[seen_events:]
                    inserts = [
                        e
                        for e in new_events
                        if isinstance(e, dict) and e.get("event") == "insert"
                    ]
                    seen_events = len(live_log)
                    should_capture = (
                        tick_i == 1
                        or tick_i % n_ticks == 0
                        or bool(inserts)
                        or status
                        in (
                            py_trees.common.Status.SUCCESS,
                            py_trees.common.Status.FAILURE,
                        )
                    )
                    if should_capture:
                        # Wait out any in-flight kinematic place so we never
                        # splice a mid-tick frame between before/after.
                        with place_barrier:
                            frame_i += 1
                            tag = f"mid_{frame_i:03d}_t{tick_i:04d}"
                            if inserts:
                                tag += "_after_insert"
                            _capture(backend, tag)
                    if status == py_trees.common.Status.SUCCESS:
                        steward.tree_result = TreeResult(
                            result="success",
                            summary="Behavior tree tick returns success",
                            final_node=None,
                            world_state=world_if.get_world_to_json(),
                        )
                        break
                    if status == py_trees.common.Status.FAILURE:
                        tip = steward.behavior_tree.root.tip()
                        steward.tree_result = TreeResult(
                            result="failure",
                            summary="Behavior tree tick returns failure",
                            final_node=(
                                steward.extract_node_metadata(tip).to_json()
                                if tip
                                else None
                            ),
                            world_state=world_if.get_world_to_json(),
                        )
                        break
                    time.sleep(period_sec)

                result = steward.tree_result.to_json()
                world_final = world_if.get_world_to_json()
                last_status = str(getattr(steward.behavior_tree.root, "status", ""))
            except Exception as exc:  # noqa: BLE001
                run_error = f"{type(exc).__name__}: {exc}"
                result = {
                    "result": "error",
                    "summary": run_error,
                    "final_node": None,
                    "world_state": world_final,
                }
            finally:
                try:
                    time.sleep(0.3)
                    _capture(backend, "zz_final_scene")
                    snapshot = backend.snapshot()
                    rpc_sequence = copy.deepcopy(backend.call_log)
                    event_log = copy.deepcopy(getattr(backend, "event_log", []))
                except Exception:
                    pass
    except Exception as exc:  # noqa: BLE001
        run_error = run_error or f"{type(exc).__name__}: {exc}"
        result = {
            "result": "error",
            "summary": run_error,
            "final_node": None,
            "world_state": world_final,
        }

    # Give the RPC port a moment to release after ServerThread teardown.
    time.sleep(1.5)

    # Collision / layout check: pairwise distances of object bases from config
    positions = {
        item["name"]: (item["pose"][12], item["pose"][13], item["pose"][14])
        for item in config["objects"]
    }
    pair_dists = []
    names = sorted(positions)
    min_dist = 1e9
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            pa, pb = positions[a], positions[b]
            d = (
                (pa[0] - pb[0]) ** 2
                + (pa[1] - pb[1]) ** 2
                + (pa[2] - pb[2]) ** 2
            ) ** 0.5
            pair_dists.append({"a": a, "b": b, "distance_m": round(d, 4)})
            min_dist = min(min_dist, d)

    goal_pairs = [tuple(p) for p in (config.get("goal") or {}).get("all_pairs") or []]
    goal_pair_set = {frozenset(pair) for pair in goal_pairs}

    # Runtime body distances from final snapshot (under load)
    runtime_min = None
    runtime_min_non_goal = None
    runtime_pairs: List[Dict[str, Any]] = []
    bodies = (snapshot or {}).get("objects") or {}
    if isinstance(bodies, dict) and len(bodies) >= 2:
        bnames = sorted(bodies)
        runtime_min = 1e9
        runtime_min_non_goal = 1e9
        for i, a in enumerate(bnames):
            for b in bnames[i + 1 :]:
                pa = bodies[a].get("position") or bodies[a].get("pose")
                pb = bodies[b].get("position") or bodies[b].get("pose")
                if not pa or not pb:
                    continue
                d = (
                    (float(pa[0]) - float(pb[0])) ** 2
                    + (float(pa[1]) - float(pb[1])) ** 2
                    + (float(pa[2]) - float(pb[2])) ** 2
                ) ** 0.5
                matched = frozenset((a, b)) in goal_pair_set
                runtime_pairs.append(
                    {
                        "a": a,
                        "b": b,
                        "distance_m": round(d, 4),
                        "matched_goal_pair": matched,
                    }
                )
                runtime_min = min(runtime_min, d)
                if not matched:
                    runtime_min_non_goal = min(runtime_min_non_goal, d)
        runtime_min = None if runtime_min >= 1e8 else round(runtime_min, 4)
        runtime_min_non_goal = (
            None if runtime_min_non_goal >= 1e8 else round(runtime_min_non_goal, 4)
        )

    inserted_events = [
        e
        for e in event_log
        if e.get("event") == "insert" or e.get("skill") == "insert"
    ]
    relations = [
        r
        for r in (world_final.get("relations") or [])
        if r.get("name") == "is_inserted_to"
    ]
    got = {(r.get("source"), r.get("target")) for r in relations}

    return {
        "kios_tree_result": result,
        "tick_count": tick_i,
        "last_status": last_status,
        "pybullet_snapshot": snapshot,
        "rpc_sequence": rpc_sequence,
        "event_log": event_log,
        "insert_events": inserted_events,
        "world_is_inserted_to": relations,
        "goal_pairs_satisfied": {
            f"{a}->{b}": (a, b) in got for a, b in goal_pairs
        },
        "layout_min_pairwise_distance_m": None if min_dist > 1e8 else round(min_dist, 4),
        "layout_pairwise_distances": pair_dists,
        "runtime_min_pairwise_distance_m": runtime_min,
        "runtime_min_non_goal_pair_distance_m": runtime_min_non_goal,
        "runtime_pairwise_distances": runtime_pairs,
        "collision_flags": {
            item["name"]: bool((item.get("geometry") or {}).get("collision"))
            for item in config["objects"] + config["tools"]
        },
        "bodies_in_scene": sorted(bodies.keys()) if isinstance(bodies, dict) else [],
        "frame_paths": frame_paths,
        "frame_tags": frame_tags,
        "insert_hold_indices": insert_hold_indices,
        "insert_presentation": {
            "mechanism": "kinematic_single_tick_teleport",
            "interpolated": False,
            "note": (
                "Insert places the held body at the container frame in one skill "
                "call (ConfigurablePyBulletBackend._place_held_object_at). "
                "Videos should hold a before-frame and after-frame; never blend."
            ),
        },
        "success_symbolic_world": all((a, b) in got for a, b in goal_pairs)
        if goal_pairs
        else False,
        "block_actions": list(block_actions or []),
        "block_actions_installed": blocked_installed,
        "error": run_error,
        "frame_every_n_ticks": n_ticks,
    }


def stitch_frames_to_mp4(
    frame_paths: Sequence[str],
    out_mp4: Path,
    *,
    hold_final_repeats: int = 6,
    framerate: int = 4,
    hold_index_repeats: Optional[Mapping[int, int]] = None,
) -> Optional[str]:
    """Best-effort ffmpeg stitch; returns path or None.

    - ``hold_index_repeats``: map frame index → total appearances (for insert
      before/after pauses). Unlisted frames appear once.
    - ``hold_final_repeats``: total appearances of the last frame (default hold).
    """
    pngs = [p for p in frame_paths if str(p).endswith(".png")]
    if not pngs:
        return None
    holds = {int(k): int(v) for k, v in (hold_index_repeats or {}).items()}
    sequence: List[str] = []
    for i, src in enumerate(pngs):
        reps = max(1, holds.get(i, 1))
        sequence.extend([src] * reps)
    if hold_final_repeats > 1 and sequence:
        # Ensure final state is held even if already boosted via holds.
        last = sequence[-1]
        already = 0
        for pth in reversed(sequence):
            if pth == last:
                already += 1
            else:
                break
        extra = max(0, int(hold_final_repeats) - already)
        sequence.extend([last] * extra)
    if len(sequence) == 1:
        sequence = [sequence[0], sequence[0]]
    seq_dir = out_mp4.parent / "frame_seq"
    if seq_dir.exists():
        shutil.rmtree(seq_dir)
    seq_dir.mkdir(parents=True)
    for i, src in enumerate(sequence):
        shutil.copy(src, seq_dir / f"f_{i:04d}.png")
    import subprocess

    cmd = [
        "ffmpeg",
        "-y",
        "-framerate",
        str(int(framerate)),
        "-i",
        str(seq_dir / "f_%04d.png"),
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        str(out_mp4),
    ]
    try:
        subprocess.run(cmd, check=True, capture_output=True)
        return str(out_mp4)
    except Exception as exc:  # noqa: BLE001
        (out_mp4.parent / "ffmpeg_error.txt").write_text(str(exc), encoding="utf-8")
        return None


def main() -> None:
    import py_trees
    from btrace.integrations.kios.symbolic_runner import run_kios_skeleton

    py_trees.logging.level = py_trees.logging.Level.ERROR

    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M%SZ")
    out = CAPTURES / f"fault1_repair_pybullet_{stamp}"
    out.mkdir(parents=True, exist_ok=True)

    report: Dict[str, Any] = {
        "fault": asdict_gt(),
        "stamp": stamp,
        "out_dir": str(out),
        "deviations": [],
    }

    # --- 0. Faulty run + export tree/ticks ---
    faulty_tree = build_fault1_tree()
    world = make_clean_world()
    run = run_fault1()
    _write_json(out / "00_faulty_tree.json", faulty_tree)
    _write_json(out / "00_initial_world.json", world)
    _write_json(
        out / "01_faulty_tick_records.json",
        {
            "result": run.result,
            "summary": run.summary,
            "final_node": run.final_node,
            "tick_count": run.tick_count,
            "tick_records": run.tick_records,
            "world_state": run.world_state,
        },
    )
    # Copy existing diagnosis artifacts
    src_diag = CAPTURES / "fault1_structural_seating_check"
    diag_copy = out / "02_diagnosis"
    if src_diag.is_dir():
        shutil.copytree(src_diag, diag_copy, dirs_exist_ok=True)
    report["faulty_run"] = {
        "result": run.result,
        "final_node": (run.final_node or {}).get("name"),
        "ticks": run.tick_count,
    }

    # --- 1. Diagnosis package + KIOS guidance / LLM attempt ---
    pkg, arts = build_diagnosis_package()
    llm_info = attempt_kios_llm_repair(pkg, faulty_tree, world, run)
    llm_tree = llm_info.pop("llm_repaired_tree", None)
    _write_json(out / "03_kios_repair_guidance.json", llm_info)
    if llm_tree is not None:
        _write_json(out / "03b_llm_repaired_tree.json", llm_tree)
    report["kios_guidance"] = {
        "eligible": llm_info["eligible"],
        "confirmed_display": llm_info["confirmed_display"],
        "confirmed_intervention": llm_info["confirmed_intervention"],
        "llm_repair_status": llm_info["llm_repair_status"],
        "llm_repair_error": llm_info["llm_repair_error"],
        "openai_key_present": llm_info["openai_key_present"],
        "llm_tree_still_has_seating_precondition": llm_info.get(
            "llm_tree_still_has_seating_precondition"
        ),
    }
    if llm_info["confirmed_intervention"] != "REMOVE_NODE":
        report["deviations"].append(
            "BTRACE confirmed intervention is "
            f"{llm_info['confirmed_intervention']!r} (display="
            f"{llm_info['confirmed_display']!r}), not REMOVE_NODE — "
            "LLM guidance is steered to initial-state repair, not deleting the "
            "orphan precondition that Fault #1 planted."
        )
    if llm_info["llm_repaired_tree_present"]:
        report["deviations"].append(
            f"Live KIOS LLM repair returned status={llm_info['llm_repair_status']}; "
            "seating_confirmed precondition still present in LLM tree="
            f"{llm_info.get('llm_tree_still_has_seating_precondition')}. "
            "Proceeding with surgical REMOVE_NODE for the planted structural fix "
            "(hero Stage-5 analogue) so PyBullet executes a mission-capable tree."
        )
    else:
        report["deviations"].append(
            f"Live KIOS LLM repair unavailable (status={llm_info['llm_repair_status']}, "
            f"error={llm_info['llm_repair_error']!r}). Applying surgical REMOVE_NODE "
            "on seating_confirmed (hero Stage-5 analogue / ground-truth structural fix)."
        )

    # --- 2. Surgical REMOVE_NODE repaired tree ---
    repaired_tree, remove_meta = apply_remove_node_repair(
        faulty_tree, SEATING_CHECK_NODE
    )
    _write_json(out / "04_repaired_tree.json", repaired_tree)
    _write_json(out / "04_remove_node_meta.json", remove_meta)
    assert SEATING_CHECK_NODE not in str(repaired_tree)
    assert SEATING_CONFIRMED not in str(
        [n for n in str(repaired_tree).split("precondition:") if "seating" in n]
    ) or SEATING_CHECK_NODE not in str(repaired_tree)

    sym = run_kios_skeleton(
        repaired_tree,
        make_clean_world(),
        loop_max=100,
        exclude_node_types=["target"],
    )
    _write_json(
        out / "05_repaired_symbolic_run.json",
        {
            "result": sym.result,
            "ticks": sym.tick_count,
            "final_node": sym.final_node,
            "inserted": [
                r
                for r in sym.world_state.get("relations", [])
                if r.get("name") == "is_inserted_to"
            ],
        },
    )
    report["repaired_symbolic"] = {
        "result": sym.result,
        "ticks": sym.tick_count,
        "success": sym.result == "success",
    }
    if sym.result != "success":
        report["deviations"].append(
            f"Repaired tree did not succeed symbolically: {sym.result}"
        )

    # --- 3. PyBullet execution (all 3 pairs) ---
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    shutil.copy(CONFIG_PATH, out / "06_pybullet_config.json")
    frames_dir = out / "07_frames"
    try:
        pb = execute_repaired_on_pybullet(
            repaired_tree,
            make_clean_world(),
            config,
            frames_dir=frames_dir,
            timeout_sec=120.0,
        )
    except Exception as exc:  # noqa: BLE001
        pb = {"error": f"{type(exc).__name__}: {exc}"}
        report["deviations"].append(f"PyBullet execution failed: {exc}")
    _write_json(out / "07_pybullet_execution.json", pb)

    video = None
    if isinstance(pb, dict) and pb.get("frame_paths"):
        video = stitch_frames_to_mp4(pb["frame_paths"], out / "08_pybullet_run.mp4")
    report["pybullet"] = {
        "error": pb.get("error") if isinstance(pb, dict) else None,
        "kios_result": (pb.get("kios_tree_result") or {}).get("result")
        if isinstance(pb, dict)
        else None,
        "last_status": pb.get("last_status") if isinstance(pb, dict) else None,
        "insert_events": pb.get("insert_events") if isinstance(pb, dict) else None,
        "goal_pairs_satisfied": pb.get("goal_pairs_satisfied")
        if isinstance(pb, dict)
        else None,
        "bodies_in_scene": pb.get("bodies_in_scene") if isinstance(pb, dict) else None,
        "layout_min_pairwise_distance_m": pb.get("layout_min_pairwise_distance_m")
        if isinstance(pb, dict)
        else None,
        "runtime_min_pairwise_distance_m": pb.get("runtime_min_pairwise_distance_m")
        if isinstance(pb, dict)
        else None,
        "runtime_min_non_goal_pair_distance_m": pb.get(
            "runtime_min_non_goal_pair_distance_m"
        )
        if isinstance(pb, dict)
        else None,
        "collision_flags": pb.get("collision_flags") if isinstance(pb, dict) else None,
        "success_symbolic_world": pb.get("success_symbolic_world")
        if isinstance(pb, dict)
        else None,
        "n_frames": len(pb.get("frame_paths") or []) if isinstance(pb, dict) else 0,
        "video": video,
    }
    if isinstance(pb, dict) and not pb.get("error"):
        bodies = pb.get("bodies_in_scene") or []
        expected = {"peg_red", "peg_blue", "peg_green", "slot_red", "slot_blue", "slot_green"}
        if set(bodies) < expected:
            report["deviations"].append(
                f"PyBullet scene missing expected bodies: {sorted(expected - set(bodies))}"
            )
        else:
            report["deviations"].append(
                "All three peg/slot pairs present together in ConfigurablePyBullet "
                f"scene ({sorted(bodies)})."
            )
        layout_min = pb.get("layout_min_pairwise_distance_m")
        runtime_min = pb.get("runtime_min_pairwise_distance_m")
        runtime_non_goal = pb.get("runtime_min_non_goal_pair_distance_m")
        if layout_min is not None and layout_min < 0.05:
            report["deviations"].append(
                "Config layouts closer than 5cm — pose conflict risk "
                f"(min={layout_min}m)."
            )
        else:
            report["deviations"].append(
                "Collision disabled on peg/slot bodies (kinematic insert pattern); "
                f"config min pairwise center distance={layout_min}m; "
                f"runtime overall min={runtime_min}m (matched peg↔slot after insert "
                f"co-locate at 0); non-goal-pair min={runtime_non_goal}m — "
                "no unintended multi-pair contact fighting under this load."
            )
        if not pb.get("success_symbolic_world"):
            report["deviations"].append(
                "PyBullet run did not satisfy all three is_inserted_to goal pairs "
                f"in world state: {pb.get('goal_pairs_satisfied')}"
            )

    _write_json(out / "09_run_report.json", report)
    print(json.dumps(report, indent=2, default=str))
    if not report["repaired_symbolic"]["success"]:
        raise SystemExit(1)


def asdict_gt() -> Dict[str, Any]:
    from dataclasses import asdict

    return asdict(GT_FAULT1)


if __name__ == "__main__":
    main()
