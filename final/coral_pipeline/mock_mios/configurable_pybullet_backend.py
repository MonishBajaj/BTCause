"""Configuration-driven kinematic PyBullet backend for MIOS-shaped requests."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Any, Mapping, Sequence

import pybullet as p
import pybullet_data


def wire_pose_to_bullet(
    values: Sequence[float],
) -> tuple[list[float], tuple[float, float, float, float]]:
    """Decode KIOS's matrix.T.flatten() pose representation."""
    if len(values) != 16:
        raise ValueError("a KIOS pose must contain 16 values")
    matrix = [
        [float(values[column * 4 + row]) for column in range(4)]
        for row in range(4)
    ]
    position = [matrix[0][3], matrix[1][3], matrix[2][3]]
    rotation = [matrix[row][column] for row in range(3) for column in range(3)]
    return position, _matrix_to_quaternion(rotation)


def matrix_pose_to_bullet(
    matrix: Sequence[Sequence[float]],
) -> tuple[list[float], tuple[float, float, float, float]]:
    if len(matrix) != 4 or any(len(row) != 4 for row in matrix):
        raise ValueError("a transform must be a 4x4 matrix")
    wire = [float(matrix[row][column]) for column in range(4) for row in range(4)]
    return wire_pose_to_bullet(wire)


def _matrix_to_quaternion(
    rotation: Sequence[float],
) -> tuple[float, float, float, float]:
    m00, m01, m02, m10, m11, m12, m20, m21, m22 = rotation
    trace = m00 + m11 + m22
    if trace > 0:
        scale = math.sqrt(trace + 1.0) * 2
        quaternion = (
            (m21 - m12) / scale,
            (m02 - m20) / scale,
            (m10 - m01) / scale,
            scale / 4,
        )
    elif m00 > m11 and m00 > m22:
        scale = math.sqrt(1.0 + m00 - m11 - m22) * 2
        quaternion = (
            scale / 4,
            (m01 + m10) / scale,
            (m02 + m20) / scale,
            (m21 - m12) / scale,
        )
    elif m11 > m22:
        scale = math.sqrt(1.0 + m11 - m00 - m22) * 2
        quaternion = (
            (m01 + m10) / scale,
            scale / 4,
            (m12 + m21) / scale,
            (m02 - m20) / scale,
        )
    else:
        scale = math.sqrt(1.0 + m22 - m00 - m11) * 2
        quaternion = (
            (m02 + m20) / scale,
            (m12 + m21) / scale,
            scale / 4,
            (m10 - m01) / scale,
        )
    norm = math.sqrt(sum(component * component for component in quaternion))
    if norm == 0:
        raise ValueError("pose rotation produces a zero quaternion")
    return tuple(component / norm for component in quaternion)


@dataclass(frozen=True)
class BackendResult:
    meaningful: bool = True
    detail: str = "ok"


