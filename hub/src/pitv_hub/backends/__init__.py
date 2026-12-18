"""Backend factory. Real backends are imported lazily so the hub starts on macOS without evdev."""

from __future__ import annotations

import logging
import os
from typing import Any

from .base import Backends

log = logging.getLogger("pitv.backends")


def build_backends(fake: bool) -> Backends:
    if fake:
        from .fake import (
            FakeAudio,
            FakeCec,
            FakeDisplay,
            FakeInput,
            FakeMirror,
            FakeOverlay,
            FakePlayer,
            FakeProcess,
            FakeSystem,
            FakeText,
            FakeWindows,
        )

        no_cec = os.environ.get("PITV_FAKE_TV") == "no-cec"  # a TV like the owner's: no HDMI-CEC, a Philips EDID (E10-S12 tests)
        display = FakeDisplay(_philips_edid() if no_cec else None)
        return Backends(
            player=FakePlayer(),
            input=FakeInput(),
            text=FakeText(),
            windows=FakeWindows(),
            audio=FakeAudio(),
            cec=FakeCec(available=not no_cec),
            process=FakeProcess(),
            overlay=FakeOverlay(),
            mirror=FakeMirror(),
            system=FakeSystem(),
            display=display,
            fake=True,
        )
    return _build_real()


def _philips_edid() -> bytes:
    """A 128-byte EDID for a made-up Philips TV: manufacturer PHL, monitor name 'PHILIPS TV'."""
    block = bytearray(128)
    block[:8] = bytes([0, 255, 255, 255, 255, 255, 255, 0])
    word = (16 << 10) | (8 << 5) | 12  # P H L
    block[8], block[9] = word >> 8, word & 255
    block[72:90] = bytes([0, 0, 0, 0xFC, 0]) + b"PHILIPS TV\n".ljust(13)
    return bytes(block)


def _build_real() -> Backends:
    """Real backends arrive with their epics (E04 player, E05 input, ...). Until then: Unavailable."""
    from .. import paths
    from .mpv import MpvBackend
    from .process import AsyncioProcessBackend
    from .unavailable import Unavailable

    def na(name: str) -> Any:
        return Unavailable(name)

    process = AsyncioProcessBackend()
    input_backend: Any
    try:
        from .uinput import UinputBackend

        input_backend = UinputBackend()
    except Exception as exc:  # no evdev (macOS) or no /dev/uinput permission: the hub still runs
        log.warning("uinput unavailable: %s", exc)
        input_backend = na("input")
    from .cec import CecCtlBackend
    from .display import SysfsDisplay
    from .mirror import SystemdAdbMirror
    from .overlay import OverlaySocketBackend
    from .system import SystemctlSystem
    from .wlrctl import WlrctlBackend
    from .wpctl import WpctlBackend
    from .wtype import WtypeBackend

    windows = WlrctlBackend(process)

    return Backends(
        player=MpvBackend(paths.runtime_dir() / "mpv.sock"),
        input=input_backend,
        text=WtypeBackend(process, input_backend, windows=windows),
        windows=windows,
        audio=WpctlBackend(process),
        cec=CecCtlBackend(process),
        process=process,
        overlay=OverlaySocketBackend(paths.runtime_dir() / "overlay.sock"),
        mirror=SystemdAdbMirror(process),
        system=SystemctlSystem(process),
        display=SysfsDisplay(),
        fake=False,
    )
