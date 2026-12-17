from __future__ import annotations

import asyncio
import base64
import json
import shutil
import tempfile
from pathlib import Path

from pitv_hub import qr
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
    if b._writer:
        b._writer.close()
        b._writer = None
    await asyncio.wait_for(server.wait_closed(), 2)
    got.clear()
    server2 = await asyncio.start_unix_server(handle, str(sock))  # overlay restarted
    await b.toast("again")
    await asyncio.sleep(0.1)
    assert got and got[0]["text"] == "again"
    server2.close()
    if b._writer:
        b._writer.close()
    shutil.rmtree(d, ignore_errors=True)


async def test_a_qr_code_goes_out_as_a_png_the_overlay_can_show_unchanged() -> None:
    d = Path(tempfile.mkdtemp(prefix="pitv-ov-", dir="/tmp"))
    sock = d / "overlay.sock"
    got: list[dict[str, object]] = []

    async def handle(reader: asyncio.StreamReader, _w: asyncio.StreamWriter) -> None:
        while line := await reader.readline():
            got.append(json.loads(line))

    server = await asyncio.start_unix_server(handle, str(sock))
    b = OverlaySocketBackend(sock)
    matrix = qr.encode("http://pitv.local:8765/")
    await b.qr(qr.to_rows(matrix), "http://pitv.local:8765/", 60)
    await asyncio.sleep(0.1)
    [msg] = got
    assert msg["t"] == "qr" and msg["caption"] == "http://pitv.local:8765/" and msg["seconds"] == 60
    assert base64.b64decode(str(msg["png"]), validate=True) == qr.to_png(matrix)
    assert "rows" not in msg
    server.close()
    if b._writer:
        b._writer.close()
    shutil.rmtree(d, ignore_errors=True)


async def test_a_pairing_lockout_clears_the_code_before_showing_the_message() -> None:
    d = Path(tempfile.mkdtemp(prefix="pitv-ov-", dir="/tmp"))
    sock = d / "overlay.sock"
    b = OverlaySocketBackend(sock)
    got: list[dict[str, object]] = []

    async def handle(reader: asyncio.StreamReader, _w: asyncio.StreamWriter) -> None:
        while line := await reader.readline():
            got.append(json.loads(line))

    server = await asyncio.start_unix_server(handle, str(sock))
    await b.pairing_code("123456", 120)
    await b.pairing_locked(60)
    await asyncio.sleep(0.1)
    assert got == [
        {"t": "pairing_code", "code": "123456", "seconds": 120},
        {"t": "clear"},  # stops the code's countdown on the TV
        {"t": "toast", "text": "Pairing locked for 60 s", "level": "warn", "ms": 5000},
    ]
    server.close()
    if b._writer:
        b._writer.close()
    shutil.rmtree(d, ignore_errors=True)

