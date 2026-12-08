"""Backend factory. Real backends are imported lazily so the hub starts on macOS without evdev."""

from __future__ import annotations

import logging
from typing import Any

from .base import Backends

log = logging.getLogger("pitv.backends")


def build_backends(fake: bool) -> Backends:
    if fake:
        from .fake import (
            FakeAudio,
            FakeCec,
            FakeInput,
            FakeMirror,
            FakeOverlay,
            FakePlayer,
            FakeProcess,
            FakeSystem,
            FakeText,
            FakeWindows,
        )

        return Backends(
            player=FakePlayer(),
            input=FakeInput(),
            text=FakeText(),
            windows=FakeWindows(),
            audio=FakeAudio(),
            cec=FakeCec(),
            process=FakeProcess(),
            overlay=FakeOverlay(),
            mirror=FakeMirror(),
            system=FakeSystem(),
            fake=True,
        )
    return _build_real()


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
        fake=False,
    )
