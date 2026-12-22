from __future__ import annotations

from pathlib import Path

import pytest

from pitv_hub.backends.system import (
    SystemctlSystem,
    parse_active_ssid,
    parse_display_mode,
    parse_meminfo,
    parse_throttled,
    parse_version,
    parse_wireless_dbm,
)

# Formats captured on a Raspberry Pi 5 / Trixie (network name and TV model replaced).
WIRELESS = """Inter-| sta-|   Quality        |   Discarded packets               | Missed | WE
 face | tus | link level noise |  nwid  crypt   frag  retry   misc | beacon | 22
 wlan0: 0000   47.  -63.  -256        0      0      0     14      0        0
"""
NMCLI = "no:Neighbour:30\nyes:HomeNet:58\n"
RANDR = """HDMI-A-2 "Vendor Model (HDMI-A-2)"
  Enabled: yes
  Modes:
    1920x1080 px, 60.000000 Hz (preferred, current)
    1920x1080 px, 50.000000 Hz
"""
MEMINFO = "MemTotal:        4141320 kB\nMemFree:         1500000 kB\nMemAvailable:    3500000 kB\n"


def test_parsers_on_captured_output() -> None:
    assert parse_wireless_dbm(WIRELESS) == -63
    assert parse_wireless_dbm("Inter-| sta-\n face | tus\n") is None
    assert parse_active_ssid(NMCLI) == "HomeNet"
    assert parse_active_ssid("no:Other:20\n") is None
    assert parse_active_ssid("yes:Cafe\\: Guest:70\n") == "Cafe: Guest"
    assert parse_display_mode(RANDR) == "1920x1080@60"
    assert parse_throttled("throttled=0x50005\n") == "0x50005"
    assert parse_meminfo(MEMINFO) == {"total_mb": 4044, "used_mb": 627}
    assert parse_meminfo("nonsense") is None
    assert parse_version("mpv v0.40.0 Copyright") == "0.40.0"
    assert parse_version("deno 2.9.8 (stable, release)") == "2.9.8"
    assert parse_version("") is None


class _Run:
    def __init__(self, outputs: dict[str, str]) -> None:
        self.outputs, self.calls = outputs, []

    async def run(self, argv, *, timeout, env=None, cwd=None, max_output=4096):  # type: ignore[no-untyped-def]
        from pitv_hub.backends.base import RunResult

        self.calls.append(list(argv))
        out = self.outputs.get(argv[0])
        return RunResult(0 if out is not None else 127, out or "")


async def test_status_assembles_fields_and_survives_missing_tools() -> None:
    proc = _Run({"hostname": "192.168.1.5 fe80::1\n", "nmcli": NMCLI, "vcgencmd": "throttled=0x0\n", "mpv": "mpv v0.40.0"})
    status = await SystemctlSystem(proc).status()  # type: ignore[arg-type]
    assert status["ips"] == ["192.168.1.5", "fe80::1"]
    assert status["throttled"] == "0x0"
    assert status["versions"] == {"mpv": "0.40.0"}  # yt-dlp / deno missing -> left out, no failure
    assert "display" not in status
    assert len(status["load"]) == 3


async def test_power_commands_use_systemctl_argv_without_a_shell() -> None:
    proc = _Run({})
    system = SystemctlSystem(proc)  # type: ignore[arg-type]
    await system.reboot()
    await system.shutdown()
    await system.restart_hub()
    assert proc.calls[0] == ["systemctl", "reboot"]
    assert proc.calls[1] == ["systemctl", "poweroff"]
    assert proc.calls[2][:3] == ["systemd-run", "--user", "--on-active=1"] and proc.calls[2][-1] == "pitv-hub.service"


async def test_the_mpv_version_is_the_one_the_hub_plays_with(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Found on the Pi: the status said 0.40.0 (the system mpv) while the hub played with its own 0.42 (ADR-021)."""
    own = str(tmp_path / "bin" / "mpv")
    monkeypatch.setenv("PITV_MPV", own)
    proc = _Run({"mpv": "mpv v0.40.0", own: "mpv v0.42.0"})
    status = await SystemctlSystem(proc).status()  # type: ignore[arg-type]
    assert status["versions"] == {"mpv": "0.42.0"}
