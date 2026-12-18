"""E16-S03: the volume ceiling, start volume, per-output volume and delay, and that they survive a restart."""

from __future__ import annotations

import asyncio
import types
from typing import Any

import pytest

from pitv_hub.api import models as m
from pitv_hub.api.auth import ADMIN_PRINCIPAL
from pitv_hub.api.commands import CommandContext
from pitv_hub.app import HubContext
from pitv_hub.backends.fake import FakeAudio, FakePlayer
from pitv_hub.services.audio import AudioService


async def cmd(hub: HubContext, name: str, **args: Any) -> dict[str, Any]:
    return await hub.commands.dispatch(name, args, CommandContext(hub=hub, principal=ADMIN_PRINCIPAL, session="s"))


@pytest.fixture
def audio(hub: HubContext) -> FakeAudio:
    assert isinstance(hub.backends.audio, FakeAudio)
    return hub.backends.audio


def svc(hub: HubContext) -> AudioService:
    assert hub.audio_service is not None
    return hub.audio_service


async def test_defaults_change_nothing(hub: HubContext, audio: FakeAudio) -> None:
    s = await cmd(hub, "audio_settings", op="get")
    assert s == {"start_volume": None, "max_volume": 100, "delay_ms": {}, "volumes": {}}
    r = await cmd(hub, "volume", op="set", value=80)
    assert r["level"] == 80


async def test_the_ceiling_caps_set_and_step(hub: HubContext, audio: FakeAudio) -> None:
    await cmd(hub, "audio_settings", op="set", max_volume=60)
    assert (await cmd(hub, "volume", op="set", value=90))["level"] == 60
    audio.level = 58
    assert (await cmd(hub, "volume", op="step", value=5))["level"] == 60


async def test_lowering_the_ceiling_lowers_a_louder_volume(hub: HubContext, audio: FakeAudio) -> None:
    audio.level = 90
    await cmd(hub, "audio_settings", op="set", max_volume=70)
    assert audio.level == 70


async def test_a_ceiling_above_100_allows_boosting_but_never_past_150() -> None:
    with pytest.raises(ValueError):
        m.AudioSettingsArgs(op="set", max_volume=151)
    assert m.AudioSettingsArgs(op="set", max_volume=130).max_volume == 130


async def test_the_start_volume_is_applied_at_boot_once(hub: HubContext, audio: FakeAudio) -> None:
    await cmd(hub, "audio_settings", op="set", start_volume=25)
    audio.level = 80
    s = svc(hub)
    task = asyncio.create_task(s._loop())
    await asyncio.sleep(0.05)
    task.cancel()
    assert audio.level == 25
    await cmd(hub, "audio_settings", op="set", clear_start_volume=True)
    assert (await cmd(hub, "audio_settings", op="get"))["start_volume"] is None


async def test_each_output_remembers_its_volume_and_gets_it_back(hub: HubContext, audio: FakeAudio) -> None:
    await svc(hub).poll_once()  # first poll: HDMI is the default
    await cmd(hub, "volume", op="set", value=40)  # on HDMI
    await cmd(hub, "audio_output", op="set", sink_id="71")  # the Bluetooth speaker
    await cmd(hub, "volume", op="set", value=15)
    await cmd(hub, "audio_output", op="set", sink_id="52")  # back to HDMI
    assert audio.level == 40, "HDMI is back at its own volume, not the speaker's 15"
    await cmd(hub, "audio_output", op="set", sink_id="71")
    assert audio.level == 15


async def test_a_speaker_that_becomes_the_default_by_itself_gets_its_volume(hub: HubContext, audio: FakeAudio) -> None:
    await svc(hub).poll_once()
    await cmd(hub, "volume", op="set", value=40)
    audio.sink_list = [type(s)(s.id, s.name, s.id == "71") for s in audio.sink_list]  # WirePlumber switched, nobody asked
    audio.level = 100  # a speaker's own level is often full
    await svc(hub).poll_once()  # the hub notices the new default
    await cmd(hub, "volume", op="set", value=100)  # remembered for the speaker
    audio.sink_list = [type(s)(s.id, s.name, s.id == "52") for s in audio.sink_list]
    await svc(hub).poll_once()
    assert audio.level == 40


async def test_delay_is_per_output_validated_and_reaches_mpv(hub: HubContext, audio: FakeAudio) -> None:
    player = hub.backends.player
    assert isinstance(player, FakePlayer)
    await svc(hub).poll_once()
    await player.start("https://example.org/a.mp4", types.SimpleNamespace(start=None))  # type: ignore[arg-type]
    await cmd(hub, "audio_settings", op="set", delay_ms=250)  # for the current output, HDMI
    assert ("command", ("set_property", "audio-delay", 0.25)) in [(n, a) for n, a in player.calls[-3:]]
    await cmd(hub, "audio_output", op="set", sink_id="71")
    assert player.calls[-1][1] == ("set_property", "audio-delay", 0.0), "the speaker has no delay of its own yet"
    await cmd(hub, "audio_settings", op="set", delay_ms=-100)
    assert player.calls[-1][1] == ("set_property", "audio-delay", -0.1)
    s = await cmd(hub, "audio_settings", op="get")
    assert s["delay_ms"] == {"HDMI": 250, "Fake Bluetooth Headphones": -100}
    for bad in (1001, -501):
        with pytest.raises(m.ApiError) as e:
            await cmd(hub, "audio_settings", op="set", delay_ms=bad)
        assert e.value.code == "invalid_args"
    await player.stop()


async def test_the_delay_is_applied_when_playback_starts(hub: HubContext, audio: FakeAudio) -> None:
    player = hub.backends.player
    assert isinstance(player, FakePlayer)
    await svc(hub).poll_once()
    await cmd(hub, "audio_settings", op="set", output="HDMI", delay_ms=300)
    player.tick_s = 0.01
    player.start_delay_s = 0.01
    await cmd(hub, "play", url="https://example.org/film.mp4", mode="now")
    await asyncio.sleep(0.2)
    assert ("command", ("set_property", "audio-delay", 0.3)) in player.calls
    await player.stop()


async def test_settings_survive_a_restart(hub: HubContext, audio: FakeAudio) -> None:
    await svc(hub).poll_once()
    await cmd(hub, "audio_settings", op="set", max_volume=80, start_volume=30, output="HDMI", delay_ms=120)
    await cmd(hub, "volume", op="set", value=50)
    again = AudioService(hub)
    assert again.settings.max_volume == 80 and again.settings.start_volume == 30
    assert again.settings.delay_ms == {"HDMI": 120} and again.settings.volumes == {"HDMI": 50}


async def test_a_zero_delay_removes_the_entry(hub: HubContext, audio: FakeAudio) -> None:
    await svc(hub).poll_once()
    await cmd(hub, "audio_settings", op="set", output="HDMI", delay_ms=100)
    await cmd(hub, "audio_settings", op="set", output="HDMI", delay_ms=0)
    assert (await cmd(hub, "audio_settings", op="get"))["delay_ms"] == {}


async def test_the_test_sound_plays_through_one_fixed_mpv_command(hub: HubContext, audio: FakeAudio) -> None:
    from pitv_hub.backends.fake import FakeProcess

    assert isinstance(hub.backends.process, FakeProcess)
    await cmd(hub, "audio_settings", op="test")
    runs = hub.backends.process.called("run")
    assert runs and runs[-1][0][0] == "mpv" and "av://lavfi:sine=frequency=880:duration=0.5" in runs[-1][0]
