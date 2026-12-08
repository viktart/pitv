from __future__ import annotations

import asyncio
import json
import shutil
import tempfile
from pathlib import Path

from pitv_hub.backends.overlay import OverlaySocketBackend


async def test_sends_json_lines_and_reconnects_and_is_quiet_when_absent() -> None:
    d = Path(tempfile.mkdtemp(prefix="pitv-ov-", dir="/tmp"))
    sock = d / "overlay.sock"
    b = OverlaySocketBackend(sock)
    await b.toast("nobody home")  # no server: must not raise
    got: list[dict[str, object]] = []

    async def handle(reader: asyncio.StreamReader, _w: asyncio.StreamWriter) -> None:
        while line := await reader.readline():
            got.append(json.loads(line))

    server = await asyncio.start_unix_server(handle, str(sock))
    await b.toast("Received from Phone", "info", 2500)
    await b.volume(40, False)
    await b.loading("Loading…")
    await b.pairing_code("123456", 120)
    await b.clear()
    await asyncio.sleep(0.1)
    assert got == [
        {"t": "toast", "text": "Received from Phone", "level": "info", "ms": 2500},
        {"t": "volume", "pct": 40, "muted": False},
        {"t": "loading", "text": "Loading…"},
        {"t": "pairing_code", "code": "123456", "seconds": 120},
        {"t": "clear"},
    ]
    server.close()
    if b._writer:  # noqa: SLF001
        b._writer.close()  # noqa: SLF001
        b._writer = None  # noqa: SLF001
    await asyncio.wait_for(server.wait_closed(), 2)
    got.clear()
    server2 = await asyncio.start_unix_server(handle, str(sock))  # overlay restarted
    await b.toast("again")
    await asyncio.sleep(0.1)
    assert got and got[0]["text"] == "again"
    server2.close()
    if b._writer:  # noqa: SLF001
        b._writer.close()  # noqa: SLF001
    shutil.rmtree(d, ignore_errors=True)
