#!/usr/bin/env python3
"""Play the part of the browser extension against a fake hub (E13-S11): a page video that advances, obeys operations and has
subtitle, audio and quality menus, so phones and contract tests need no Brave.

    hub/.venv/bin/python tools/fake-page-video.py [--minimal] [--series] [--blocked] [--duration S] [--no-front]

It finds the hub's admin socket and token the way pitvctl does (PITV_RUNTIME_DIR, PITV_STATE_DIR), and asks the hub to launch the
browser so that the page video is "now playing". Ctrl-C or --duration ends it: the hub then goes back to mpv.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import signal
import sys
from pathlib import Path
from typing import Any

import httpx
from websockets.asyncio.client import ClientConnection, unix_connect

from pitv_hub import paths

FIXTURE = Path(__file__).resolve().parents[1] / "protocol" / "fixtures" / "bridge" / "bridge_page_state.json"


class FakeVideo:
    def __init__(self, *, minimal: bool, series: bool = False) -> None:
        self.state: dict[str, Any] = json.loads(FIXTURE.read_text(encoding="utf-8"))["state"]
        if series:  # a series also has its season and episode to choose
            for kind, count, on in (("season", 2, 1), ("episode", 3, 2)):
                self.state["tracks"][kind] = [
                    {"id": f"{n} {kind}", "label": f"{n} {kind}", "lang": None, "selected": n == on} for n in range(1, count + 1)
                ]
        if minimal:
            self.state.update(tracks={"subtitles": None, "audio": None, "quality": None}, adapter=None, artwork=None)

    def message(self) -> str:
        return json.dumps({"t": "page_state", "state": self.state})

    def apply(self, op: str, value: Any) -> str | None:
        """Carry out one operation; returns the error name, or None."""
        s = self.state
        if op == "play":
            s["status"] = "playing"
        elif op in ("pause", "stop"):
            s["status"] = "paused"
            if op == "stop":
                s["fill"] = False
        elif op in ("seek", "seek_to"):
            target = float(value) if op == "seek_to" else s["position"] + float(value)
            s["position"] = min(max(0.0, target), s["duration"])
        elif op == "speed":
            s["speed"] = float(value)
        elif op == "fill":
            s["fill"] = bool(value)
        elif op == "subtitle_style":
            s["subtitle_style"] = value
        elif op == "select_track":
            items = (s["tracks"] or {}).get(value["kind"])
            if items is None:
                return "unsupported"
            for t in items:
                t["selected"] = t["id"] == value["id"]
        else:
            return "unsupported"  # "next": this fake film has no next episode
        return None


async def serve(ws: ClientConnection, video: FakeVideo, *, blocked: bool) -> None:
    await ws.send(json.dumps({"t": "hello", "ext_version": "0.3.1", "browser": "fake"}))
    await ws.send(video.message())

    async def tick() -> None:
        while True:
            await asyncio.sleep(1)
            s = video.state
            if s["status"] == "playing":
                s["position"] = min(s["position"] + s["speed"], s["duration"])
                await ws.send(video.message())

    ticking = asyncio.create_task(tick())
    try:
        async for raw in ws:
            msg = json.loads(raw)
            if msg.get("t") != "page_cmd":
                continue
            op, value = msg["op"], msg.get("value")
            if op == "dump":
                await ws.send(json.dumps({"t": "page_ack", "id": msg["id"], "ok": True, "data": {"frames": [video.state]}}))
                continue
            error = "blocked" if blocked and op == "play" else video.apply(op, value)
            ack = {"t": "page_ack", "id": msg["id"], "ok": error is None, **({"error": error} if error else {})}
            await ws.send(json.dumps(ack))
            if error is None:
                await ws.send(video.message())
    finally:
        ticking.cancel()


async def run(args: argparse.Namespace) -> int:
    sock = paths.admin_socket()
    try:
        token = paths.admin_token_file().read_text(encoding="utf-8").strip()
    except OSError as exc:
        print(f"no admin token ({exc.strerror}): is the fake hub running with the same PITV_* directories?", file=sys.stderr)
        return 1
    headers = {"Authorization": f"Bearer {token}"}
    if not args.no_front:
        async with httpx.AsyncClient(transport=httpx.AsyncHTTPTransport(uds=str(sock)), base_url="http://pitv-hub", headers=headers) as c:
            (await c.post("/api/v1/apps/browser/launch")).raise_for_status()
    loop = asyncio.get_running_loop()
    task = asyncio.current_task()
    assert task is not None
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, task.cancel)
    with contextlib.suppress(asyncio.CancelledError):
        async with unix_connect(str(sock), "ws://pitv-hub/api/v1/bridge/page", additional_headers=headers) as ws:
            print("fake page video connected", flush=True)
            serving = serve(ws, FakeVideo(minimal=args.minimal, series=args.series), blocked=args.blocked)
            if args.duration:
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(serving, args.duration)
            else:
                await serving
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--minimal", action="store_true", help="a plain <video>: no menus")
    p.add_argument("--series", action="store_true", help="season and episode menus too")
    p.add_argument("--blocked", action="store_true", help="refuse play, as a browser without a user gesture does")
    p.add_argument("--duration", type=float, default=0, help="disconnect after this many seconds")
    p.add_argument("--no-front", action="store_true", help="do not launch the browser on the fake TV")
    return asyncio.run(run(p.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