class ConfigurablePyBulletBackend:
    """Kinematic bridge whose object and tool identities come from configuration."""

    END_EFFECTOR_LINK = 11
    ARM_JOINTS = tuple(range(7))
    FINGER_JOINTS = (9, 10)
    LOWER_LIMITS = (-2.9671, -1.8326, -2.9671, -3.1416, -2.9671, -0.0873, -2.9671)
    UPPER_LIMITS = (2.9671, 1.8326, 2.9671, 0.0, 2.9671, 3.8223, 2.9671)

    def __init__(self, config: Mapping[str, Any], *, gui: bool = False) -> None:
        self.config = self._validate_config(config)
        self.client = p.connect(p.GUI if gui else p.DIRECT)
        if self.client < 0:
            raise RuntimeError("unable to connect to PyBullet")
        self.gui = gui
        motion = self.config.get("motion", {})
        self.motion_fps = int(motion.get("fps", 60))
        self.arm_motion_seconds = float(motion.get("arm_seconds", 0.9))
        self.gripper_motion_seconds = float(motion.get("gripper_seconds", 0.3))
        # Optional hook(kind: str) invoked on the server/dispatch thread during
        # scripted motion and around kinematic place (insert teleport).
        self.motion_frame_hook: Any = None
        self.motion_capture_stride = max(1, int(motion.get("capture_stride", 3)))
        self.call_log: list[dict[str, Any]] = []
        self.event_log: list[dict[str, Any]] = []
        self.object_bodies: dict[str, int] = {}
        self.tool_body: int | None = None
        self.tool_constraint: int | None = None
        self.grasp_constraint: int | None = None
        self.held_object_name: str | None = None
        self.active_insertable: str | None = None
        self.active_target: str | None = None
        self.ee_to_object: tuple[
            tuple[float, float, float],
            tuple[float, float, float, float],
        ] | None = None
        self.current_tool = str(self.config["initial_tool"])
        self.current_tool_pose = ([0.0, 0.0, 0.0], (0.0, 0.0, 0.0, 1.0))
        self.current_tcp_pose = ([0.0, 0.0, 0.0], (0.0, 0.0, 0.0, 1.0))
        self.gripper_width = 0.08
        self._build_scene()

    @staticmethod
    def _validate_config(config: Mapping[str, Any]) -> dict[str, Any]:
        data = dict(config)
        objects = data.get("objects")
        tools = data.get("tools")
        if not isinstance(objects, list) or not objects:
            raise ValueError("config objects must be a non-empty list")
        if not isinstance(tools, list) or not tools:
            raise ValueError("config tools must be a non-empty list")
        object_names = [item.get("name") for item in objects]
        tool_names = [item.get("name") for item in tools]
        if any(not name for name in object_names) or len(set(object_names)) != len(object_names):
            raise ValueError("object names must be present and unique")
        if any(not name for name in tool_names) or len(set(tool_names)) != len(tool_names):
            raise ValueError("tool names must be present and unique")
        for item in objects:
            wire_pose_to_bullet(item["pose"])
            if item.get("geometry", {}).get("type") not in {"box", "cylinder", "sphere"}:
                raise ValueError(f"unsupported geometry for object {item['name']}")
        for item in tools:
            matrix_pose_to_bullet(item["EE_T_TCP"])
        if data.get("initial_tool") not in set(tool_names):
            raise ValueError("initial_tool is not defined in tools")
        return data

    @property
    def objects(self) -> dict[str, Mapping[str, Any]]:
        return {item["name"]: item for item in self.config["objects"]}

    @property
    def tools(self) -> dict[str, Mapping[str, Any]]:
        return {item["name"]: item for item in self.config["tools"]}

    def _build_scene(self) -> None:
        p.resetSimulation(physicsClientId=self.client)
        p.setAdditionalSearchPath(pybullet_data.getDataPath(), physicsClientId=self.client)
        p.setGravity(*self.config.get("gravity", [0, 0, 0]), physicsClientId=self.client)
        p.configureDebugVisualizer(p.COV_ENABLE_GUI, 0, physicsClientId=self.client)
        p.loadURDF("plane.urdf", physicsClientId=self.client)
        camera = self.config.get("camera", {})
        p.resetDebugVisualizerCamera(
            cameraDistance=float(camera.get("distance", 1.15)),
            cameraYaw=float(camera.get("yaw", 50)),
            cameraPitch=float(camera.get("pitch", -32)),
            cameraTargetPosition=camera.get("target", [0.45, 0.0, 0.3]),
            physicsClientId=self.client,
        )
        self.robot = p.loadURDF(
            "franka_panda/panda.urdf",
            useFixedBase=True,
            physicsClientId=self.client,
        )
        for joint in range(p.getNumJoints(self.robot, physicsClientId=self.client)):
            info = p.getJointInfo(self.robot, joint, physicsClientId=self.client)
            if info[2] in (p.JOINT_REVOLUTE, p.JOINT_PRISMATIC):
                p.setJointMotorControl2(
                    self.robot,
                    joint,
                    p.VELOCITY_CONTROL,
                    force=0,
                    physicsClientId=self.client,
                )
        rest = self.config.get("robot_rest_pose", [0, -0.35, 0, -2.15, 0, 1.8, 0.75])
        for joint, value in zip(self.ARM_JOINTS, rest):
            p.resetJointState(self.robot, joint, float(value), physicsClientId=self.client)
        for item in self.config["objects"]:
            self.object_bodies[item["name"]] = self._create_object(item)
        self._attach_tool(self.current_tool)
        self.current_tcp_pose = self._actual_tcp_pose()

    def _shape(self, geometry: Mapping[str, Any], *, collision: bool) -> int:
        kind = geometry["type"]
        kwargs: dict[str, Any]
        if kind == "sphere":
            kwargs = {"radius": float(geometry["radius"])}
            shape_type = p.GEOM_SPHERE
        elif kind == "cylinder":
            kwargs = {
                "radius": float(geometry["radius"]),
                ("height" if collision else "length"): float(geometry["length"]),
            }
            shape_type = p.GEOM_CYLINDER
        else:
            kwargs = {"halfExtents": [float(v) for v in geometry["half_extents"]]}
            shape_type = p.GEOM_BOX
        if collision:
            return p.createCollisionShape(
                shape_type, physicsClientId=self.client, **kwargs
            )
        kwargs["rgbaColor"] = geometry.get("color", [0.6, 0.6, 0.6, 1.0])
        return p.createVisualShape(shape_type, physicsClientId=self.client, **kwargs)

    def _create_object(self, item: Mapping[str, Any]) -> int:
        position, orientation = wire_pose_to_bullet(item["pose"])
        geometry = item["geometry"]
        visual = self._shape(geometry, collision=False)
        collision = (
            self._shape(geometry, collision=True)
            if bool(geometry.get("collision", True))
            else -1
        )
        return p.createMultiBody(
            baseMass=float(item.get("mass", 0.0)),
            baseCollisionShapeIndex=collision,
            baseVisualShapeIndex=visual,
            basePosition=position,
            baseOrientation=orientation,
            physicsClientId=self.client,
        )

    def close(self) -> None:
        if p.isConnected(self.client):
            p.disconnect(self.client)

    def _attach_tool(self, name: str) -> None:
        if name not in self.tools:
            raise ValueError(f"unknown tool: {name}")
        if self.tool_constraint is not None:
            p.removeConstraint(self.tool_constraint, physicsClientId=self.client)
        if self.tool_body is not None:
            p.removeBody(self.tool_body, physicsClientId=self.client)
        tool = self.tools[name]
        self.current_tool_pose = matrix_pose_to_bullet(tool["EE_T_TCP"])
        geometry = tool.get(
            "geometry",
            {
                "type": "box",
                "half_extents": [0.035, 0.025, 0.05],
                "color": [0.8, 0.35, 0.15, 1],
            },
        )
        visual = self._shape(geometry, collision=False)
        collision = self._shape(geometry, collision=True)
        self.tool_body = p.createMultiBody(
            baseMass=max(0.001, float(tool.get("mass", 0.0))),
            baseCollisionShapeIndex=collision,
            baseVisualShapeIndex=visual,
            physicsClientId=self.client,
        )
        tool_position, tool_orientation = self.current_tool_pose
        center = [component / 2 for component in tool_position]
        self.tool_constraint = p.createConstraint(
            self.robot,
            self.END_EFFECTOR_LINK,
            self.tool_body,
            -1,
            p.JOINT_FIXED,
            [0, 0, 0],
            center,
            [0, 0, 0],
            childFrameOrientation=tool_orientation,
            physicsClientId=self.client,
        )
        self.current_tool = name
        self.event_log.append({"event": "tool_attached", "tool": name})

    def _actual_ee_pose(
        self,
    ) -> tuple[tuple[float, float, float], tuple[float, float, float, float]]:
        state = p.getLinkState(
            self.robot,
            self.END_EFFECTOR_LINK,
            computeForwardKinematics=True,
            physicsClientId=self.client,
        )
        return tuple(state[4]), tuple(state[5])

    def _actual_tcp_pose(
        self,
    ) -> tuple[list[float], tuple[float, float, float, float]]:
        ee_position, ee_orientation = self._actual_ee_pose()
        position, orientation = p.multiplyTransforms(
            ee_position,
            ee_orientation,
            self.current_tool_pose[0],
            self.current_tool_pose[1],
        )
        return list(position), tuple(orientation)

    def _move_tcp(self, values: Sequence[float]) -> None:
        target_position, target_orientation = wire_pose_to_bullet(values)
        inverse_tcp = p.invertTransform(*self.current_tool_pose)
        hand_position, hand_orientation = p.multiplyTransforms(
            target_position, target_orientation, *inverse_tcp
        )
        start_joints = [
            p.getJointState(self.robot, joint, physicsClientId=self.client)[0]
            for joint in self.ARM_JOINTS
        ]
        joints = p.calculateInverseKinematics(
            self.robot,
            self.END_EFFECTOR_LINK,
            hand_position,
            hand_orientation,
            lowerLimits=self.LOWER_LIMITS,
            upperLimits=self.UPPER_LIMITS,
            jointRanges=[
                upper - lower for lower, upper in zip(self.LOWER_LIMITS, self.UPPER_LIMITS)
            ],
            restPoses=start_joints,
            maxNumIterations=1000,
            residualThreshold=1e-7,
            physicsClientId=self.client,
        )
        frame_count = max(1, round(self.arm_motion_seconds * self.motion_fps))
        for frame in range(1, frame_count + 1):
            progress = frame / frame_count
            eased = progress * progress * (3.0 - 2.0 * progress)
            for joint, start, target in zip(self.ARM_JOINTS, start_joints, joints):
                p.resetJointState(
                    self.robot,
                    joint,
                    start + (target - start) * eased,
                    physicsClientId=self.client,
                )
            p.performCollisionDetection(physicsClientId=self.client)
            self._sync_held_object()
            p.stepSimulation(physicsClientId=self.client)
            if self.motion_frame_hook is not None and (
                frame == 1
                or frame == frame_count
                or frame % self.motion_capture_stride == 0
            ):
                self.motion_frame_hook("arm_move")
            if self.gui:
                time.sleep(1.0 / self.motion_fps)
        self.current_tcp_pose = self._actual_tcp_pose()

    def _sync_held_object(self) -> None:
        if self.held_object_name is None or self.ee_to_object is None:
            return
        position, orientation = p.multiplyTransforms(
            *self._actual_ee_pose(), *self.ee_to_object
        )
        p.resetBasePositionAndOrientation(
            self.object_bodies[self.held_object_name],
            position,
            orientation,
            physicsClientId=self.client,
        )

    def _place_held_object_at(
        self, position: Sequence[float], orientation: Sequence[float]
    ) -> None:
        if self.held_object_name is None:
            raise ValueError("cannot place an object when nothing is held")
        # Kinematic teleport: expose clear before/after hooks — never blend.
        if self.motion_frame_hook is not None:
            self.motion_frame_hook("before_place")
        if self.grasp_constraint is not None:
            p.removeConstraint(self.grasp_constraint, physicsClientId=self.client)
        inverse_ee = p.invertTransform(*self._actual_ee_pose())
        relative = p.multiplyTransforms(
            *inverse_ee, list(position), list(orientation)
        )
        self.ee_to_object = (tuple(relative[0]), tuple(relative[1]))
        p.resetBasePositionAndOrientation(
            self.object_bodies[self.held_object_name],
            position,
            orientation,
            physicsClientId=self.client,
        )
        self.grasp_constraint = p.createConstraint(
            self.robot,
            self.END_EFFECTOR_LINK,
            self.object_bodies[self.held_object_name],
            -1,
            p.JOINT_FIXED,
            relative[0],
            [0, 0, 0],
            relative[1],
            physicsClientId=self.client,
        )
        if self.motion_frame_hook is not None:
            self.motion_frame_hook("after_place")

    def _scripted_drive_in(self, context: Mapping[str, Any]) -> None:
        objects = context.get("skill", {}).get("objects", {})
        drivable = objects.get("Drivable")
        container = objects.get("Container")
        if not drivable or not container:
            raise ValueError("drivein requires Drivable and Container identities")
        if self.held_object_name != drivable:
            raise ValueError(f"drivein expected held object {drivable}")
        position, orientation = self.current_tcp_pose
        defaults = self.config.get("drivein", {})
        angle = float(defaults.get("rotation_radians", math.pi / 3))
        depth = float(defaults.get("depth", 0.02))
        euler = p.getEulerFromQuaternion(orientation)
        driven_orientation = p.getQuaternionFromEuler(
            (euler[0], euler[1], euler[2] + angle)
        )
        offset = p.rotateVector(driven_orientation, [0, 0, -depth])
        target = [position[index] + offset[index] for index in range(3)]
        self._move_tcp(_bullet_pose_to_wire(target, driven_orientation))
        self.active_insertable = drivable
        self.active_target = container
        self.event_log.append(
            {"event": "drivein", "object": drivable, "target": container}
        )

    def _set_gripper(self, width: float) -> None:
        tool = self.tools[self.current_tool]
        maximum = float(tool.get("finger_width_max", 0.08))
        minimum = float(tool.get("finger_width_min", 0.0))
        commanded = max(minimum, min(maximum, width))
        target = max(0.0, min(0.04, commanded / 2))
        starts = [
            p.getJointState(self.robot, joint, physicsClientId=self.client)[0]
            for joint in self.FINGER_JOINTS
        ]
        frame_count = max(1, round(self.gripper_motion_seconds * self.motion_fps))
        for frame in range(1, frame_count + 1):
            progress = frame / frame_count
            eased = progress * progress * (3.0 - 2.0 * progress)
            for joint, start in zip(self.FINGER_JOINTS, starts):
                p.resetJointState(
                    self.robot,
                    joint,
                    start + (target - start) * eased,
                    physicsClientId=self.client,
                )
            p.performCollisionDetection(physicsClientId=self.client)
            p.stepSimulation(physicsClientId=self.client)
            if self.motion_frame_hook is not None and (
                frame == 1
                or frame == frame_count
                or frame % self.motion_capture_stride == 0
            ):
                self.motion_frame_hook("gripper_move")
            if self.gui:
                time.sleep(1.0 / self.motion_fps)
        self.gripper_width = commanded

    def dispatch(self, method: str, payload: Any) -> BackendResult:
        self.call_log.append({"method": method, "request": payload})
        if method in {
            "stop_task",
            "wait_for_task",
            "teach_object",
            "teach_object_TCP",
            "update_memory_environment",
        }:
            return BackendResult(detail=f"{method} acknowledged")
        if method == "change_tool":
            name = payload.get("tool")
            if not name:
                raise ValueError("change_tool requires explicit tool identity")
            self._attach_tool(str(name))
            return BackendResult(detail=f"attached {name}")
        if method == "grasp":
            name = payload.get("object")
            if name not in self.object_bodies:
                raise ValueError(f"grasp references unknown object: {name}")
            if self.held_object_name is not None:
                raise ValueError(f"already holding {self.held_object_name}")
            self._set_gripper(float(payload["width"]))
            object_pose = p.getBasePositionAndOrientation(
                self.object_bodies[name], physicsClientId=self.client
            )
            inverse_ee = p.invertTransform(*self._actual_ee_pose())
            relative = p.multiplyTransforms(*inverse_ee, *object_pose)
            self.ee_to_object = (tuple(relative[0]), tuple(relative[1]))
            self.grasp_constraint = p.createConstraint(
                self.robot,
                self.END_EFFECTOR_LINK,
                self.object_bodies[name],
                -1,
                p.JOINT_FIXED,
                relative[0],
                [0, 0, 0],
                relative[1],
                physicsClientId=self.client,
            )
            self.held_object_name = str(name)
            self.event_log.append({"event": "grasp", "object": name})
            return BackendResult(detail=f"closed gripper and attached {name}")
        if method == "move_gripper":
            released = self.held_object_name
            if self.grasp_constraint is not None:
                self._sync_held_object()
                p.removeConstraint(self.grasp_constraint, physicsClientId=self.client)
                self.grasp_constraint = None
                p.resetBaseVelocity(
                    self.object_bodies[released],
                    linearVelocity=[0, 0, 0],
                    angularVelocity=[0, 0, 0],
                    physicsClientId=self.client,
                )
                self.held_object_name = None
                self.ee_to_object = None
                self.event_log.append({"event": "release", "object": released})
            self._set_gripper(float(payload["width"]))
            return BackendResult(detail=f"opened gripper and released {released}")
        if method == "start_task":
            return self._start_task(payload)
        raise ValueError(f"unsupported backend method: {method}")

    def _start_task(self, payload: Mapping[str, Any]) -> BackendResult:
        parameters = payload["parameters"]
        names = parameters["parameters"]["skill_names"]
        if len(names) != 1:
            raise ValueError("backend requires exactly one skill per task")
        skill_name = names[0]
        context = parameters["skills"][skill_name]
        if skill_name == "cartesian_move":
            self._move_tcp(context["skill"]["p0"]["T_T_EE_g"])
            return BackendResult(detail="IK move to configured TCP pose")
        if skill_name in {"load_tool", "unload_tool"}:
            tool = context.get("skill", {}).get("objects", {}).get("Tool")
            if not tool:
                raise ValueError(f"{skill_name} requires Tool identity")
            return BackendResult(detail=f"scripted tool-rack operation for {tool}")
        if skill_name == "insert":
            objects = context.get("skill", {}).get("objects", {})
            insertable = objects.get("Insertable")
            container = objects.get("Container")
            if insertable not in self.object_bodies or container not in self.object_bodies:
                raise ValueError("insert requires known Insertable and Container identities")
            if self.held_object_name != insertable:
                raise ValueError(f"insert expected held object {insertable}")
            self.active_insertable = str(insertable)
            self.active_target = str(container)
            target_wire = context["skill"]["p0"]["O_T_TCP"]
            self._move_tcp(target_wire)
            # This bridge deliberately models insertion kinematically: after the
            # approach, place the named held body at the named target frame.
            self._place_held_object_at(*wire_pose_to_bullet(target_wire))
            self.event_log.append(
                {"event": "insert", "object": insertable, "target": container}
            )
            return BackendResult(detail=f"scripted insertion of {insertable} into {container}")
        if skill_name == "drivein":
            self._scripted_drive_in(context)
            return BackendResult(
                detail=f"scripted drive of {self.active_insertable} into {self.active_target}"
            )
        return BackendResult(False, f"unsupported skill: {skill_name}")

    def snapshot(self) -> dict[str, Any]:
        actual_tcp = self._actual_tcp_pose()
        object_state: dict[str, Any] = {}
        for name, body in self.object_bodies.items():
            position, orientation = p.getBasePositionAndOrientation(
                body, physicsClientId=self.client
            )
            object_state[name] = {
                "position": list(position),
                "orientation": list(orientation),
                "held": name == self.held_object_name,
            }
        relation = None
        if self.active_insertable and self.active_target:
            relation = {
                "insertable": self.active_insertable,
                "container": self.active_target,
                "distance": math.dist(
                    object_state[self.active_insertable]["position"],
                    object_state[self.active_target]["position"],
                ),
            }
        return {
            "current_tool": self.current_tool,
            "held_object": self.held_object_name,
            "gripper_width": self.gripper_width,
            "gripper_open": self.held_object_name is None,
            "tcp_position": list(self.current_tcp_pose[0]),
            "actual_tcp_position": list(actual_tcp[0]),
            "tcp_tracking_error": math.dist(self.current_tcp_pose[0], actual_tcp[0]),
            "objects": object_state,
            "active_relation": relation,
            "events": list(self.event_log),
            "rpc_count": len(self.call_log),
        }


def _bullet_pose_to_wire(
    position: Sequence[float], orientation: Sequence[float]
) -> list[float]:
    rotation = p.getMatrixFromQuaternion(orientation)
    matrix = [
        [rotation[0], rotation[1], rotation[2], position[0]],
        [rotation[3], rotation[4], rotation[5], position[1]],
        [rotation[6], rotation[7], rotation[8], position[2]],
        [0.0, 0.0, 0.0, 1.0],
    ]
    return [matrix[row][column] for column in range(4) for row in range(4)]

