"""BluezCtlBackend (E16-S02): Bluetooth through ``bluetoothctl``, one process per step (ADR-019).

Why the CLI and not D-Bus: no new dependency and nothing running while nobody scans (the Pi-light rule); a normal user can talk to BlueZ
(the hub runs as the desktop user). Parsing is in pure functions, tested on output captured from the Pi.
Every argument is an argv element; addresses are validated before they get here.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re

from .base import BluetoothError, BtDevice, ProcessBackend

log = logging.getLogger("pitv.bluetooth")

ADDRESS_RE = re.compile(r"(?:[0-9A-F]{2}:){5}[0-9A-F]{2}")
_DEVICE_LINE = re.compile(r"^Device ((?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}) (.*)$")
_ANSI = re.compile(r"\x1b\[[0-9;]*m|\[[0-9;]*m")
TIMEOUT_S = 5.0
PAIR_TIMEOUT_S = 35.0
CONNECT_TIMEOUT_S = 20.0
_AUDIO_SINK = "0000110b"


def strip_ansi(text: str) -> str:
    return _ANSI.sub("", text).replace("\r", "")


def parse_devices(output: str) -> list[tuple[str, str]]:
    """``bluetoothctl devices`` -> (address, name) pairs; anything that is not a device line is ignored."""
    found: list[tuple[str, str]] = []
    for line in strip_ansi(output).splitlines():
        m = _DEVICE_LINE.match(line.strip())
        if m:
            found.append((m.group(1).upper(), m.group(2).strip()))
    return found


def parse_info(output: str, address: str, fallback_name: str = "") -> BtDevice | None:
    """``bluetoothctl info <addr>`` -> a device; ``None`` when BlueZ does not know the address."""
    text = strip_ansi(output)
    if "not available" in text and "Device" not in text.split("\n", 1)[0].replace("not available", ""):
        return None
    fields: dict[str, str] = {}
    uuids: list[str] = []
    for line in text.splitlines():
        key, sep, value = line.strip().partition(": ")
        if not sep:
            continue
        if key == "UUID":
            uuids.append(value.lower())
        else:
            fields.setdefault(key, value.strip())
    if not fields and not uuids:
        return None
    name = fields.get("Alias") or fields.get("Name") or fallback_name or address
    major_audio = False
    cls = fields.get("Class", "")
    if cls.startswith("0x"):
        with contextlib.suppress(ValueError):
            major_audio = (int(cls.split()[0], 16) >> 8) & 0x1F == 4
    audio = any(_AUDIO_SINK in u for u in uuids) or major_audio or fields.get("Icon", "").startswith("audio-")
    return BtDevice(
        address=address.upper(),
        name=name,
        audio=audio,
        paired=fields.get("Paired") == "yes",
        connected=fields.get("Connected") == "yes",
        trusted=fields.get("Trusted") == "yes",
    )


def parse_powered(show_output: str) -> bool:
    return any(line.strip() == "Powered: yes" for line in strip_ansi(show_output).splitlines())


def explain_failure(output: str) -> BluetoothError:
    """Turn bluetoothctl's failure text into a reason and a sentence for the user. Never echoes PINs."""
    text = strip_ansi(output)
    low = text.lower()
    if "no default controller" in low or "org.bluez.error.notready" in low:
        return BluetoothError("no_adapter", "No Bluetooth adapter is ready on the Pi.")
    if "not available" in low or "org.bluez.error.doesnotexist" in low:
        return BluetoothError("out_of_range", "The device was not found. Move it closer and scan again.")
    if "connectionattemptfailed" in low or "page timeout" in low or "hostisdown" in low:
        return BluetoothError("not_in_pairing_mode", "The device did not answer. Put it in pairing mode and try again.")
    if "authentication" in low or "passkey" in low or "pin" in low:
        return BluetoothError(
            "refused", "The device refused to pair. Put it in pairing mode; some devices need a PIN, which Pi TV cannot enter."
        )
    if "inprogress" in low:
        return BluetoothError("busy", "Bluetooth is busy with another step. Try again in a moment.")
    if "timed out" in low or "timeout" in low:
        return BluetoothError("timeout", "The device took too long to answer.")
    return BluetoothError("failed", "Bluetooth could not do that.")


class BluezCtlBackend:
    def __init__(self, process: ProcessBackend, binary: str = "bluetoothctl") -> None:
        self._p = process
        self._bin = binary
        self._scan: asyncio.subprocess.Process | None = None
        self._cache: dict[str, BtDevice] = {}

    async def _run(self, *args: str, timeout: float = TIMEOUT_S, agent: bool = False) -> tuple[int, str]:
        argv = [self._bin, *(("--agent", "NoInputNoOutput") if agent else ()), *args]
        res = await self._p.run(argv, timeout=timeout, max_output=16384)
        return res.exit_code, res.output

    async def adapter_ready(self) -> bool:
        try:
            code, out = await self._run("show")
        except Exception as exc:
            log.debug("bluetoothctl unavailable: %s", exc)
            return False
        return code == 0 and parse_powered(out)

    # ---------------------------------------------------------------- scan
    @property
    def scanning(self) -> bool:
        return self._scan is not None and self._scan.returncode is None

    async def start_scan(self, seconds: int) -> None:
        if self.scanning:
            return
        try:
            self._scan = await asyncio.create_subprocess_exec(
                self._bin, "--timeout", str(int(seconds)), "scan", "on",
                stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
            )  # fmt: skip
        except OSError as exc:
            raise BluetoothError("no_adapter", "bluetoothctl is not available on this machine.") from exc

    async def stop_scan(self) -> None:
        proc, self._scan = self._scan, None
        if proc is None or proc.returncode is not None:
            return
        proc.terminate()
        with contextlib.suppress(TimeoutError, ProcessLookupError):
            await asyncio.wait_for(proc.wait(), 3)
        if proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()

    # ------------------------------------------------------------- devices
    async def devices(self) -> list[BtDevice]:
        code, out = await self._run("devices")
        if code != 0:
            return []
        listed = parse_devices(out)
        known = {a for a, _ in listed}
        for gone in set(self._cache) - known:
            del self._cache[gone]
        result: list[BtDevice] = []
        for address, name in listed:
            cached = self._cache.get(address)
            if cached is None or cached.paired or cached.connected:  # what is paired or connected can change; the rest is static
                _, info = await self._run("info", address)
                dev = parse_info(info, address, name)
                if dev is None:
                    continue
                self._cache[address] = dev
                cached = dev
            result.append(cached)
        return result

    # ------------------------------------------------------------ actions
    async def pair(self, address: str) -> None:
        code, out = await self._run("pair", address, timeout=PAIR_TIMEOUT_S, agent=True)
        if code != 0 or ("Pairing successful" not in out and "AlreadyExists" not in out):
            raise explain_failure(out)
        await self._run("trust", address)  # a trusted speaker reconnects by itself
        self._cache.pop(address.upper(), None)

    async def connect(self, address: str) -> None:
        code, out = await self._run("connect", address, timeout=CONNECT_TIMEOUT_S)
        if code != 0 or "Connection successful" not in out:
            raise explain_failure(out)
        self._cache.pop(address.upper(), None)

    async def disconnect(self, address: str) -> None:
        code, out = await self._run("disconnect", address)
        if code != 0 and "Successful disconnected" not in out:
            raise explain_failure(out)
        self._cache.pop(address.upper(), None)

    async def forget(self, address: str) -> None:
        code, out = await self._run("remove", address)
        if code != 0 and "removed" not in out.lower():
            raise explain_failure(out)
        self._cache.pop(address.upper(), None)
