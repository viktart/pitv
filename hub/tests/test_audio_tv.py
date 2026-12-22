from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from pitv_hub.api import models as m
from pitv_hub.api.auth import ADMIN_PRINCIPAL
from pitv_hub.api.commands import CommandContext
from pitv_hub.app import HubContext
from pitv_hub.backends.base import RunResult
from pitv_hub.backends.cec import CecCtlBackend, parse_power
from pitv_hub.backends.fake import FakeAudio, FakeCec, FakeOverlay, FakeProcess
from pitv_hub.backends.wpctl import WpctlBackend, parse_sinks, parse_volume

STATUS = """PipeWire 'pipewire-0' [1.2.7]
Audio
 ├─ Devices:
 │      47. Built-in Audio                      [alsa]
 │
 ├─ Sinks:
 │  *   52. Built-in Audio Digital Stereo (HDMI) [vol: 0.45]
 │      60. Built-in Audio Analog Stereo        [vol: 1.00]
 │
 ├─ Sources:
 │      61. Mic [vol: 1.00]
"""


def test_parse_volume() -> None:
    assert parse_volume("Volume: 0.45") == (45, False)
    assert parse_volume("Volume: 1.00 [MUTED]") == (100, True)
    with pytest.raises(m.ApiError):
        parse_volume("garbage")


def test_parse_sinks_marks_default_and_stops_at_sources() -> None:
    sinks = parse_sinks(STATUS)
    assert [(s.id, s.default) for s in sinks] == [("52", True), ("60", False)]
    assert sinks[0].name.startswith("Built-in Audio Digital Stereo")


async def test_wpctl_set_volume_clamps_and_uses_percent() -> None:
    p = FakeProcess()
    p.results[("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@")] = RunResult(0, "Volume: 0.80")
    p.results[("wpctl", "status")] = RunResult(0, STATUS)
    b = WpctlBackend(p)
    v = await b.set_volume(250)
    assert v.level == 80
    assert ("wpctl", "set-volume", "-l", "1.5", "@DEFAULT_AUDIO_SINK@", "150%") in [tuple(c[1][0]) for c in p.calls if c[0] == "run"]


@pytest.mark.parametrize(
    ("out", "power"),
    [("pwr-state: on", "on"), ("\tpwr-state: standby (0x01)", "standby"), ("pwr-state: to-on", "transition"), ("nope", "unknown")],
)
def test_parse_power(out: str, power: str) -> None:
    assert parse_power(out) == power


async def test_cec_without_device_is_unavailable_and_noop() -> None:
    b = CecCtlBackend(FakeProcess(), device="/dev/does-not-exist")
    assert not b.available
    assert await b.power_status() == "unknown"
    await b.wake()


def ctx(hub: HubContext) -> CommandContext:
    return CommandContext(hub=hub, principal=ADMIN_PRINCIPAL, session="s")


async def cmd(hub: HubContext, name: str, **a: Any) -> dict[str, Any]:
    return await hub.commands.dispatch(name, a, ctx(hub))


async def test_volume_ops_update_state_and_show_overlay(hub: HubContext) -> None:
    audio = hub.backends.audio
    assert isinstance(audio, FakeAudio) and isinstance(hub.backends.overlay, FakeOverlay)
    assert await cmd(hub, "volume", op="set", value=30) == {"level": 30, "muted": False}
    assert (await cmd(hub, "volume", op="step", value=-10))["level"] == 20
    assert (await cmd(hub, "volume", op="step"))["level"] == 25  # default +5
    assert (await cmd(hub, "volume", op="toggle_mute"))["muted"] is True
    assert (await cmd(hub, "volume", op="unmute"))["muted"] is False
    assert hub.state.snapshot().volume.level == 25
    assert hub.state.snapshot().volume.sink is not None


async def test_volume_set_validates_range(hub: HubContext) -> None:
    for bad in (None, -1, 151):
        with pytest.raises(m.ApiError) as e:
            await cmd(hub, "volume", op="set", value=bad)
        assert e.value.code == "invalid_args"


async def test_audio_output_list_and_set(hub: HubContext) -> None:
    r = await cmd(hub, "audio_output", op="list")
    assert {s["id"] for s in r["sinks"]} == {"52", "60", "71"}
    r = await cmd(hub, "audio_output", op="set", sink_id="71")
    assert next(s for s in r["sinks"] if s["id"] == "71")["default"]
    assert hub.state.snapshot().volume.sink.id == "71"  # type: ignore[union-attr]
    with pytest.raises(m.ApiError) as e:
        await cmd(hub, "audio_output", op="set", sink_id="999")
    assert e.value.code == "not_found"


async def test_external_volume_change_is_detected_by_poll(hub: HubContext) -> None:
    assert isinstance(hub.backends.audio, FakeAudio) and hub.audio_service is not None
    hub.backends.audio.level = 77
    await hub.audio_service.poll_once()
    assert hub.state.snapshot().volume.level == 77


