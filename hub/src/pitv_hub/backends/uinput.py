"""Real InputBackend: two uinput devices, "Pi TV Keyboard" and "Pi TV Pointer" (E05-S02/S03, Linux only).

``evdev`` is imported lazily so the hub imports on macOS. Verified on the device only.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from typing import Any, Literal

from .base import ButtonName, KeyAction

log = logging.getLogger("pitv.uinput")

_BUTTONS = {"left": "BTN_LEFT", "right": "BTN_RIGHT", "middle": "BTN_MIDDLE"}


def keyboard_codes(ecodes: dict[Any, Any], key_max: int) -> list[int]:
    """All real key codes. ``KEY_CNT`` (a count) and aliases above ``KEY_MAX`` make the kernel reject the whole device (EINVAL)."""
    return sorted(
        {
            code
            for name, code in ecodes.items()
            if isinstance(name, str) and name.startswith("KEY_") and isinstance(code, int) and 0 < code <= key_max
        }
    )


class UinputBackend:
    def __init__(self) -> None:
        import evdev
        from evdev import ecodes as e

        self._e = e
        key_caps = keyboard_codes(e.ecodes, e.KEY_MAX)
        self._kbd = evdev.UInput({e.EV_KEY: key_caps}, name="Pi TV Keyboard", bustype=e.BUS_USB)
        self._ptr = evdev.UInput(
            {
                e.EV_KEY: [e.BTN_LEFT, e.BTN_RIGHT, e.BTN_MIDDLE],
                e.EV_REL: [e.REL_X, e.REL_Y, e.REL_WHEEL, e.REL_HWHEEL, e.REL_WHEEL_HI_RES, e.REL_HWHEEL_HI_RES],
            },
            name="Pi TV Pointer",
            bustype=e.BUS_USB,
        )
        self._held_keys: set[int] = set()
        self._held_buttons: set[int] = set()
        self._wheel_rem = [0, 0]  # hi-res units not yet emitted as a legacy notch (x, y)

    def _code(self, name: str) -> int:
        code: int | None = getattr(self._e, name, None)
        if code is None:
            raise ValueError(f"unknown key {name}")
        return code

    def _emit(self, dev: Any, etype: int, code: int, value: int) -> None:
        dev.write(etype, code, value)
        dev.syn()

    async def key(self, name: str, action: KeyAction = "tap") -> None:
        code = self._code(name)
        e = self._e
        if action in ("tap", "down"):
            self._emit(self._kbd, e.EV_KEY, code, 1)
            self._held_keys.add(code)
        if action in ("tap", "up"):
            self._emit(self._kbd, e.EV_KEY, code, 0)
            self._held_keys.discard(code)

    async def combo(self, names: Sequence[str]) -> None:
        codes = [self._code(n) for n in names]
        for c in codes:
            self._emit(self._kbd, self._e.EV_KEY, c, 1)
        await asyncio.sleep(0.01)
        for c in reversed(codes):
            self._emit(self._kbd, self._e.EV_KEY, c, 0)

    async def pointer(self, dx: int, dy: int) -> None:
        e = self._e
        if dx:
            self._ptr.write(e.EV_REL, e.REL_X, dx)
        if dy:
            self._ptr.write(e.EV_REL, e.REL_Y, dy)
        self._ptr.syn()

    async def button(self, button: ButtonName, action: Literal["down", "up"]) -> None:
        code = self._code(_BUTTONS[button])
        self._emit(self._ptr, self._e.EV_KEY, code, 1 if action == "down" else 0)
        (self._held_buttons.add if action == "down" else self._held_buttons.discard)(code)

    async def scroll(self, hdx: int, hdy: int) -> None:
        """Hi-res units (120 per notch). Content moving up = positive dy from the phone = negative REL_WHEEL."""
        e = self._e
        for axis, hi, legacy, val in ((0, e.REL_HWHEEL_HI_RES, e.REL_HWHEEL, hdx), (1, e.REL_WHEEL_HI_RES, e.REL_WHEEL, -hdy)):
            if not val:
                continue
            self._ptr.write(e.EV_REL, hi, val)
            self._wheel_rem[axis] += val
            notches = int(self._wheel_rem[axis] / 120)
            if notches:
                self._wheel_rem[axis] -= notches * 120
                self._ptr.write(e.EV_REL, legacy, notches)
        self._ptr.syn()

    async def release_all(self) -> None:
        e = self._e
        for c in list(self._held_keys):
            self._emit(self._kbd, e.EV_KEY, c, 0)
        for c in list(self._held_buttons):
            self._emit(self._ptr, e.EV_KEY, c, 0)
        self._held_keys.clear()
        self._held_buttons.clear()

    def close(self) -> None:
        self._kbd.close()
        self._ptr.close()
