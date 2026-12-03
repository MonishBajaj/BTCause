"""Opt-in MIOS WebSocket server backed by the small PyBullet lamp scene."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping
from typing import Any

from websockets.asyncio.server import Server, ServerConnection, serve

from .pybullet_backend import PyBulletBackend
from .server import CONNECTIVITY_METHOD, ENDPOINT, HOST, PORT, SUPPORTED_METHODS


def _response(success: bool, detail: str, *, task_uuid: str | None = None) -> dict[str, Any]:
    result: dict[str, Any] = {
        "result": success,
        "error": None if success else detail,
        "backend_detail": detail,
    }
    if task_uuid is not None:
        result["task_uuid"] = task_uuid
    return {"result": result}


class PyBulletMiosServer:
    def __init__(self, *, gui: bool = False) -> None:
        self.backend = PyBulletBackend(gui=gui)

    async def handle(self, websocket: ServerConnection) -> None:
        path = websocket.request.path
        async for message in websocket:
            try:
                request = json.loads(message)
                print(json.dumps({"path": path, "request": request}, sort_keys=True), flush=True)
                if path != ENDPOINT:
                    response = _response(False, f"unsupported endpoint: {path}")
                elif not isinstance(request, Mapping):
                    response = _response(False, "request must be a JSON object")
                else:
                    method = request.get("method")
                    payload = request.get("request")
                    if method == CONNECTIVITY_METHOD:
                        response = _response(True, "PyBullet backend connected")
                    elif method not in SUPPORTED_METHODS:
                        response = _response(False, f"unsupported method: {method}")
                    else:
                        outcome = self.backend.dispatch(str(method), payload)
                        response = _response(
                            outcome.meaningful,
                            outcome.detail,
                            task_uuid="pybullet-task-0001" if method == "start_task" else None,
                        )
                        print(
                            json.dumps(
                                {
                                    "backend_outcome": outcome.detail,
                                    "backend_snapshot": self.backend.snapshot(),
                                },
                                sort_keys=True,
                            ),
                            flush=True,
                        )
            except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
                response = _response(False, str(error))
            await websocket.send(json.dumps(response))

    async def start(self, host: str = HOST, port: int = PORT) -> Server:
        return await serve(self.handle, host, port)

    async def run_forever(self, host: str = HOST, port: int = PORT) -> None:
        try:
            async with serve(self.handle, host, port):
                print(f"PyBullet MIOS listening at ws://{host}:{port}{ENDPOINT}", flush=True)
                await asyncio.Future()
        finally:
            self.backend.close()
