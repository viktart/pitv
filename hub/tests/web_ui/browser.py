"""Playwright driver for the web client's UI tests (E15-S11): WebKit as an iPhone, Chromium as a Pixel.

`Page` wraps Playwright's page with the few calls the tests need, so a test reads the same on both engines. Taps are real
taps. Multi-finger gestures and holds use real touch input in Chromium (DevTools `Input.dispatchTouchEvent`); WebKit has no
such call, so there the same finger paths are sent to the page as pointer events (the page listens to pointer events, which
is also what a touch becomes). Setup: `cd hub && uv sync --group web-e2e && .venv/bin/playwright install webkit chromium`.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# these roles need an accessible name (a screen reader would say just "button" otherwise)
_NEEDS_NAME = "button|link|textbox|searchbox|checkbox|switch|radio|combobox|slider|spinbutton|tab|menuitem|listbox"
_UNNAMED = re.compile(rf"^\s*- ({_NEEDS_NAME})((?: \[[^\]]*\])*)(?::.*)?$")


@dataclass(frozen=True)
class Device:
    name: str
    descriptor: str  # Playwright's device name: screen size, scale, user agent, touch
    engine: str  # "webkit" or "chromium"


IPHONE = Device("iPhone-WebKit", "iPhone 15", "webkit")
PIXEL = Device("Pixel-Chromium", "Pixel 7", "chromium")

# the element lookup shared by every action: an accessible name (aria-label, label, text, placeholder), visible only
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

# finger paths as pointer events, for engines without a touch-input call: each finger is captured by the element it landed on
_SYNTHETIC_TOUCH = r"""
(() => {
  if (window.__fingers) return;
  const down = new Map();
  const fire = (type, id, x, y, target) => target.dispatchEvent(new PointerEvent(type, {
    bubbles: true, cancelable: true, composed: true, pointerId: 100 + id, pointerType: 'touch', isPrimary: id === 0,
    clientX: x, clientY: y, button: type === 'pointermove' ? -1 : 0, buttons: type === 'pointerup' ? 0 : 1, width: 16, height: 16, pressure: 0.5,
  }));
  window.__fingers = {
    start(points) { points.forEach(([x, y], i) => { const t = document.elementFromPoint(x, y) || document.body; down.set(i, { t, x, y }); fire('pointerdown', i, x, y, t); }); },
    move(points) { points.forEach(([x, y], i) => { const d = down.get(i); if (d) { d.x = x; d.y = y; fire('pointermove', i, x, y, d.t); } }); },
    end() { for (const [i, d] of down) fire('pointerup', i, d.x, d.y, d.t); down.clear(); },
  };
})()
"""


class Page:
    def __init__(self, page: Any, context: Any, engine: str) -> None:
        self._p = page
        self._ctx = context
        self.engine = engine
        self.errors: list[str] = []
        self._cdp: Any = None
        page.on("pageerror", lambda e: self.errors.append(str(e)))
        page.on("console", self._console)

    def _console(self, msg: Any) -> None:
        # a failed request (a 401 while unpaired is normal) is logged by the browser as an error too: not the page's fault
        if msg.type == "error" and not msg.text.startswith("Failed to load resource"):
            self.errors.append("console.error: " + msg.text)

    # ------------------------------------------------------------------------------- navigation and evaluation
    async def goto(self, url: str) -> None:
        await self._p.goto(url, wait_until="load")

    async def eval(self, expression: str) -> Any:
        return await self._p.evaluate(expression)

    async def text(self) -> str:
        return str(await self.eval("document.body.innerText"))

    async def wait_for(self, expression: str, *, timeout: float = 6, what: str = "") -> Any:
        deadline = time.monotonic() + timeout
        last: Any = None
        while time.monotonic() < deadline:
            try:
                last = await self.eval(expression)
            except Exception:  # a navigation in flight: try again
                last = None
            if last:
                return last
            await asyncio.sleep(0.05)
        raise AssertionError(f"timed out after {timeout}s waiting for {what or expression}\n--- page text ---\n{await self.text()}")

    async def wait_text(self, text: str, *, timeout: float = 6) -> None:
        await self.wait_for(f"document.body.innerText.includes({json.dumps(text)})", timeout=timeout, what=f"text {text!r}")

    async def wait_no_text(self, text: str, *, timeout: float = 6) -> None:
        await self.wait_for(f"!document.body.innerText.includes({json.dumps(text)})", timeout=timeout, what=f"text {text!r} to go")

    def _find(self, name: str, within: str | None) -> str:
        return f"({_FIND})({json.dumps(name)}, {json.dumps(within)})"

    async def exists(self, name: str, within: str | None = None) -> bool:
        return bool(await self.eval(f"!!{self._find(name, within)}"))

    async def wait_for_control(self, name: str, *, within: str | None = None, timeout: float = 6) -> None:
        await self.wait_for(f"!!{self._find(name, within)}", timeout=timeout, what=f"control {name!r}")

    async def is_disabled(self, name: str, within: str | None = None) -> bool:
        return bool(await self.eval(f"({self._find(name, within)} || {{}}).disabled === true"))

    async def set_offline(self, offline: bool) -> None:
        await self._ctx.set_offline(offline)

    async def cookies(self) -> list[dict[str, Any]]:
        return list(await self._ctx.cookies())

    # ----------------------------------------------------------------------------------------------- input
    async def centre(self, name: str, within: str | None = None) -> tuple[float, float]:
        await self.wait_for_control(name, within=within)
        script = f"""(() => {{ const e = {self._find(name, within)}; e.scrollIntoView({{block: 'center'}});
          const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; }})()"""
        x, y = await self.eval(script)
        return float(x), float(y)

    async def tap_at(self, x: float, y: float, hold: float = 0.04) -> None:
        if self.engine == "chromium":
            await self.touch_start([(x, y)])
            await asyncio.sleep(hold)
            await self.touch_end()
        else:
            await self._p.touchscreen.tap(x, y)

    async def tap(self, name: str, within: str | None = None) -> None:
        x, y = await self.centre(name, within)
        await self.tap_at(x, y)

    async def _cdp_session(self) -> Any:
        if self._cdp is None:
            self._cdp = await self._ctx.new_cdp_session(self._p)
        return self._cdp

    @staticmethod
    def _touch_points(points: list[tuple[float, float]]) -> list[dict[str, Any]]:
        return [{"x": x, "y": y, "id": i, "radiusX": 8, "radiusY": 8, "force": 1} for i, (x, y) in enumerate(points)]

    async def touch_start(self, points: list[tuple[float, float]]) -> None:
        if self.engine == "chromium":
            await (await self._cdp_session()).send(
                "Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": self._touch_points(points)}
            )
        else:
            await self.eval(_SYNTHETIC_TOUCH)
            await self.eval(f"window.__fingers.start({json.dumps(points)})")

    async def touch_move(self, points: list[tuple[float, float]]) -> None:
        if self.engine == "chromium":
            await (await self._cdp_session()).send(
                "Input.dispatchTouchEvent", {"type": "touchMove", "touchPoints": self._touch_points(points)}
            )
        else:
            await self.eval(f"window.__fingers.move({json.dumps(points)})")

    async def touch_end(self) -> None:
        if self.engine == "chromium":
            await (await self._cdp_session()).send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        else:
            await self.eval("window.__fingers.end()")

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
        await self.eval(f"{self._find(name, within)}.focus()")

    async def fill(self, name: str, text: str, within: str | None = None) -> None:
        await self.focus(name, within)
        await self.eval("document.activeElement.select && document.activeElement.select()")
        await self._p.keyboard.insert_text(text)

    async def type_keys(self, text: str) -> None:
        """Type like a keyboard: one key event per character (Live mode listens to these)."""
        await self._p.keyboard.type(text)

    # ------------------------------------------------------------------------------------------ inspection
    async def unnamed_controls(self) -> list[str]:
        """Controls the accessibility tree shows without a name, from the browser's own tree (aria snapshot)."""
        snapshot = await self._p.locator("body").aria_snapshot()
        return [line.strip() for line in snapshot.splitlines() if _UNNAMED.match(line)]

    async def screenshot(self, path: Path) -> None:
        await self._p.screenshot(path=str(path))
