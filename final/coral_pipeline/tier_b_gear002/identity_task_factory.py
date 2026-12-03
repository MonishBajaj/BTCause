"""Preserve KIOS action bindings in the MIOS requests that need them."""

from __future__ import annotations

from typing import Any

from kios_robot.data_types import MiosCall, MiosSkill
from kios_robot.mios_task_factory import MiosTaskFactory


class IdentityAwareMiosTaskFactory(MiosTaskFactory):
    """Add identity fields without changing the stock KIOS implementation."""

    def generate_insert_skill(self, parsed_action: dict[str, Any]) -> list[Any]:
        """Honor the action's container instead of the stock demo lookup table."""
        insertable = parsed_action["args"][2]
        container = parsed_action["args"][3]
        if not insertable or not container:
            raise ValueError("insert requires insertable and container identities")
        self.task_scene.get_object(container)
        return [
            self.generate_insert_mp(insertable, container),
            self.generate_teach_O_T_TCP_call(insertable),
            self.generate_update_mios_memory_environment_call(),
            self.generate_update_object_from_mios_call(insertable),
            self.generate_gripper_release_mp(width=0.08),
            self.generate_move_above_mp(container),
        ]

    def generate_update_tool_call(self, tool_name: str | None = None) -> MiosCall:
        call = super().generate_update_tool_call(tool_name)
        call.method_payload["tool"] = tool_name
        return call

    def generate_tasks(self, action: Any, shared_data: Any = None) -> list[Any]:
        parsed = self.parse_action(action)
        tasks = super().generate_tasks(action=action, shared_data=shared_data)
        self._add_identity(parsed, tasks)
        return tasks

    @staticmethod
    def _skill_objects(task: MiosSkill) -> dict[str, Any]:
        skill = task.skill_parameters.setdefault("skill", {})
        return skill.setdefault("objects", {})

    def _add_identity(
        self, parsed_action: dict[str, Any], tasks: list[Any]
    ) -> None:
        name = parsed_action["name"]
        args = parsed_action["args"]

        if name == "pick_up":
            object_name = args[2]
            for task in tasks:
                if isinstance(task, MiosCall) and task.method_name == "grasp":
                    task.method_payload["object"] = object_name

        if name == "insert":
            insertable, container = args[2], args[3]
            for task in tasks:
                if isinstance(task, MiosSkill) and task.skill_name == "insert":
                    self._skill_objects(task).update(
                        {"Insertable": insertable, "Container": container}
                    )

        if name == "screw":
            drivable, container = args[2], args[3]
            for task in tasks:
                if not isinstance(task, MiosSkill):
                    continue
                if task.skill_name == "insert":
                    self._skill_objects(task).update(
                        {"Insertable": drivable, "Container": container}
                    )
                elif task.skill_name == "drivein":
                    self._skill_objects(task).update(
                        {"Drivable": drivable, "Container": container}
                    )

