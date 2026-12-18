"""E16-S02: Bluetooth pairing from the phone. Parsers on output captured from the Pi; the service on the fake backend."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest

from pitv_hub.api import models as m
from pitv_hub.api.auth import ADMIN_PRINCIPAL
from pitv_hub.api.commands import CommandContext
from pitv_hub.app import HubContext
from pitv_hub.backends.base import BluetoothError, BtDevice, RunResult
from pitv_hub.backends.bluetooth import BluezCtlBackend, explain_failure, parse_devices, parse_info, parse_powered
from pitv_hub.backends.fake import FakeBluetooth, FakeProcess
from pitv_hub.services import bluetooth as bt_service

DATA = Path(__file__).parent / "data"
SPEAKER = "AA:BB:CC:00:00:02"
NEW = "AA:BB:CC:DD:EE:01"


def test_parse_devices_reads_address_and_name_and_ignores_noise() -> None:
    text = "\x1b[0;92mNEW\x1b[0m something\n" + (DATA / "bluetoothctl_devices.txt").read_text()
    assert parse_devices(text) == [
        ("AA:BB:CC:00:00:04", "AA-BB-CC-00-00-04"),
        ("AA:BB:CC:00:00:03", "Fridge"),
        (SPEAKER, "Example Speaker-0001"),
    ]


def test_a_speaker_is_audio_paired_trusted_and_connected() -> None:
    d = parse_info((DATA / "bluetoothctl_info_speaker.txt").read_text(), SPEAKER)
    assert d == BtDevice(SPEAKER, "Example Speaker-0001", audio=True, paired=True, connected=True, trusted=True)


def test_a_fridge_is_not_an_audio_device() -> None:
    d = parse_info((DATA / "bluetoothctl_info_fridge.txt").read_text(), "AA:BB:CC:00:00:03")
    assert d is not None and not d.audio and not d.paired


def test_audio_is_recognised_by_class_or_icon_without_uuids() -> None:
    by_class = parse_info(
        "Device AA:BB:CC:DD:EE:02 (public)\n\tName: Buds\n\tClass: 0x00240404 (2360324)\n\tPaired: no\n", "AA:BB:CC:DD:EE:02"
    )
    by_icon = parse_info("Device AA:BB:CC:DD:EE:03 (public)\n\tName: Cans\n\tIcon: audio-headphones\n", "AA:BB:CC:DD:EE:03")
    phone = parse_info("Device AA:BB:CC:DD:EE:04 (public)\n\tName: Phone\n\tClass: 0x005a020c (5898764)\n", "AA:BB:CC:DD:EE:04")
    assert by_class is not None and by_class.audio
    assert by_icon is not None and by_icon.audio
    assert phone is not None and not phone.audio


def test_info_for_an_unknown_address_is_none() -> None:
    assert parse_info("Device AA:BB:CC:DD:EE:05 not available\n", "AA:BB:CC:DD:EE:05") is None
    assert parse_info("", "AA:BB:CC:DD:EE:05") is None


def test_powered_flag() -> None:
    assert parse_powered("Controller X\n\tPowered: yes\n")
    assert not parse_powered("Controller X\n\tPowered: no\n")


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("Failed to pair: org.bluez.Error.ConnectionAttemptFailed", "not_in_pairing_mode"),
        ("Failed to pair: org.bluez.Error.AuthenticationFailed", "refused"),
        ("Failed to pair: org.bluez.Error.AuthenticationRejected", "refused"),
        ("Device AA:BB:CC:DD:EE:01 not available", "out_of_range"),
        ("Failed to pair: org.bluez.Error.InProgress", "busy"),
        ("No default controller available", "no_adapter"),
        ("something odd", "failed"),
    ],
)
def test_failures_are_explained_in_plain_words(text: str, reason: str) -> None:
    err = explain_failure(text)
    assert err.reason == reason and str(err) and "0000" not in str(err)


class Scripted(FakeProcess):
    """A process backend answering bluetoothctl calls from a table of (argv tail) -> output."""

    def __init__(self, answers: dict[str, str]) -> None:
        super().__init__()
        self.answers = answers
        self.argvs: list[list[str]] = []

    async def run(self, argv: Any, **kw: Any) -> RunResult:  # type: ignore[override]
        self.argvs.append(list(argv))
        tail = " ".join(a for a in argv[1:] if a not in ("--agent", "NoInputNoOutput"))
        return RunResult(0, self.answers.get(tail, ""))


async def test_the_real_backend_lists_devices_asks_info_once_per_unpaired_device_and_uses_argv_lists() -> None:
    proc = Scripted(
        {
            "devices": (DATA / "bluetoothctl_devices.txt").read_text(),
            f"info {SPEAKER}": (DATA / "bluetoothctl_info_speaker.txt").read_text(),
            "info AA:BB:CC:00:00:03": (DATA / "bluetoothctl_info_fridge.txt").read_text(),
            "info AA:BB:CC:00:00:04": "Device AA:BB:CC:00:00:04 (random)\n\tName: x\n\tPaired: no\n",
        }
    )
    b = BluezCtlBackend(proc)
    first = await b.devices()
    assert [d.address for d in first if d.audio] == [SPEAKER]
    infos_first = [a for a in proc.argvs if a[1] == "info"]
    await b.devices()
    infos_second = [a for a in proc.argvs if a[1] == "info"][len(infos_first) :]
    assert [a[2] for a in infos_second] == [SPEAKER], "only the paired device is asked again"
    assert all(isinstance(a, list) and a[0] == "bluetoothctl" for a in proc.argvs)


async def test_pair_trusts_and_a_failed_pair_raises_the_reason() -> None:
    ok = Scripted({f"pair {NEW}": "Attempting to pair\nPairing successful\n"})
    await BluezCtlBackend(ok).pair(NEW)
    assert ["bluetoothctl", "trust", NEW] in ok.argvs
    assert ok.argvs[0][:3] == ["bluetoothctl", "--agent", "NoInputNoOutput"]
    bad = Scripted({f"pair {NEW}": "Failed to pair: org.bluez.Error.ConnectionAttemptFailed\n"})
    with pytest.raises(BluetoothError) as e:
        await BluezCtlBackend(bad).pair(NEW)
    assert e.value.reason == "not_in_pairing_mode"
    assert ["bluetoothctl", "trust", NEW] not in bad.argvs


# ------------------------------------------------------------------------------------------------------------ service


@pytest.fixture
def bt(hub: HubContext) -> FakeBluetooth:
    assert isinstance(hub.backends.bluetooth, FakeBluetooth)
    hub.backends.bluetooth.nearby = {NEW: BtDevice(NEW, "New Speaker", audio=True)}
    hub.backends.bluetooth.known = {SPEAKER: BtDevice(SPEAKER, "Xiaomi", audio=True, paired=True, trusted=True)}
    hub.backends.bluetooth.known["11:22:33:44:55:66"] = BtDevice("11:22:33:44:55:66", "A phone", audio=False)
    return hub.backends.bluetooth


async def cmd(hub: HubContext, **args: Any) -> dict[str, Any]:
    return await hub.commands.dispatch("bluetooth", args, CommandContext(hub=hub, principal=ADMIN_PRINCIPAL, session="s"))


async def test_the_list_offers_audio_devices_only_connected_first(hub: HubContext, bt: FakeBluetooth) -> None:
    bt.known[SPEAKER] = BtDevice(SPEAKER, "Xiaomi", audio=True, paired=True, connected=True)
    s = await cmd(hub, op="list")
    assert [d["address"] for d in s["devices"]] == [SPEAKER]
    assert s["available"] is True and s["scanning"] is False


async def test_scan_finds_a_new_speaker_and_publishes_the_list(hub: HubContext, bt: FakeBluetooth) -> None:
    q = hub.bus.subscribe()
    s = await cmd(hub, op="scan")
    assert s["scanning"] is True and bt.scan_seconds == bt_service.SCAN_SECONDS == 60
    assert NEW in [d["address"] for d in s["devices"]]
    assert len(q) >= 1, "the list went out as an event"
    await cmd(hub, op="stop_scan")
    assert bt.scanning is False


async def test_pair_stops_the_scan_pairs_and_connects(hub: HubContext, bt: FakeBluetooth) -> None:
    await cmd(hub, op="scan")
    s = await cmd(hub, op="pair", address=NEW)
    assert ("stop_scan", ()) in bt.calls
    d = {x["address"]: x for x in s["devices"]}[NEW]
    assert d["paired"] and d["connected"] and d["trusted"]
    assert s["pairing"] is None


async def test_a_failed_pair_says_why_and_never_leaves_pairing_set(hub: HubContext, bt: FakeBluetooth) -> None:
    await cmd(hub, op="scan")
    bt.fail = BluetoothError("not_in_pairing_mode", "Put it in pairing mode.")
    with pytest.raises(m.ApiError) as e:
        await cmd(hub, op="pair", address=NEW)
    assert e.value.code == "bluetooth_failed" and e.value.details == {"reason": "not_in_pairing_mode"}
    assert (await cmd(hub, op="list"))["pairing"] is None
    assert hub.bluetooth_service is not None and hub.bluetooth_service._last is not None
    assert hub.bluetooth_service._last.pairing is None, "the event the phones saw was cleared too"


async def test_connect_disconnect_forget(hub: HubContext, bt: FakeBluetooth) -> None:
    await cmd(hub, op="list")
    assert (await cmd(hub, op="connect", address=SPEAKER))["devices"][0]["connected"] is True
    assert (await cmd(hub, op="disconnect", address=SPEAKER))["devices"][0]["connected"] is False
    assert (await cmd(hub, op="forget", address=SPEAKER))["devices"] == []


@pytest.mark.parametrize("address", [None, "", "not an address", "AA:BB:CC:DD:EE:99", "AA:BB:CC:00:00:02; reboot", "11:22:33:44:55:66"])
async def test_an_address_must_come_from_the_list(hub: HubContext, bt: FakeBluetooth, address: str | None) -> None:
    await cmd(hub, op="list")
    with pytest.raises(m.ApiError) as e:
        await cmd(hub, op="connect", address=address)
    assert e.value.code == "not_found"
    assert not [c for c in bt.calls if c[0] == "connect"]


async def test_only_one_pairing_at_a_time(hub: HubContext, bt: FakeBluetooth) -> None:
    await cmd(hub, op="scan")
    gate = asyncio.Event()
    original = bt.pair

    async def slow(address: str) -> None:
        await gate.wait()
        await original(address)

    bt.pair = slow  # type: ignore[method-assign]
    first = asyncio.create_task(cmd(hub, op="pair", address=NEW))
    await asyncio.sleep(0.02)
    with pytest.raises(m.ApiError) as e:
        await cmd(hub, op="connect", address=SPEAKER)
    assert e.value.code == "busy"
    gate.set()
    await first


async def test_a_pairing_that_hangs_times_out(hub: HubContext, bt: FakeBluetooth, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(bt_service, "PAIR_TIMEOUT_S", 0.05)
    await cmd(hub, op="scan")

    async def never(_a: str) -> None:
        await asyncio.sleep(5)

    bt.pair = never  # type: ignore[method-assign]
    with pytest.raises(m.ApiError) as e:
        await cmd(hub, op="pair", address=NEW)
    assert e.value.details == {"reason": "timeout"}


async def test_the_scan_stops_when_the_last_client_leaves(hub: HubContext, bt: FakeBluetooth) -> None:
    await cmd(hub, op="scan")
    assert hub.bluetooth_service is not None
    await hub.bluetooth_service.session_closed(None)  # no sessions are registered in this test: the last one left
    assert bt.scanning is False


async def test_no_adapter_is_a_clear_error_and_the_list_is_empty(hub: HubContext, bt: FakeBluetooth) -> None:
    bt.ready = False
    s = await cmd(hub, op="list")
    assert s["available"] is False and s["devices"] == []
    with pytest.raises(m.ApiError) as e:
        await cmd(hub, op="scan")
    assert e.value.details == {"reason": "no_adapter"}


async def test_nothing_polls_while_nobody_scans(hub: HubContext, bt: FakeBluetooth) -> None:
    await cmd(hub, op="list")
    assert hub.bluetooth_service is not None and hub.bluetooth_service._poll is None
