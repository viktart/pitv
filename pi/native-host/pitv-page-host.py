#!/usr/bin/env python3
"""Native messaging host of the page-video bridge (E13-S11, ADR-023): a relay between the Brave extension and the hub.

stdin/stdout carry Chrome native messages (4-byte native-endian length + UTF-8 JSON) to and from the extension; each becomes one
text frame on ``/api/v1/bridge/page`` over the hub's admin Unix socket, and back. The messages are not looked into. The admin token
is read here and never reaches the extension. Nothing is logged but what happened: no URL, no title, no token.

It exits when the browser closes stdin. It runs with the hub's Python environment (the installer writes a wrapper).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import struct
import sys
from typing import BinaryIO

from websockets.asyncio.client import ClientConnection, unix_connect
from websockets.exceptions import ConnectionClosed, WebSocketException

from pitv_hub import paths

MAX_MESSAGE = 64 * 1024
BACKOFF_S = (0.5, 1.0, 2.0)  # the hub is back within seconds after a restart
REPLACED_WAIT_S = 10.0  # another browser's host took over: do not fight it
CLOSE_REPLACED = 4409


def log(text: str) -> None:
    # A Brave that the hub opened writes to a pipe of that hub, which a hub restart breaks: a line nobody reads is dropped.
    with contextlib.suppress(OSError):
        os.write(2, f"pitv-page-host: {text}\n".encode())  # unbuffered: nothing is left to fail again at exit


def write_message(stream: BinaryIO, text: str) -> None:
    data = text.encode("utf-8")
    stream.write(struct.pack("=I", len(data)) + data)
    stream.flush()


class Relay:
    def __init__(self) -> None:
        self.ws: ClientConnection | None = None
        # What a hub that restarted has to be told again: the greeting and the video.
        self.latest: dict[str, str] = {}

    async def from_browser(self, reader: asyncio.StreamReader) -> None:
        """Returns when the browser closes the pipe."""
        with contextlib.suppress(asyncio.IncompleteReadError, ConnectionError):
            while True:
                (length,) = struct.unpack("=I", await reader.readexactly(4))
                if length > MAX_MESSAGE:
                    log(f"dropped a message of {length} bytes")
                    while length > 0:
                        length -= len(await reader.readexactly(min(length, MAX_MESSAGE)))
                    continue
                try:
                    text = (await reader.readexactly(length)).decode("utf-8")
                    kind = json.loads(text).get("t")
                except (UnicodeDecodeError, ValueError, AttributeError):
                    log("dropped a message that is not a JSON object")
                    continue
                if kind in ("hello", "page_state"):
                    self.latest[kind] = text
                if self.ws is not None:
                    with contextlib.suppress(ConnectionClosed):
                        await self.ws.send(text)

    async def to_hub(self) -> None:
        """Connect, pass on what the hub says, and connect again whenever the link drops. Runs until cancelled."""
        attempt = 0
        while True:
            wait = BACKOFF_S[min(attempt, len(BACKOFF_S) - 1)]
            try:
                token = paths.admin_token_file().read_text(encoding="utf-8").strip()
                async with unix_connect(
                    str(paths.admin_socket()),
                    "ws://pitv-hub/api/v1/bridge/page",
                    additional_headers={"Authorization": f"Bearer {token}"},
                    max_size=MAX_MESSAGE,
                ) as ws:
                    for kind in ("hello", "page_state"):
                        if kind in self.latest:
                            await ws.send(self.latest[kind])
                    self.ws, attempt = ws, 0
                    log("connected to the hub")
                    try:
                        async for message in ws:
                            if isinstance(message, str):
                                write_message(sys.stdout.buffer, message)
                    finally:
                        self.ws = None
                    if ws.close_code == CLOSE_REPLACED:
                        wait = REPLACED_WAIT_S
                log("the hub closed the link")
            # Any failure is tried again: a hub on its way down or up can also hang up in the middle of the handshake.
            except (OSError, WebSocketException, EOFError, TimeoutError) as exc:
                if attempt == 0:
                    log(f"hub not reachable ({type(exc).__name__})")
            attempt += 1
            await asyncio.sleep(wait)


async def run() -> int:
    loop = asyncio.get_running_loop()
    reader = asyncio.StreamReader()
    await loop.connect_read_pipe(lambda: asyncio.StreamReaderProtocol(reader), sys.stdin.buffer)
    relay = Relay()
    hub = asyncio.create_task(relay.to_hub())
    try:
        await relay.from_browser(reader)
    finally:
        hub.cancel()
        with contextlib.suppress(asyncio.CancelledError, BrokenPipeError):
            await hub
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run()))
