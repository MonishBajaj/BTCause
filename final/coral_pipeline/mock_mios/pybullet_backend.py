"""Small, scenario-specific PyBullet backend for the mock MIOS protocol."""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Any, Sequence

import pybullet as p
import pybullet_data

LAMPBULB_WIRE_POSE = (
    0.6693656531274602, 0.7428706093837956, -0.008580619336939682, 0.0,
    0.7429010068767224, -0.6693866880946819, 0.0005501676047767354, 0.0,
    -0.005335151734134956, -0.006742943865703702, -0.9999630337487471, 0.0,
    0.450180845344367, -0.20396252810056903, 0.3133148892783764, 1.0,
)
LAMPBASE_WIRE_POSE = (
    -0.021928291022070147, 0.999279612263734, 0.030661922120130438, 0.0,
    0.999723498529271, 0.02169443686738099, 0.007938815945123415, 0.0,
    0.007268043718172169, 0.03082812225686747, -0.9994982753454988, 0.0,
    0.4577471412088044, 0.14481611021382101, 0.3222289699729451, 1.0,
)


def wire_pose_to_bullet(values: Sequence[float]) -> tuple[list[float], tuple[float, ...]]:
    """Decode KIOS's matrix.T.flatten() representation."""
    if len(values) != 16:
        raise ValueError("a KIOS pose must contain 16 values")
    matrix = [[float(values[column * 4 + row]) for column in range(4)] for row in range(4)]
    position = [matrix[0][3], matrix[1][3], matrix[2][3]]
    rotation = [matrix[row][column] for row in range(3) for column in range(3)]
    return position, _matrix_to_quaternion(rotation)


def _matrix_to_quaternion(rotation: Sequence[float]) -> tuple[float, float, float, float]:
    m00, m01, m02, m10, m11, m12, m20, m21, m22 = rotation
    trace = m00 + m11 + m22
    if trace > 0:
        scale = math.sqrt(trace + 1.0) * 2
        quaternion = ((m21 - m12) / scale, (m02 - m20) / scale, (m10 - m01) / scale, scale / 4)
    elif m00 > m11 and m00 > m22:
        scale = math.sqrt(1.0 + m00 - m11 - m22) * 2
        quaternion = (scale / 4, (m01 + m10) / scale, (m02 + m20) / scale, (m21 - m12) / scale)
    elif m11 > m22:
        scale = math.sqrt(1.0 + m11 - m00 - m22) * 2
        quaternion = ((m01 + m10) / scale, scale / 4, (m12 + m21) / scale, (m02 - m20) / scale)
    else:
        scale = math.sqrt(1.0 + m22 - m00 - m11) * 2
        quaternion = ((m02 + m20) / scale, (m12 + m21) / scale, scale / 4, (m10 - m01) / scale)
    norm = math.sqrt(sum(component * component for component in quaternion))
    return tuple(component / norm for component in quaternion)


@dataclass(frozen=True)
class BackendResult:
    meaningful: bool = True
    detail: str = "ok"