async def test_tv_commands_and_graceful_unavailable(hub: HubContext) -> None:
    cec = hub.backends.cec
    assert isinstance(cec, FakeCec)
    cec.power = "standby"
    r = await cmd(hub, "tv", op="wake")
    assert r["power"] == "on" and r["cec_available"] is True
    assert (await cmd(hub, "tv", op="standby"))["power"] == "standby"
    assert (await cmd(hub, "tv", op="activate_input"))["active_source"] is True
    cec._available = False
    st = await cmd(hub, "tv", op="status")
    assert st["cec_available"] is False and st["power"] == "unknown"
    with pytest.raises(m.ApiError) as e:
        await cmd(hub, "tv", op="wake")
    assert e.value.code == "unavailable" and e.value.status == 503


async def test_volume_state_is_read_at_startup_before_any_client_connects(hub: HubContext) -> None:
    """Found on the Pi: `pitvctl status` showed 0% after every hub restart until the volume changed."""
    audio = hub.backends.audio
    assert isinstance(audio, FakeAudio)
    audio.level = 73
    assert hub.audio_service is not None
    assert hub.state.snapshot().volume.level != 73
    hub.audio_service.start()
    try:
        for _ in range(50):
            await asyncio.sleep(0.01)
            if hub.state.snapshot().volume.level == 73:
                break
        assert hub.state.snapshot().volume.level == 73
    finally:
        await hub.audio_service.stop()


async def test_with_volume_target_cec_step_and_mute_are_the_tvs_own_buttons(hub: HubContext) -> None:
    """E07-S08: the Pi's level stays where it is and the TV (or amplifier) gets the presses; a level can only be set on the Pi."""
    cec, audio = hub.backends.cec, hub.backends.audio
    assert isinstance(cec, FakeCec) and isinstance(audio, FakeAudio) and isinstance(hub.backends.overlay, FakeOverlay)
    hub.config.bundle.config.tv.volume_target = "cec"
    before = (await audio.volume()).level
    for args in ({"op": "step", "value": 5}, {"op": "step", "value": -10}, {"op": "step"}):
        assert (await cmd(hub, "volume", **args))["level"] == before
    for op in ("toggle_mute", "mute", "unmute"):
        assert (await cmd(hub, "volume", op=op))["muted"] is False
    assert [a[0] for a in cec.called("send_button")] == ["volume_up", "volume_down", "volume_up", "mute", "mute_on", "mute_off"]
    assert hub.backends.overlay.toasts[:2] == [("TV volume up", "info"), ("TV volume down", "info")]
    assert (await cmd(hub, "volume", op="step", value=0))["level"] == before and len(cec.called("send_button")) == 6
    assert (await cmd(hub, "volume", op="set", value=30))["level"] == 30


async def test_volume_target_cec_says_so_when_the_tv_does_not_answer(hub: HubContext) -> None:
    cec = hub.backends.cec
    assert isinstance(cec, FakeCec)
    hub.config.bundle.config.tv.volume_target = "cec"
    cec.answers = False
    with pytest.raises(m.ApiError) as err:
        await cmd(hub, "volume", op="step", value=5)
    assert err.value.code == "unavailable"


async def test_volume_target_pi_never_touches_cec(hub: HubContext) -> None:
    cec = hub.backends.cec
    assert isinstance(cec, FakeCec)
    await cmd(hub, "volume", op="step", value=5)
    assert not cec.called("send_button")


@pytest.mark.parametrize(
    ("replies", "targets", "sent"),
    [
        ({}, ["5", "5"], True),  # an amplifier answers: it gets the press and the release
        ({"5": "\tTx, Not Acknowledged (4), Max Retries"}, ["5", "0", "0"], True),  # no amplifier: the TV
        ({"5": "Tx, Not Acknowledged (4)", "0": "Tx, Not Acknowledged (4)"}, ["5", "0"], False),
    ],
)
async def test_a_cec_button_goes_to_the_amplifier_else_the_tv(
    tmp_path: Path, replies: dict[str, str], targets: list[str], sent: bool
) -> None:
    class Cec(FakeProcess):
        async def run(self, argv: Any, **kw: Any) -> RunResult:
            await super().run(argv, **kw)
            return RunResult(0, replies.get(argv[argv.index("--to") + 1], ""))

    process = Cec()
    device = tmp_path / "cec0"
    device.touch()
    assert await CecCtlBackend(process, str(device)).send_button("volume_up") is sent
    ran = [list(c[1][0]) for c in process.calls if c[0] == "run"]
    assert [a[a.index("--to") + 1] for a in ran] == targets
    assert ran[0] == ["cec-ctl", "-d", str(device), "--to", "5", "--user-control-pressed", "ui-cmd=0x41"]
    if sent:
        assert ran[-1][-1] == "--user-control-released"
