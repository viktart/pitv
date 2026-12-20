"""A tiny Chrome DevTools Protocol client for the YouTube TV app's page (E13-S10).

VacuumTube is Electron. Started with `--remote-debugging-port=<port>` it serves the DevTools protocol on 127.0.0.1 only. This module
lists the page targets over HTTP and evaluates one JavaScript expression over the WebSocket (`Runtime.evaluate`): enough to read the
`<video>` element's state. No new dependency: `websockets` comes with the hub's venv.

Run the scripts that use it ON the Pi with `hub/.venv/bin/python`.
"""

from __future__ import annotations

import json
import urllib.request
from typing import Any

# One read of everything the measurements need. `getVideoPlaybackQuality()` counts frames the page decoded and dropped.
VIDEO_PROBE = """(() => {
  const v = document.querySelector('video');
  if (!v) return null;
  const q = v.getVideoPlaybackQuality();
  return {t: v.currentTime, dur: v.duration, paused: v.paused, ended: v.ended, ready: v.readyState,
          w: v.videoWidth, h: v.videoHeight, total: q.totalVideoFrames, dropped: q.droppedVideoFrames, href: location.href};
})()"""


def page_target(port: int) -> dict[str, Any] | None:
    """The first `page` target on the debugging port (None if the port is closed or no page is there yet)."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/json", timeout=2) as resp:  # noqa: S310 (fixed loopback URL)
            targets: list[dict[str, Any]] = json.load(resp)
    except OSError:
        return None
    return next((t for t in targets if t.get("type") == "page" and "youtube.com" in t.get("url", "")), None)


class Page:
    """One WebSocket to a page target. Use `async with await Page.open(port) as page`."""

    def __init__(self, ws: Any) -> None:
        self.ws = ws
        self._id = 0

    @classmethod
    async def open(cls, port: int) -> Page:
        from websockets.asyncio.client import connect

        target = page_target(port)
        if target is None:
            raise RuntimeError(f"no YouTube page on 127.0.0.1:{port}")
        return cls(await connect(target["webSocketDebuggerUrl"], ping_interval=None, max_size=2**24))

    async def __aenter__(self) -> Page:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.ws.close()

    async def evaluate(self, expression: str) -> Any:
        self._id += 1
        mid = self._id
        await self.ws.send(
            json.dumps({"id": mid, "method": "Runtime.evaluate", "params": {"expression": expression, "returnByValue": True}})
        )
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("id") != mid:
                continue  # an event, or the answer to an earlier call
            if "error" in msg or msg["result"].get("exceptionDetails"):
                raise RuntimeError(f"evaluate failed: {msg.get('error') or msg['result']['exceptionDetails'].get('text')}")
            return msg["result"]["result"].get("value")

    async def video(self) -> dict[str, Any] | None:
        value: dict[str, Any] | None = await self.evaluate(VIDEO_PROBE)
        return value
