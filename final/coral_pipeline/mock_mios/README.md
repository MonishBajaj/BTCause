# Mock MIOS server

This is an opt-in, simulator-free protocol stub. Nothing outside this directory
imports or starts it.

## Protocol extracted from KIOS

The current client is
`kios-main/kios_bt_planning/kios_utils/ws_client.py`.

- `call_method` (lines 131-166) creates
  `{"method": <name>, "request": <payload-or-null>}`.
- `send` (lines 15-43) JSON-encodes that object, opens a WebSocket at
  `ws://<host>:<port>/mios/core`, sends one text message, receives one text
  message, JSON-decodes it, and closes the connection.
- `RobotInterface.test_connection` in
  `kios-main/kios_bt_planning/kios_robot/robot_interface.py` (lines 58-63)
  calls `test_connection` with a null payload and reads
  `response["result"]`.
- `MiosInterfaceResponse.from_json` in
  `kios-main/kios_bt_planning/kios_robot/data_types.py` (lines 151-173)
  treats nested key `result` as the success boolean and nested key `error` as
  the error message.

The resulting success exchange is:

```json
{"method": "test_connection", "request": null}
{"result": {"result": true, "error": null}}
```

The server accepts the required nine operational methods plus the separate
`test_connection` connectivity probe. `start_task` also returns a canned
`task_uuid`, because KIOS passes that value to `wait_for_task`.

## MongoDB decision

No MongoDB stub is needed for this connectivity slice.
`RobotInterface.initialize()` constructs `RobotProprioceptor`, which constructs
a lazy `pymongo.MongoClient`, but neither `test_connection`, `call_method`, nor
the nine supported calls performs a database operation. Database access starts
only in separate scene/object and parameter methods.

## Run

From the repository root:

```bash
python3 coral_pipeline/mock_mios/run_mock_mios.py
```

The process listens only on `127.0.0.1:12000` and prints every received request
as one JSON log line. Stop it with Ctrl-C.
