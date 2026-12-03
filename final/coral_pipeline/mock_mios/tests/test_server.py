from __future__ import annotations

import asyncio
import json

from websockets.asyncio.client import connect

from coral_pipeline.mock_mios.server import (
    CONNECTIVITY_METHOD,
    ENDPOINT,
    SUPPORTED_METHODS,
    MockMiosServer,
)


async def _exchange(uri: str, method: str, payload: object = None) -> dict:
    async with connect(uri) as websocket:
        await websocket.send(json.dumps({"method": method, "request": payload}))
        return json.loads(await websocket.recv())


def test_all_supported_methods_return_well_formed_success() -> None:
    async def scenario() -> None:
        server = await MockMiosServer().start(port=0)
        try:
            port = server.sockets[0].getsockname()[1]
            uri = f"ws://127.0.0.1:{port}{ENDPOINT}"
            for method in (CONNECTIVITY_METHOD, *SUPPORTED_METHODS):
                response = await _exchange(uri, method, {"sample": True})
                assert response["result"]["result"] is True
                assert response["result"]["error"] is None
                if method == "start_task":
                    assert response["result"]["task_uuid"] == "mock-task-0001"
        finally:
            server.close()
            await server.wait_closed()

    asyncio.run(scenario())


def test_unknown_method_returns_well_formed_failure() -> None:
    async def scenario() -> None:
        server = await MockMiosServer().start(port=0)
        try:
            port = server.sockets[0].getsockname()[1]
            uri = f"ws://127.0.0.1:{port}{ENDPOINT}"
            response = await _exchange(uri, "not_a_mios_method")
            assert response == {
                "result": {
                    "result": False,
                    "error": "unsupported method: not_a_mios_method",
                }
            }
        finally:
            server.close()
            await server.wait_closed()

    asyncio.run(scenario())