class PyBulletBackend:
    """Kinematic approximation of the captured lamp mission."""

    END_EFFECTOR_LINK = 11
    ARM_JOINTS = tuple(range(7))
    FINGER_JOINTS = (9, 10)
    LOWER_LIMITS = (-2.9671, -1.8326, -2.9671, -3.1416, -2.9671, -0.0873, -2.9671)
    UPPER_LIMITS = (2.9671, 1.8326, 2.9671, 0.0, 2.9671, 3.8223, 2.9671)

    def __init__(self, *, gui: bool = False) -> None:
        self.client = p.connect(p.GUI if gui else p.DIRECT)
        if self.client < 0:
            raise RuntimeError("unable to connect to PyBullet")
        self.gui = gui
        self.motion_fps = 60
        self.arm_motion_seconds = 0.9
        self.gripper_motion_seconds = 0.3
        self.call_log: list[dict[str, Any]] = []
        self.current_tool = "defaultgripper"
        self.tool_tcp_offset = 0.0
        self.tool_body: int | None = None
        self.tool_constraint: int | None = None
        self.grasp_constraint: int | None = None
        self.current_tcp_pose = wire_pose_to_bullet(LAMPBULB_WIRE_POSE)
        self._build_scene()

    def _build_scene(self) -> None:
        p.resetSimulation(physicsClientId=self.client)
        p.setAdditionalSearchPath(pybullet_data.getDataPath(), physicsClientId=self.client)
        p.setGravity(0, 0, 0, physicsClientId=self.client)
        p.configureDebugVisualizer(
            p.COV_ENABLE_GUI,
            0,
            physicsClientId=self.client,
        )
        p.loadURDF("plane.urdf", physicsClientId=self.client)
        p.resetDebugVisualizerCamera(
            cameraDistance=1.15,
            cameraYaw=50,
            cameraPitch=-32,
            cameraTargetPosition=[0.42, 0.0, 0.3],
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
        rest = (0.0, -0.35, 0.0, -2.15, 0.0, 1.8, 0.75)
        for joint, value in zip(self.ARM_JOINTS, rest):
            p.resetJointState(self.robot, joint, value, physicsClientId=self.client)

        base_position, base_orientation = wire_pose_to_bullet(LAMPBASE_WIRE_POSE)
        bulb_position, bulb_orientation = wire_pose_to_bullet(LAMPBULB_WIRE_POSE)
        base_visual = p.createVisualShape(
            p.GEOM_CYLINDER, radius=0.055, length=0.08,
            rgbaColor=(0.25, 0.25, 0.28, 1), physicsClientId=self.client,
        )
        self.lampbase = p.createMultiBody(
            baseMass=0, baseCollisionShapeIndex=-1,
            baseVisualShapeIndex=base_visual, basePosition=base_position,
            baseOrientation=base_orientation, physicsClientId=self.client,
        )
        bulb_visual = p.createVisualShape(
            p.GEOM_SPHERE, radius=0.032, rgbaColor=(1.0, 0.82, 0.2, 1),
            physicsClientId=self.client,
        )
        bulb_collision = p.createCollisionShape(
            p.GEOM_SPHERE, radius=0.032, physicsClientId=self.client,
        )
        self.lampbulb = p.createMultiBody(
            baseMass=0.05, baseCollisionShapeIndex=bulb_collision,
            baseVisualShapeIndex=bulb_visual, basePosition=bulb_position,
            baseOrientation=bulb_orientation, physicsClientId=self.client,
        )
        self._attach_tool("defaultgripper", 0.0, 0.0)

    def close(self) -> None:
        if p.isConnected(self.client):
            p.disconnect(self.client)

    def _attach_tool(self, name: str, tcp_offset: float, mass: float) -> None:
        if self.tool_constraint is not None:
            p.removeConstraint(self.tool_constraint, physicsClientId=self.client)
        if self.tool_body is not None:
            p.removeBody(self.tool_body, physicsClientId=self.client)
        half_extents = [0.035, 0.025, max(0.012, tcp_offset / 2)]
        color = (0.35, 0.45, 0.75, 1) if name == "defaultgripper" else (0.8, 0.35, 0.15, 1)
        visual = p.createVisualShape(
            p.GEOM_BOX, halfExtents=half_extents, rgbaColor=color,
            physicsClientId=self.client,
        )
        collision = p.createCollisionShape(
            p.GEOM_BOX, halfExtents=half_extents, physicsClientId=self.client,
        )
        self.tool_body = p.createMultiBody(
            baseMass=max(0.001, mass), baseCollisionShapeIndex=collision,
            baseVisualShapeIndex=visual, physicsClientId=self.client,
        )
        self.tool_constraint = p.createConstraint(
            self.robot, self.END_EFFECTOR_LINK, self.tool_body, -1, p.JOINT_FIXED,
            [0, 0, 0], [0, 0, max(0.012, tcp_offset / 2)], [0, 0, 0],
            physicsClientId=self.client,
        )
        self.current_tool = name
        self.tool_tcp_offset = tcp_offset

    def _move_tcp(self, values: Sequence[float]) -> None:
        target_position, target_orientation = wire_pose_to_bullet(values)
        offset = p.rotateVector(target_orientation, [0, 0, self.tool_tcp_offset])
        hand_position = [target_position[index] - offset[index] for index in range(3)]
        start_joints = [
            p.getJointState(self.robot, joint, physicsClientId=self.client)[0]
            for joint in self.ARM_JOINTS
        ]
        joints = p.calculateInverseKinematics(
            self.robot, self.END_EFFECTOR_LINK, hand_position, target_orientation,
            lowerLimits=self.LOWER_LIMITS,
            upperLimits=self.UPPER_LIMITS,
            jointRanges=[
                upper - lower
                for lower, upper in zip(self.LOWER_LIMITS, self.UPPER_LIMITS)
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
                value = start + (target - start) * eased
                p.resetJointState(self.robot, joint, value, physicsClientId=self.client)
            p.performCollisionDetection(physicsClientId=self.client)
            self._sync_grasped_object()
            p.stepSimulation(physicsClientId=self.client)
            if self.gui:
                time.sleep(1.0 / self.motion_fps)
        self.current_tcp_pose = (target_position, target_orientation)
        if self.grasp_constraint is not None:
            p.resetBasePositionAndOrientation(
                self.lampbulb,
                target_position,
                target_orientation,
                physicsClientId=self.client,
            )

    def _sync_grasped_object(self) -> None:
        if self.grasp_constraint is None:
            return
        link_state = p.getLinkState(
            self.robot,
            self.END_EFFECTOR_LINK,
            computeForwardKinematics=True,
            physicsClientId=self.client,
        )
        offset = p.rotateVector(link_state[5], [0, 0, self.tool_tcp_offset])
        position = [link_state[4][index] + offset[index] for index in range(3)]
        p.resetBasePositionAndOrientation(
            self.lampbulb,
            position,
            link_state[5],
            physicsClientId=self.client,
        )

    def _scripted_drive_in(self) -> None:
        position, orientation = self.current_tcp_pose
        euler = p.getEulerFromQuaternion(orientation)
        driven_orientation = p.getQuaternionFromEuler((euler[0], euler[1], euler[2] + math.pi / 3))
        offset = p.rotateVector(driven_orientation, [0, 0, -0.02])
        target = [position[index] + offset[index] for index in range(3)]
        wire = _bullet_pose_to_wire(target, driven_orientation)
        self._move_tcp(wire)

    def _set_gripper(self, width: float) -> None:
        target = max(0.0, min(0.04, width / 2))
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
            if self.gui:
                time.sleep(1.0 / self.motion_fps)

    def dispatch(self, method: str, payload: Any) -> BackendResult:
        self.call_log.append({"method": method, "request": payload})
        if method in {"stop_task", "wait_for_task", "teach_object", "teach_object_TCP", "update_memory_environment"}:
            return BackendResult(detail=f"{method} acknowledged")
        if method == "change_tool":
            offset = float(payload["EE_T_TCP"][14])
            mass = float(payload.get("tool_mass", 0.0))
            name = "clampgripper" if offset > 0.04 else "defaultgripper"
            self._attach_tool(name, offset, mass)
            return BackendResult(detail=f"attached {name}")
        if method == "grasp":
            self._set_gripper(float(payload["width"]))
            if self.grasp_constraint is not None:
                p.removeConstraint(self.grasp_constraint, physicsClientId=self.client)
            self.grasp_constraint = p.createConstraint(
                self.robot, self.END_EFFECTOR_LINK, self.lampbulb, -1, p.JOINT_FIXED,
                [0, 0, 0], [0, 0, self.tool_tcp_offset], [0, 0, 0],
                physicsClientId=self.client,
            )
            return BackendResult(detail="closed gripper and attached lampbulb")
        if method == "move_gripper":
            if self.grasp_constraint is not None:
                p.removeConstraint(self.grasp_constraint, physicsClientId=self.client)
                self.grasp_constraint = None
                p.resetBasePositionAndOrientation(
                    self.lampbulb,
                    *self.current_tcp_pose,
                    physicsClientId=self.client,
                )
                p.resetBaseVelocity(
                    self.lampbulb,
                    linearVelocity=[0, 0, 0],
                    angularVelocity=[0, 0, 0],
                    physicsClientId=self.client,
                )
                p.changeDynamics(
                    self.lampbulb,
                    -1,
                    mass=0,
                    physicsClientId=self.client,
                )
            self._set_gripper(float(payload["width"]))
            return BackendResult(detail="opened gripper and released lampbulb")
        if method == "start_task":
            return self._start_task(payload)
        raise ValueError(f"unsupported backend method: {method}")

    def _start_task(self, payload: dict[str, Any]) -> BackendResult:
        parameters = payload["parameters"]
        names = parameters["parameters"]["skill_names"]
        if not names:
            return BackendResult(False, "task contains no skill")
        skill_name = names[0]
        context = parameters["skills"][skill_name]
        if skill_name == "cartesian_move":
            self._move_tcp(context["skill"]["p0"]["T_T_EE_g"])
            return BackendResult(detail="IK move to captured TCP pose")
        if skill_name == "load_tool":
            return BackendResult(detail="scripted tool-rack operation")
        if skill_name == "insert":
            self._move_tcp(context["skill"]["p0"]["O_T_TCP"])
            return BackendResult(detail="scripted insertion to captured base pose")
        if skill_name == "drivein":
            self._scripted_drive_in()
            return BackendResult(detail="scripted 20 mm drive with 60 degree rotation")
        return BackendResult(False, f"unsupported skill: {skill_name}")

    def snapshot(self) -> dict[str, Any]:
        tcp_position, _ = self.current_tcp_pose
        link_state = p.getLinkState(
            self.robot,
            self.END_EFFECTOR_LINK,
            computeForwardKinematics=True,
            physicsClientId=self.client,
        )
        actual_offset = p.rotateVector(link_state[5], [0, 0, self.tool_tcp_offset])
        actual_tcp = [link_state[4][index] + actual_offset[index] for index in range(3)]
        bulb_position, _ = p.getBasePositionAndOrientation(self.lampbulb, physicsClientId=self.client)
        base_position, _ = p.getBasePositionAndOrientation(self.lampbase, physicsClientId=self.client)
        return {
            "current_tool": self.current_tool,
            "tcp_position": list(tcp_position),
            "actual_tcp_position": actual_tcp,
            "tcp_tracking_error": math.dist(tcp_position, actual_tcp),
            "lampbulb_position": list(bulb_position),
            "lampbase_position": list(base_position),
            "bulb_base_distance": math.dist(bulb_position, base_position),
            "gripper_open": self.grasp_constraint is None,
            "rpc_count": len(self.call_log),
        }


def _bullet_pose_to_wire(position: Sequence[float], orientation: Sequence[float]) -> list[float]:
    rotation = p.getMatrixFromQuaternion(orientation)
    matrix = [
        [rotation[0], rotation[1], rotation[2], position[0]],
        [rotation[3], rotation[4], rotation[5], position[1]],
        [rotation[6], rotation[7], rotation[8], position[2]],
        [0.0, 0.0, 0.0, 1.0],
    ]
    return [matrix[row][column] for column in range(4) for row in range(4)]
