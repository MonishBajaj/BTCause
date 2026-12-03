"""
Stage 1 — HeRoSwarm/UGV leaf actions, ROS2 (rclpy) port, no fault yet.

Ported from the original ROS1 (rospy) version after confirming the
actual robot's real interface directly:
    - Topic: /cmd_vel (flat, no per-robot namespace — confirmed via
      `ros2 topic list` + `ros2 topic info /cmd_vel` on the machine,
      NOT the heroswarmv2 wiki's /<HOSTNAME>/cmd_vel convention)
    - Message type: geometry_msgs/msg/Twist (plain Twist, not TwistStamped)

WHAT CHANGED FROM THE ROS1 VERSION, AND WHY:
    - rospy.init_node()      -> rclpy.init() + rclpy.create_node()
    - rospy.Publisher(...)   -> node.create_publisher(...)
    - rospy.Rate + is_shutdown() loop -> time.sleep() + rclpy.ok()
    - Leaves are publish-only: no spin_once inside Behaviour.update().
      A full executor/spin thread is only needed if you later subscribe
      (e.g. /position). Optional non-blocking spin_once belongs in the
      outer tick loop, not in every RUNNING update.

WHAT YOU STILL NEED TO FILL IN before this runs on hardware:
    - TOPIC_NAME below: confirmed as "/cmd_vel". If a namespace is
      needed later, change it here in one place.
    - Speed/duration constants are placeholders — tune against the
      actual robot and table.
"""

from __future__ import annotations

import time
from typing import Any, Dict, Optional

import py_trees
import rclpy
from geometry_msgs.msg import Twist

TOPIC_NAME = "/cmd_vel"  # confirmed flat, no per-robot namespace

# --- Tuning placeholders: confirm/adjust against your actual robot and table ---
LINEAR_SPEED = 0.15  # m/s, placeholder
ANGULAR_SPEED = 0.6  # rad/s, placeholder
STRAIGHT_DURATION = 2.0  # seconds, placeholder — how long "move straight" runs
TURN_DURATION = 2.6  # seconds, placeholder — tune this to make a ~90 deg turn

# Must match contracts.py instance provides keys (string literals keep Stage 1
# free of a btrace import on the robot).
EFFECT_LEG1_DONE = "leg1_done"
EFFECT_AFTER_FIRST_TURN = "after_first_turn"
EFFECT_AFTER_SECOND_TURN = "after_second_turn"
EFFECT_LEG2_DONE = "leg2_done"


class HeroCmdVelAction(py_trees.behaviour.Behaviour):
    """
    ROS2 timed cmd_vel publish action. Same external behavior as the
    ROS1 version — publish a fixed Twist for a fixed duration, then
    stop — built on rclpy's publisher API.

    On SUCCESS, optionally writes ``effect_key=True`` into ``shared_state``
    so tick-capture / BTCause see declared contract effects realized. That
    write does not change motor control.
    """

    def __init__(
        self,
        name,
        linear_x,
        angular_z,
        duration,
        *,
        shared_state: Optional[Dict[str, Any]] = None,
        effect_key: Optional[str] = None,
    ):
        super().__init__(name)
        self.linear_x = linear_x
        self.angular_z = angular_z
        self.duration = duration
        self.shared_state = shared_state
        self.effect_key = effect_key
        self.node = None
        self.pub = None
        self.start_time = None

    def setup(self, **kwargs):
        # Shared rclpy Node via setup_with_descendants(node=...).
        # Offline tests may omit node and inject a mock ``pub`` instead.
        self.node = kwargs.get("node")
        if self.node is None:
            return True
        self.pub = self.node.create_publisher(Twist, TOPIC_NAME, 10)
        time.sleep(0.5)  # give the publisher a moment to register
        return True

    def initialise(self):
        self.start_time = time.time()

    def update(self):
        elapsed = time.time() - self.start_time
        if elapsed >= self.duration:
            self._stop()
            self._commit_effect()
            return py_trees.common.Status.SUCCESS

        twist = Twist()
        twist.linear.x = self.linear_x
        twist.angular.z = self.angular_z
        self.pub.publish(twist)
        # No spin_once here: publish-only leaves need no callback
        # servicing, and spinning inside every py_trees update would
        # nest poorly if a subscriber callback ever re-entered the tree.
        return py_trees.common.Status.RUNNING

    def _commit_effect(self) -> None:
        if self.shared_state is not None and self.effect_key:
            self.shared_state[self.effect_key] = True

    def _stop(self):
        if self.pub is not None:
            self.pub.publish(Twist())  # zero velocity — stop cleanly

    def terminate(self, new_status):
        self._stop()


def make_move_straight(
    name="move_straight",
    shared_state: Optional[Dict[str, Any]] = None,
    effect_key: Optional[str] = None,
):
    return HeroCmdVelAction(
        name,
        linear_x=LINEAR_SPEED,
        angular_z=0.0,
        duration=STRAIGHT_DURATION,
        shared_state=shared_state,
        effect_key=effect_key,
    )


def make_turn_right(
    name="turn_right",
    shared_state: Optional[Dict[str, Any]] = None,
    effect_key: Optional[str] = None,
):
    # negative angular.z = clockwise = "right" under the standard ROS
    # REP-103 convention (positive z-axis rotation is counter-clockwise)
    return HeroCmdVelAction(
        name,
        linear_x=0.0,
        angular_z=-ANGULAR_SPEED,
        duration=TURN_DURATION,
        shared_state=shared_state,
        effect_key=effect_key,
    )


def build_tree(shared_state: Optional[Dict[str, Any]] = None):
    """
    The full Stage-0-locked sequence: straight, right, right, straight.
    No fault node yet — Stage 1 confirms this clean sequence runs.

    If ``shared_state`` is provided (or created when omitted for capture),
    each leaf writes its declared contract effect key on SUCCESS.
    """
    if shared_state is None:
        shared_state = {}
    root = py_trees.composites.Sequence(name="hero_demo_sequence", memory=True)
    root.add_children(
        [
            make_move_straight(
                "move_straight_1", shared_state, EFFECT_LEG1_DONE
            ),
            make_turn_right(
                "turn_right_1", shared_state, EFFECT_AFTER_FIRST_TURN
            ),
            make_turn_right(
                "turn_right_2", shared_state, EFFECT_AFTER_SECOND_TURN
            ),
            make_move_straight(
                "move_straight_2", shared_state, EFFECT_LEG2_DONE
            ),
        ]
    )
    return root


def main():
    rclpy.init()
    node = rclpy.create_node("btcause_hero_demo")

    shared_state: Dict[str, Any] = {}
    tree = build_tree(shared_state)
    tree.setup_with_descendants(node=node)

    print(f"Running clean (no-fault) sequence, topic: {TOPIC_NAME}")
    while rclpy.ok():
        tree.tick_once()
        status = tree.status
        print(f"  tick -> {status}")
        if status in (
            py_trees.common.Status.SUCCESS,
            py_trees.common.Status.FAILURE,
        ):
            break
        time.sleep(0.1)  # 10 Hz, matches the original tick rate

    print(f"Sequence finished with status: {tree.status}")
    print(f"shared_state after run: {shared_state}")
    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
