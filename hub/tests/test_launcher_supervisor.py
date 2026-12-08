from __future__ import annotations

import asyncio

from pitv_hub.app import HubContext
from pitv_hub.backends.fake import FakeProcess
from pitv_hub.services import launcher as L


async def test_restarts_with_growing_backoff_and_resets_after_stable_run(hub: HubContext, monkeypatch, clock) -> None:  # type: ignore[no-untyped-def]
    sleeps: list[float] = []
    real_sleep = asyncio.sleep

    async def fake_sleep(d: float) -> None:
        sleeps.append(d)

    monkeypatch.setattr(L.asyncio, "sleep", fake_sleep)
    proc = hub.backends.process
    assert isinstance(proc, FakeProcess)
    sup = L.LauncherSupervisor(hub, ["flex-launcher"])
    await sup.start()
    for _ in range(5):
        proc.exit("launcher", 1)
        await real_sleep(0)
        await real_sleep(0)
    assert sleeps[:5] == [1.0, 2.0, 4.0, 8.0, 10.0]
    assert sup.restarts == 5
    clock.advance(60)  # ran stably
    proc.exit("launcher", 1)
    await real_sleep(0)
    await real_sleep(0)
    assert sleeps[5] == 1.0


async def test_spawns_with_wmclass_env_and_stop_prevents_restart(hub: HubContext) -> None:
    proc = hub.backends.process
    assert isinstance(proc, FakeProcess)
    sup = L.LauncherSupervisor(hub, ["flex-launcher", "-c", "x"])
    await sup.start()
    assert proc.is_running("launcher")
    assert proc._running["launcher"][1] == {"SDL_VIDEODRIVER": "wayland", "SDL_VIDEO_WAYLAND_WMCLASS": "pitv-launcher"}
    await sup.stop()
    await asyncio.sleep(0.05)
    assert sup.restarts == 0 and not proc.is_running("launcher")
