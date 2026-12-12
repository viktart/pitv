"""A small Chrome DevTools Protocol driver for the web client's UI tests (E15-S11).

Playwright is the documented tool, but it needs a browser download, which was not allowed while this was written. Chrome
or Chromium that is already installed is driven over its DevTools websocket instead, with the few calls the tests need:
navigate, evaluate, touch and key input, accessibility tree, screenshot. The tests read much like Playwright's.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import shutil
import tempfile
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from websockets.asyncio.client import ClientConnection, connect

_MAC = "/Applications/{0}.app/Contents/MacOS/{0}"


def find_chrome() -> str | None:
    """A Chrome-family browser to drive: $PITV_CHROME, then the usual places."""
    candidates = [
        os.environ.get("PITV_CHROME"),
        _MAC.format("Google Chrome"),
        _MAC.format("Chromium"),
        _MAC.format("Brave Browser"),
        *(shutil.which(n) for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "brave-browser")),
    ]
    return next((c for c in candidates if c and Path(c).exists()), None)


@dataclass(frozen=True)
class Device:
    name: str
    width: int
    height: int
    scale: float
    user_agent: str


IPHONE = Device(
    "iPhone-sized",
    390,
    844,
    3,
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1",
)
PIXEL = Device(
    "Pixel-sized",
    412,
    915,
    2.625,
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36",
)


class CdpError(RuntimeError):
    pass


class _Connection:
    """Request/response matching and event fan-out over one DevTools websocket."""

    def __init__(self, ws: ClientConnection) -> None:
        self._ws = ws
        self._next = 0
        self._pending: dict[int, asyncio.Future[Any]] = {}
        self._handlers: list[tuple[str, str | None, Callable[[dict[str, Any]], None]]] = []
        self._reader = asyncio.create_task(self._read())

    async def _read(self) -> None:
        try:
            async for raw in self._ws:
                msg = json.loads(raw)
                if "id" in msg:
                    future = self._pending.pop(msg["id"], None)
                    if future and not future.done():
                        if "error" in msg:
                            future.set_exception(CdpError(f"{msg['error'].get('message')}"))
                        else:
                            future.set_result(msg.get("result", {}))
                else:
                    for method, session, handler in list(self._handlers):
                        if msg.get("method") == method and (session is None or msg.get("sessionId") == session):
                            handler(msg.get("params", {}))
        finally:
            for future in self._pending.values():
                if not future.done():
                    future.set_exception(CdpError("browser connection closed"))

    def on(self, method: str, session: str | None, handler: Callable[[dict[str, Any]], None]) -> None:
        self._handlers.append((method, session, handler))

    async def call(
        self, method: str, params: dict[str, Any] | None = None, session: str | None = None, timeout: float = 15
    ) -> dict[str, Any]:
        self._next += 1
        message_id = self._next
        future: asyncio.Future[dict[str, Any]] = asyncio.get_running_loop().create_future()
        self._pending[message_id] = future
        message: dict[str, Any] = {"id": message_id, "method": method, "params": params or {}}
        if session:
            message["sessionId"] = session
        await self._ws.send(json.dumps(message))
        return await asyncio.wait_for(future, timeout)

    async def close(self) -> None:
        self._reader.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await self._reader
        await self._ws.close()


# the element lookup shared by every action: an accessible name (aria-label, label, text, placeholder) optionally with a role
_FIND = r"""
(name, within) => {
  const root = within ? document.querySelector(within) : document;
  if (!root) return null;
  const nameOf = (e) => (e.getAttribute('aria-label') || (e.labels && e.labels[0] && e.labels[0].textContent) || e.textContent || e.getAttribute('placeholder') || e.value || '').trim().replace(/\s+/g, ' ');
  const visible = (e) => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && !e.closest('[hidden]'); };
  const all = [...root.querySelectorAll('button,a[href],input,textarea,select,summary,[role=application],[tabindex]')];
  return all.filter(visible).find((e) => nameOf(e) === name) || null;
}
"""


class Page:
    def __init__(self, conn: _Connection, session: str, target: str) -> None:
        self._c = conn
        self._s = session
        self.target = target
        self.errors: list[str] = []
        conn.on(
            "Runtime.exceptionThrown",
            session,
            lambda p: self.errors.append(p["exceptionDetails"].get("exception", {}).get("description") or p["exceptionDetails"]["text"]),
        )
        conn.on(
            "Runtime.consoleAPICalled",
            session,
            lambda p: (
                self.errors.append("console.error: " + " ".join(str(a.get("value", a.get("description", ""))) for a in p["args"]))
                if p["type"] == "error"
                else None
            ),
        )

    async def send(self, method: str, **params: Any) -> dict[str, Any]:
        return await self._c.call(method, params, self._s)

    # ------------------------------------------------------------------------------- navigation and evaluation
    async def goto(self, url: str) -> None:
        await self.send("Page.navigate", url=url)
        await self.wait_for("document.readyState === 'complete'", what="page load")

    async def eval(self, expression: str) -> Any:
        result = await self.send("Runtime.evaluate", expression=expression, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in result:
            raise CdpError(result["exceptionDetails"].get("exception", {}).get("description") or result["exceptionDetails"]["text"])
        return result["result"].get("value")

    async def text(self) -> str:
        return str(await self.eval("document.body.innerText"))

    async def wait_for(self, expression: str, *, timeout: float = 6, what: str = "") -> Any:
        deadline = time.monotonic() + timeout
        last: Any = None
        while time.monotonic() < deadline:
            try:
                last = await self.eval(expression)
            except CdpError:
                last = None
            if last:
                return last
            await asyncio.sleep(0.05)
        raise AssertionError(f"timed out after {timeout}s waiting for {what or expression}\n--- page text ---\n{await self.text()}")

    async def wait_text(self, text: str, *, timeout: float = 6) -> None:
        await self.wait_for(f"document.body.innerText.includes({json.dumps(text)})", timeout=timeout, what=f"text {text!r}")

    async def wait_no_text(self, text: str, *, timeout: float = 6) -> None:
        await self.wait_for(f"!document.body.innerText.includes({json.dumps(text)})", timeout=timeout, what=f"text {text!r} to go")

    async def exists(self, name: str, within: str | None = None) -> bool:
        return bool(await self.eval(f"!!({_FIND})({json.dumps(name)}, {json.dumps(within)})"))

    async def wait_for_control(self, name: str, *, within: str | None = None, timeout: float = 6) -> None:
        await self.wait_for(f"!!({_FIND})({json.dumps(name)}, {json.dumps(within)})", timeout=timeout, what=f"control {name!r}")

    async def is_disabled(self, name: str, within: str | None = None) -> bool:
        return bool(await self.eval(f"(({_FIND})({json.dumps(name)}, {json.dumps(within)}) || {{}}).disabled === true"))

    # ----------------------------------------------------------------------------------------------- input
    async def centre(self, name: str, within: str | None = None) -> tuple[float, float]:
        await self.wait_for_control(name, within=within)
        script = f"""(() => {{ const e = ({_FIND})({json.dumps(name)}, {json.dumps(within)}); e.scrollIntoView({{block: 'center'}});
          const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()"""
        x, y = await self.eval(script)
        return float(x), float(y)

    async def tap_at(self, x: float, y: float, hold: float = 0.04) -> None:
        await self.touch_start([(x, y)])
        await asyncio.sleep(hold)
        await self.touch_end()

    async def tap(self, name: str, within: str | None = None) -> None:
        x, y = await self.centre(name, within)
        await self.tap_at(x, y)

    async def touch_start(self, points: list[tuple[float, float]]) -> None:
        await self.send("Input.dispatchTouchEvent", type="touchStart", touchPoints=_points(points))

    async def touch_move(self, points: list[tuple[float, float]]) -> None:
        await self.send("Input.dispatchTouchEvent", type="touchMove", touchPoints=_points(points))

    async def touch_end(self) -> None:
        await self.send("Input.dispatchTouchEvent", type="touchEnd", touchPoints=[])

    async def drag(
        self, start: tuple[float, float], end: tuple[float, float], *, fingers: int = 1, steps: int = 12, step_s: float = 0.016
    ) -> None:
        """Move `fingers` touches (side by side, 40 px apart) from start to end, then lift them."""

        def at(t: float) -> list[tuple[float, float]]:
            x = start[0] + (end[0] - start[0]) * t
            y = start[1] + (end[1] - start[1]) * t
            return [(x + 40 * i, y) for i in range(fingers)]

        await self.touch_start(at(0))
        for i in range(1, steps + 1):
            await asyncio.sleep(step_s)
            await self.touch_move(at(i / steps))
        await self.touch_end()

    async def focus(self, name: str, within: str | None = None) -> None:
        await self.wait_for_control(name, within=within)
        await self.eval(f"({_FIND})({json.dumps(name)}, {json.dumps(within)}).focus()")

    async def fill(self, name: str, text: str, within: str | None = None) -> None:
        await self.focus(name, within)
        await self.eval("document.activeElement.select && document.activeElement.select()")
        await self.send("Input.insertText", text=text)

    async def type_keys(self, text: str) -> None:
        """Type like a keyboard: one key event per character (Live mode listens to these)."""
        for ch in text:
            await self.send("Input.dispatchKeyEvent", type="keyDown", text=ch, key=ch, unmodifiedText=ch)
            await self.send("Input.dispatchKeyEvent", type="keyUp", key=ch)

    async def press(self, key: str, code: int) -> None:
        for kind in ("keyDown", "keyUp"):
            await self.send("Input.dispatchKeyEvent", type=kind, key=key, windowsVirtualKeyCode=code, nativeVirtualKeyCode=code)

    # ------------------------------------------------------------------------------------------ inspection
    async def unnamed_controls(self) -> list[str]:
        """Controls the accessibility tree shows without a name (a screen reader would say just 'button')."""
        tree = await self.send("Accessibility.getFullAXTree")
        needs_name = {
            "button",
            "link",
            "textbox",
            "searchbox",
            "checkbox",
            "switch",
            "radio",
            "combobox",
            "slider",
            "spinbutton",
            "tab",
            "menuitem",
            "listbox",
        }
        bad: list[str] = []
        for node in tree["nodes"]:
            role = node.get("role", {}).get("value")
            if node.get("ignored") or role not in needs_name:
                continue
            if not str(node.get("name", {}).get("value", "")).strip():
                bad.append(f"{role} (node {node.get('nodeId')}, backend {node.get('backendDOMNodeId')})")
        return bad

    async def screenshot(self, path: Path) -> None:
        import base64

        shot = await self.send("Page.captureScreenshot", format="png")
        path.write_bytes(base64.b64decode(shot["data"]))


def _points(points: list[tuple[float, float]]) -> list[dict[str, Any]]:
    return [{"x": x, "y": y, "id": i, "radiusX": 8, "radiusY": 8, "force": 1} for i, (x, y) in enumerate(points)]


class Chrome:
    """One headless browser process with its own throwaway profile."""

    def __init__(self, proc: asyncio.subprocess.Process, profile: Path, conn: _Connection) -> None:
        self._proc = proc
        self._profile = profile
        self._conn = conn

    @classmethod
    async def launch(cls, executable: str) -> Chrome:
        profile = Path(tempfile.mkdtemp(prefix="pitv-chrome-"))
        proc = await asyncio.create_subprocess_exec(
            executable,
            "--headless=new",
            "--remote-debugging-port=0",
            f"--user-data-dir={profile}",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-background-networking",
            "--disable-component-update",
            "--disable-sync",
            "--disable-extensions",
            "--mute-audio",
            "about:blank",
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        port_file = profile / "DevToolsActivePort"
        for _ in range(200):
            if port_file.exists() and len(port_file.read_text().split()) >= 2:
                break
            await asyncio.sleep(0.05)
        else:
            proc.terminate()
            shutil.rmtree(profile, ignore_errors=True)
            raise CdpError("the browser did not open its DevTools port")
        port, path = port_file.read_text().split()[:2]
        ws = await connect(f"ws://127.0.0.1:{port}{path}", max_size=None, open_timeout=10)
        return cls(proc, profile, _Connection(ws))

    async def page(self, device: Device = IPHONE) -> Page:
        context = (await self._conn.call("Target.createBrowserContext"))["browserContextId"]
        target = (await self._conn.call("Target.createTarget", {"url": "about:blank", "browserContextId": context}))["targetId"]
        session = (await self._conn.call("Target.attachToTarget", {"targetId": target, "flatten": True}))["sessionId"]
        page = Page(self._conn, session, target)
        await page.send("Page.enable")
        await page.send("Runtime.enable")
        await page.send("Accessibility.enable")
        await page.send(
            "Emulation.setDeviceMetricsOverride", width=device.width, height=device.height, deviceScaleFactor=device.scale, mobile=True
        )
        await page.send("Emulation.setTouchEmulationEnabled", enabled=True, maxTouchPoints=5)
        await page.send("Emulation.setUserAgentOverride", userAgent=device.user_agent)
        return page

    async def close(self) -> None:
        with contextlib.suppress(Exception):
            await self._conn.close()
        if self._proc.returncode is None:
            self._proc.terminate()
            try:
                await asyncio.wait_for(self._proc.wait(), 5)
            except TimeoutError:
                self._proc.kill()
                await self._proc.wait()
        shutil.rmtree(self._profile, ignore_errors=True)


Check = Callable[[], Awaitable[bool]]
