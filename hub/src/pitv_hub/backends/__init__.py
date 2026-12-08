"""Backend factory. Real backends are imported lazily so the hub starts on macOS without evdev."""

from __future__ import annotations

from typing import Any, cast

from .base import Backends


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

    return Backends(
        player=MpvBackend(paths.runtime_dir() / "mpv.sock"),
        input=cast(Any, na("input")),
        text=cast(Any, na("text")),
        windows=cast(Any, na("windows")),
        audio=cast(Any, na("audio")),
        cec=cast(Any, na("cec")),
        process=AsyncioProcessBackend(),
        overlay=cast(Any, na("overlay")),
        mirror=cast(Any, na("mirror")),
        system=cast(Any, na("system")),
        fake=False,
    )
