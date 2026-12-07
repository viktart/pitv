from __future__ import annotations

import asyncio
import contextlib
import json
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn
from websockets.asyncio.client import ClientConnection, connect

from pitv_hub.api.http import create_app
from pitv_hub.app import HubContext, build_context
from pitv_hub.backends.fake import FakeOverlay
from pitv_hub.clock import ManualClock


@pytest.fixture
def clock() -> ManualClock:
    return ManualClock()


@pytest.fixture
def dirs(tmp_path: Path) -> tuple[Path, Path]:
    return tmp_path / "config", tmp_path / "state"


@pytest.fixture
def hub(dirs: tuple[Path, Path], clock: ManualClock) -> HubContext:
    cfg, state = dirs
    return build_context(config_dir=cfg, state_dir=state, fake=True, clock=clock)


@dataclass
class Live:
    hub: HubContext
    port: int

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    @property
    def ws_url(self) -> str:
        return f"ws://127.0.0.1:{self.port}/api/v1/ws"

    @property
    def overlay(self) -> FakeOverlay:
        assert isinstance(self.hub.backends.overlay, FakeOverlay)
        return self.hub.backends.overlay

    def client(self, token: str | None = None) -> httpx.AsyncClient:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        return httpx.AsyncClient(base_url=self.base, headers=headers, timeout=5)

    async def pair(self, name: str = "Test iPhone", platform: str = "ios") -> tuple[str, str]:
        """Run the real pairing flow; returns (device_id, token)."""
        async with self.client() as c:
            r = await c.post("/api/v1/pair/start", json={"device_name": name, "platform": platform})
            assert r.status_code == 200, r.text
            assert self.overlay.pairing is not None
            code = self.overlay.pairing[0]
            r2 = await c.post("/api/v1/pair/confirm", json={"pairing_id": r.json()["pairing_id"], "code": code})
            assert r2.status_code == 200, r2.text
            body = r2.json()
            return body["device_id"], body["token"]

    def connect(self, token: str | None) -> Any:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        return connect(self.ws_url, additional_headers=headers, open_timeout=5)


@pytest.fixture
async def live(hub: HubContext) -> AsyncIterator[Live]:
    config = uvicorn.Config(
        create_app(hub, "lan"),
        host="127.0.0.1",
        port=0,
        log_config=None,
        ws_ping_interval=None,
        ws_ping_timeout=None,
        lifespan="off",
    )
    server = uvicorn.Server(config)
    server.capture_signals = contextlib.nullcontext  # type: ignore[method-assign,assignment]
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.01)
    port = server.servers[0].sockets[0].getsockname()[1]
    try:
        yield Live(hub, port)
    finally:
        server.should_exit = True
        await task


class WsHelper:
    """Small helper around a websockets connection: send cmds, wait for acks and events."""

    def __init__(self, ws: ClientConnection) -> None:
        self.ws = ws
        self._next = 1
        self.events: list[dict[str, Any]] = []

    async def recv(self, timeout: float = 3.0) -> dict[str, Any]:
        raw = await asyncio.wait_for(self.ws.recv(), timeout)
        msg: dict[str, Any] = json.loads(raw)
        return msg

    async def hello(self) -> dict[str, Any]:
        msg = await self.recv()
        assert msg["t"] == "hello"
        return msg

    async def cmd(self, name: str, args: dict[str, Any] | None = None, timeout: float = 3.0) -> dict[str, Any]:
        cid = self._next
        self._next += 1
        await self.ws.send(json.dumps({"t": "cmd", "id": cid, "cmd": name, "args": args or {}}))
        while True:
            msg = await self.recv(timeout)
            if msg["t"] == "ack" and msg["id"] == cid:
                return msg
            self.events.append(msg)

    async def wait_event(self, name: str, timeout: float = 3.0) -> dict[str, Any]:
        for i, e in enumerate(self.events):
            if e.get("evt") == name:
                return self.events.pop(i)
        while True:
            msg = await self.recv(timeout)
            if msg.get("t") == "evt" and msg["evt"] == name:
                return msg
            self.events.append(msg)


@pytest.fixture
def ws_helper() -> Callable[[ClientConnection], WsHelper]:
    return WsHelper
