"""E10-S12 hub side: the TV's brand and model from EDID, and the infrared code set saved on the hub."""

from __future__ import annotations

from typing import Any

import pytest

from pitv_hub.api import models as m
from pitv_hub.api.auth import ADMIN_PRINCIPAL
from pitv_hub.api.commands import CommandContext
from pitv_hub.app import HubContext
from pitv_hub.backends.display import SysfsDisplay
from pitv_hub.backends.fake import FakeCec, FakeDisplay
from pitv_hub.edid import parse_edid

HEADER = bytes([0, 255, 255, 255, 255, 255, 255, 0])


def make_edid(maker: str, name: str | None) -> bytes:
    """A 128-byte EDID block with the manufacturer ID and (optionally) a monitor-name descriptor."""
    n = [ord(c) - ord("A") + 1 for c in maker]
    word = (n[0] << 10) | (n[1] << 5) | n[2]
    block = bytearray(128)
    block[:8] = HEADER
    block[8], block[9] = word >> 8, word & 255
    if name is not None:
        d = bytearray(18)
        d[3] = 0xFC
        text = (name + "\n").ljust(13).encode()
        d[5:18] = text[:13]
        block[72:90] = d  # the second descriptor slot
    return bytes(block)


@pytest.mark.parametrize(
    ("maker", "name"),
    [("PHL", "PHILIPS 55PUS"), ("SAM", "SAMSUNG"), ("GSM", "LG TV SSCR2"), ("SNY", "SONY TV"), ("TCL", None)],
)
def test_the_manufacturer_id_and_monitor_name_are_read(maker: str, name: str | None) -> None:
    ident = parse_edid(make_edid(maker, name))
    assert ident is not None and ident.manufacturer == maker and ident.model == name


@pytest.mark.parametrize("data", [None, b"", b"\x00" * 128, b"\x00\xff" * 4, HEADER + b"\x00" * 20])
def test_a_missing_or_garbled_edid_is_no_identity(data: bytes | None) -> None:
    assert parse_edid(data) is None


def test_sysfs_display_reads_the_connected_hdmi_port(tmp_path: Any) -> None:
    for port, status, edid in (("card1-HDMI-A-1", "disconnected", b""), ("card1-HDMI-A-2", "connected", make_edid("PHL", "TV"))):
        (tmp_path / port).mkdir()
        (tmp_path / port / "status").write_text(status + "\n")
        (tmp_path / port / "edid").write_bytes(edid)
    import asyncio

    assert parse_edid(asyncio.run(SysfsDisplay(tmp_path).edid())) == parse_edid(make_edid("PHL", "TV"))
    assert asyncio.run(SysfsDisplay(tmp_path / "nowhere").edid()) is None


async def cmd(hub: HubContext, **args: Any) -> dict[str, Any]:
    return await hub.commands.dispatch("tv", args, CommandContext(hub=hub, principal=ADMIN_PRINCIPAL, session="s"))


async def test_status_reports_brand_and_model_with_or_without_cec(hub: HubContext) -> None:
    assert isinstance(hub.backends.display, FakeDisplay) and isinstance(hub.backends.cec, FakeCec)
    hub.backends.display.data = make_edid("PHL", "PHILIPS 55PUS")
    hub.backends.cec._available = False
    s = await cmd(hub, op="status")
    assert (s["brand"], s["model"], s["cec_available"]) == ("PHL", "PHILIPS 55PUS", False)
    hub.backends.cec._available = True
    assert (await cmd(hub, op="status"))["cec_available"] is True


async def test_a_tv_without_readable_edid_has_null_brand_and_model(hub: HubContext) -> None:
    s = await cmd(hub, op="status")
    assert s["brand"] is None and s["model"] is None and s["ir"] is None


async def test_ir_set_saves_the_choice_in_the_state_dir_and_ir_clear_forgets_it(hub: HubContext) -> None:
    s = await cmd(hub, op="ir_set", set_id="philips-rc5", table_version=1)
    assert s["ir"] == {"set_id": "philips-rc5", "table_version": 1, "pronto": None}
    assert (hub.config.state_dir / "tv-ir.json").exists()
    assert hub.state.snapshot().tv.ir is not None, "published to every client"
    assert (await cmd(hub, op="status"))["ir"]["set_id"] == "philips-rc5", "kept"
    assert (await cmd(hub, op="ir_clear"))["ir"] is None
    assert not (hub.config.state_dir / "tv-ir.json").exists()


async def test_ir_set_with_a_pronto_code(hub: HubContext) -> None:
    code = "0000 006D 0022 0002 0155 00AA 0015 0015"
    s = await cmd(hub, op="ir_set", pronto={"power": code})
    assert s["ir"]["pronto"] == {"power": code} and s["ir"]["set_id"] is None


@pytest.mark.parametrize(
    "args",
    [
        {},
        {"set_id": "ok"},  # no table_version
        {"set_id": "bad id!", "table_version": 1},
        {"set_id": "x", "table_version": 0},
        {"pronto": {}},
        {"pronto": {"volume": "0000 006D"}},
        {"pronto": {"power": "not hex"}},
        {"pronto": {"power": "0000 " * 400}},  # over 1 KB
        {"pronto": {"power_on": "0000 006D"}},  # a discrete on without an off
        {"set_id": "x", "table_version": 1, "pronto": {"power": "0000 006D"}},
    ],
)
async def test_ir_set_rejects_a_bad_shape(hub: HubContext, args: dict[str, Any]) -> None:
    with pytest.raises(m.ApiError) as e:
        await cmd(hub, op="ir_set", **args)
    assert e.value.code == "invalid_args"
    assert not (hub.config.state_dir / "tv-ir.json").exists()


async def test_ir_works_without_cec_and_cec_commands_still_say_unavailable(hub: HubContext) -> None:
    assert isinstance(hub.backends.cec, FakeCec)
    hub.backends.cec._available = False
    await cmd(hub, op="ir_set", set_id="nec-lg", table_version=1)
    with pytest.raises(m.ApiError) as e:
        await cmd(hub, op="wake")
    assert e.value.code == "unavailable"


async def test_the_tv_state_is_filled_at_startup_not_only_after_a_tv_command(hub: HubContext) -> None:
    """Found while building E10-S12: state.tv stayed at its defaults until someone sent a `tv` command, so a CEC TV looked CEC-less."""
    assert hub.audio_service is not None
    assert hub.state.snapshot().tv.cec_available is False
    await hub.audio_service.refresh_tv()
    assert hub.state.snapshot().tv.cec_available is True


async def test_a_cec_device_that_the_tv_never_answers_is_not_cec_available(hub: HubContext) -> None:
    """On the owner's Pi /dev/cec1 exists but the TV does not answer: clients must see "no CEC", not dead TV buttons."""
    assert isinstance(hub.backends.cec, FakeCec)
    hub.backends.cec.power = "unknown"
    s = await cmd(hub, op="status")
    assert s["cec_available"] is False
    hub.backends.cec.power = "standby"
    assert (await cmd(hub, op="status"))["cec_available"] is True, "it answered"
    hub.backends.cec.power = "unknown"
    assert (await cmd(hub, op="status"))["cec_available"] is True, "a TV that has answered keeps counting while it is slow"
