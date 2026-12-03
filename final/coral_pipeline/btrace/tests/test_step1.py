from __future__ import annotations

from typing import Any, List

from btrace.step1_tick_capture import EnhancedExecutionLogger


class _FakeAction:
    def __init__(self, name: str, status: str) -> None:
        self.name = name
        self.status = status
        self.children: List[Any] = []


class _FakeSequence:
    def __init__(
        self,
        name: str,
        status: str,
        children: List[str],
        failed_child_name: str | None,
    ) -> None:
        self.name = name
        self.status = status
        self.children = [_FakeAction(child_name, "RUNNING") for child_name in children]
        self.failed_child_name = failed_child_name


def test_execution_logger_records_events() -> None:
    shared: dict[str, Any] = {}
    logger = EnhancedExecutionLogger(shared_blackboard=shared)
    root = _FakeSequence(
        "agent_root",
        "RUNNING",
        ["A", "B"],
        failed_child_name=None,
    )
    logger.start_tick(1)
    logger.visit_node(root)
    logger.end_tick()

    records = logger.get_tick_records()
    assert len(records) == 1
    assert records[0].tick == 1
    assert any(e.node_name == "agent_root" for e in records[0].node_events)
