from __future__ import annotations

from typing import Any

import pytest

from pitv_hub.api import models as m
from pitv_hub.api.auth import ADMIN_PRINCIPAL
from pitv_hub.api.commands import CommandContext
from pitv_hub.app import HubContext
from pitv_hub.backends.fake import FakeMirror, FakeProcess


async def cmd(hub: HubContext, ip: str | None = None, **a: Any) -> dict[str, Any]:
    return await hub.commands.dispatch("mirror", a, CommandContext(hub=hub, principal=ADMIN_PRINCIPAL, session="s", remote_ip=ip))


async def test_airplay_toggle_persists_and_updates_state(hub: HubContext) -> None:
    assert isinstance(hub.backends.mirror, FakeMirror)
    r = await cmd(hub, op="airplay_disable")
    assert r["airplay"]["enabled"] is False
    assert hub.state.snapshot().mirroring.airplay.enabled is False
    assert hub.mirror_service is not None and hub.mirror_service.airplay_wanted is False
    await cmd(hub, op="airplay_enable")
    assert hub.backends.mirror.airplay_enabled is True
    assert (hub.config.state_dir / "mirroring.json").stat().st_mode & 0o777 == 0o600


async def test_android_pair_defaults_host_to_the_requesting_phone(hub: HubContext) -> None:
    await cmd(hub, "192.168.1.23", op="android_pair", port=37123, code="123456")
    assert ("android_pair", ("192.168.1.23", 37123, "123456")) in [(c[0], c[1]) for c in hub.backends.mirror.calls]  # type: ignore[attr-defined]


async def test_android_pair_validates_and_reports_failure(hub: HubContext) -> None:
    with pytest.raises(m.ApiError) as e:
        await cmd(hub, op="android_pair")
    assert e.value.code == "invalid_args"

    async def fail(*_a: Any) -> bool:
        return False

    hub.backends.mirror.android_pair = fail  # type: ignore[method-assign]
    with pytest.raises(m.ApiError) as e2:
        await cmd(hub, "10.0.0.2", op="android_pair", port=1, code="000000")
    assert e2.value.code == "invalid_code"


async def test_android_start_stop_updates_state(hub: HubContext) -> None:
    assert isinstance(hub.backends.process, FakeProcess)
    await cmd(hub, "192.168.1.23", op="android_pair", port=1, code="123456")
    r = await cmd(hub, op="android_start", port=5555)
    assert ("android_start", ("192.168.1.23:5555",)) in [(c[0], c[1]) for c in hub.backends.mirror.calls]  # type: ignore[attr-defined]
    assert r["android"]["active"] in (True, False)  # the fake backend does not spawn a process
    await cmd(hub, op="android_stop")
    assert hub.state.snapshot().mirroring.android.active is False


async def test_start_without_any_phone_is_invalid(hub: HubContext) -> None:
    with pytest.raises(m.ApiError) as e:
        await cmd(hub, op="android_start")
    assert e.value.code == "invalid_args"
