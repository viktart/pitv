"""The page-video native host (E13-S11): frames from the extension reach the hub's socket and back, across a hub restart."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import struct
import sys
import tempfile
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest
from websockets.asyncio.server import ServerConnection, unix_serve

HOST = Path(__file__).resolve().parents[2] / "pi" / "native-host" / "pitv-page-host.py"
TOKEN = "admin-token-for-the-test"


class Hub:
    def __init__(self, socket: str) -> None:
        self.socket = socket
        self.received: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self.connections: list[ServerConnection] = []
        self.headers: list[str] = []
        self.server: Any = None

    async def start(self) -> None:
        Path(self.socket).unlink(missing_ok=True)
        self.server = await unix_serve(self._handle, self.socket)

    async def stop(self) -> None:
        self.server.close()
        await self.server.wait_closed()

    async def _handle(self, ws: ServerConnection) -> None:
        assert ws.request is not None
        self.headers.append(ws.request.headers["Authorization"])
        self.connections.append(ws)
        async for message in ws:
            await self.received.put(json.loads(message))


@pytest.fixture
async def setup() -> AsyncIterator[tuple[Hub, asyncio.subprocess.Process]]:
    work = Path(tempfile.mkdtemp(prefix="pitv-host-", dir="/tmp"))  # short: a Unix socket path has a small limit
    (work / "state").mkdir()
    (work / "state" / "admin.token").write_text(TOKEN)
    hub = Hub(str(work / "hub.sock"))
    await hub.start()
    env = {**os.environ, "PITV_RUNTIME_DIR": str(work), "PITV_STATE_DIR": str(work / "state")}
    proc = await asyncio.create_subprocess_exec(
        sys.executable, str(HOST), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE, env=env
    )
    try:
        yield hub, proc
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
        await hub.stop()
        shutil.rmtree(work, ignore_errors=True)


def frame(obj: Any) -> bytes:
    data = (obj if isinstance(obj, str) else json.dumps(obj)).encode()
    return struct.pack("=I", len(data)) + data


async def native(proc: asyncio.subprocess.Process) -> dict[str, Any]:
    assert proc.stdout is not None
    (length,) = struct.unpack("=I", await asyncio.wait_for(proc.stdout.readexactly(4), 5))
    result: dict[str, Any] = json.loads(await proc.stdout.readexactly(length))
    return result


async def test_relays_both_ways_reconnects_and_exits_with_the_browser(setup: tuple[Hub, asyncio.subprocess.Process]) -> None:
    hub, proc = setup
    assert proc.stdin is not None and proc.stderr is not None
    hello = {"t": "hello", "ext_version": "0.2.0", "browser": "Brave/159"}
    state = {"t": "page_state", "state": {"top_url": "https://films.example.com/secret-path"}}
    proc.stdin.write(frame(hello))
    assert await asyncio.wait_for(hub.received.get(), 5) == hello
    assert hub.headers == [f"Bearer {TOKEN}"]
    proc.stdin.write(frame("not json") + frame("x" * 70_000) + frame(state))  # junk and an oversized message are dropped
    assert await asyncio.wait_for(hub.received.get(), 5) == state

    command = {"t": "page_cmd", "id": 1, "op": "pause", "value": None}
    await hub.connections[-1].send(json.dumps(command))
    assert await native(proc) == command

    await hub.stop()  # the hub restarts: it must learn the greeting and the video again
    await asyncio.sleep(0.2)
    await hub.start()
    assert await asyncio.wait_for(hub.received.get(), 8) == hello
    assert await asyncio.wait_for(hub.received.get(), 5) == state

    proc.stdin.close()  # the browser quit
    assert await asyncio.wait_for(proc.wait(), 5) == 0
    logged = (await proc.stderr.read()).decode()
    assert "secret-path" not in logged and TOKEN not in logged and "Traceback" not in logged


async def test_a_hub_that_hangs_up_mid_handshake_is_tried_again(setup: tuple[Hub, asyncio.subprocess.Process]) -> None:
    # Seen on the Pi 2026-12-23: after a hub restart the host stayed up but never connected again until Brave was restarted.
    hub, proc = setup
    assert proc.stdin is not None
    hello = {"t": "hello", "ext_version": "0.3.0", "browser": "Brave/159"}
    proc.stdin.write(frame(hello))
    assert await asyncio.wait_for(hub.received.get(), 5) == hello
    await hub.stop()

    hung_up = asyncio.Event()

    async def hang_up(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        await reader.read(64)  # a hub on its way down accepts, then closes without answering
        writer.close()
        hung_up.set()

    Path(hub.socket).unlink(missing_ok=True)
    half = await asyncio.start_unix_server(hang_up, hub.socket)
    await asyncio.wait_for(hung_up.wait(), 8)
    half.close()
    await half.wait_closed()
    await hub.start()
    assert await asyncio.wait_for(hub.received.get(), 8) == hello


async def test_a_log_nobody_reads_any_more_does_not_stop_the_reconnecting(setup: tuple[Hub, asyncio.subprocess.Process]) -> None:
    # Seen on the Pi 2026-12-23: Brave opened by the hub writes its log to a pipe of that hub. A hub restart breaks the pipe,
    # the host's next line raised inside the retry loop, and it never connected again until Brave was restarted.
    hub, proc = setup
    assert proc.stdin is not None and proc.stderr is not None
    hello = {"t": "hello", "ext_version": "0.3.0", "browser": "Brave/159"}
    proc.stdin.write(frame(hello))
    assert await asyncio.wait_for(hub.received.get(), 5) == hello
    proc.stderr._transport.close()  # type: ignore[attr-defined]  # the reading end goes away
    await hub.stop()
    await asyncio.sleep(1.5)  # long enough to fail an attempt and log it
    await hub.start()
    assert await asyncio.wait_for(hub.received.get(), 8) == hello
    proc.stdin.close()
    assert await asyncio.wait_for(proc.wait(), 5) == 0
