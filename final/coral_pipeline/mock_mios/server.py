"""Minimal WebSocket server for exercising KIOS's MIOS client plumbing."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping
from typing import Any

from websockets.asyncio.server import Server, ServerConnection, serve

HOST = "127.0.0.1"
PORT = 12000
ENDPOINT = "/mios/core"
CONNECTIVITY_METHOD = "test_connection"
SUPPORTED_METHODS = (
    "stop_task",
    "start_task",
    "wait_for_task",
    "grasp",
    "move_gripper",
    "teach_object",
    "teach_object_TCP",
    "update_memory_environment",
    "change_tool",
)


def _success(method: str) -> dict[str, Any]:
    result: dict[str, Any] = {"result": True, "error": None}
    if method == "start_task":
        result["task_uuid"] = "mock-task-0001"
    return {"result": result}


def _failure(message: str) -> dict[str, Any]:
    return {"result": {"result": False, "error": message}}


class MockMiosServer:
    """Stateless request handler matching KIOS's current MIOS wire envelope."""

    async def handle(self, websocket: ServerConnection) -> None:
        path = websocket.request.path
        async for message in websocket:
            try:
                request = json.loads(message)
            except (json.JSONDecodeError, TypeError):
                await websocket.send(json.dumps(_failure("request is not valid JSON")))
                continue

            print(
                json.dumps({"path": path, "request": request}, sort_keys=True),
                flush=True,
            )

            if path != ENDPOINT:
                response = _failure(f"unsupported endpoint: {path}")
            elif not isinstance(request, Mapping):
                response = _failure("request must be a JSON object")
            else:
                method = request.get("method")
                if method == CONNECTIVITY_METHOD or method in SUPPORTED_METHODS:
                    response = _success(str(method))
                else:
                    response = _failure(f"unsupported method: {method}")

            await websocket.send(json.dumps(response))

    async def start(self, host: str = HOST, port: int = PORT) -> Server:
        """Start serving; the caller owns closing the returned server."""
        return await serve(self.handle, host, port)

    async def run_forever(self, host: str = HOST, port: int = PORT) -> None:
        async with serve(self.handle, host, port):
            print(f"Mock MIOS listening at ws://{host}:{port}{ENDPOINT}", flush=True)
            await asyncio.Future()


def main() -> None:
    try:
        asyncio.run(MockMiosServer().run_forever())
    except KeyboardInterrupt:
        pass
