"""Bluetooth pairing from the phone (E16-S02): scan, pair, connect, disconnect, forget; audio devices only.

Nothing runs while nobody scans: no polling, no extra process. A scan lasts at most 60 s and ends when the last client leaves.
Addresses must come from the last list the hub produced, so no free-form text reaches a process.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from typing import TYPE_CHECKING, Any

from ..api import models as m
from ..api.commands import CommandContext
from ..backends.base import BluetoothError, BtDevice
from ..backends.bluetooth import ADDRESS_RE

if TYPE_CHECKING:
    from ..app import HubContext

log = logging.getLogger("pitv.bluetooth")

SCAN_SECONDS = 60
POLL_S = 2.0
PAIR_TIMEOUT_S = 45.0


def _model(d: BtDevice) -> m.BluetoothDevice:
    return m.BluetoothDevice(address=d.address, name=d.name, audio=d.audio, paired=d.paired, connected=d.connected, trusted=d.trusted)


def _order(d: m.BluetoothDevice) -> tuple[int, str]:
    return (0 if d.connected else 1 if d.paired else 2, d.name.lower())


class BluetoothService:
    def __init__(self, hub: HubContext) -> None:
        self.hub = hub
        self._known: set[str] = set()
        self._pairing: str | None = None
        self._lock = asyncio.Lock()  # one pairing or connect at a time
        self._poll: asyncio.Task[None] | None = None
        self._last: m.BluetoothState | None = None

    @property
    def _bt(self) -> Any:
        return self.hub.backends.bluetooth

    async def state(self) -> m.BluetoothState:
        ready = await self._bt.adapter_ready()
        devices: list[m.BluetoothDevice] = []
        if ready:
            try:
                devices = sorted((_model(d) for d in await self._bt.devices() if d.audio), key=_order)
            except Exception as exc:
                log.debug("listing Bluetooth devices failed: %s", exc)
        self._known = {d.address for d in devices}
        return m.BluetoothState(available=ready, scanning=self._bt.scanning, pairing=self._pairing, devices=devices)

    async def _publish(self) -> m.BluetoothState:
        state = await self.state()
        if state != self._last:
            self._last = state
            self.hub.bus.publish("bluetooth", state)
        return state

    def _address(self, a: m.BluetoothArgs) -> str:
        address = (a.address or "").strip().upper()
        if not ADDRESS_RE.fullmatch(address) or address not in self._known:
            raise m.ApiError("not_found", "That device is not in the list; scan again")
        return address

    @staticmethod
    def _failure(err: BluetoothError) -> m.ApiError:
        return m.ApiError("bluetooth_failed", str(err), details={"reason": err.reason})

    async def handle(self, _ctx: CommandContext, a: m.BluetoothArgs) -> dict[str, Any]:
        if a.op == "list":
            return (await self._publish()).model_dump(mode="json")
        if a.op == "scan":
            await self._start_scan()
            return (await self._publish()).model_dump(mode="json")
        if a.op == "stop_scan":
            await self.stop_scan()
            return (await self._publish()).model_dump(mode="json")
        if not self._known:
            await self.state()  # a phone that never listed: use what is there now
        address = self._address(a)
        if self._lock.locked():
            raise m.ApiError("busy", "Bluetooth is busy with another device")
        async with self._lock:
            self._pairing = address if a.op == "pair" else None
            await self._publish()
            try:
                await asyncio.wait_for(self._act(a.op, address), PAIR_TIMEOUT_S)
            except TimeoutError:
                raise self._failure(BluetoothError("timeout", "The device took too long to answer.")) from None
            except BluetoothError as err:
                raise self._failure(err) from err
            finally:
                self._pairing = None
                await self._publish()  # also after a failure: no phone may be left showing "Pairing…"
        return (await self._publish()).model_dump(mode="json")

    async def _act(self, op: str, address: str) -> None:
        if op == "pair":
            await self.stop_scan()  # BlueZ pairs more reliably when it is not discovering
            await self._bt.pair(address)
            await self._bt.connect(address)  # a freshly paired speaker is connected right away
        elif op == "connect":
            await self._bt.connect(address)
        elif op == "disconnect":
            await self._bt.disconnect(address)
        elif op == "forget":
            await self._bt.forget(address)

    # ----------------------------------------------------------------- scan
    async def _start_scan(self) -> None:
        if not await self._bt.adapter_ready():
            raise self._failure(BluetoothError("no_adapter", "No Bluetooth adapter is ready on the Pi."))
        try:
            await self._bt.start_scan(SCAN_SECONDS)
        except BluetoothError as err:
            raise self._failure(err) from err
        if self._poll is None or self._poll.done():
            self._poll = asyncio.create_task(self._watch_scan(), name="bluetooth-scan")

    async def _watch_scan(self) -> None:
        """While a scan runs, publish what turns up. Ends with the scan; nothing polls otherwise."""
        try:
            while self._bt.scanning:
                await self._publish()
                await asyncio.sleep(POLL_S)
        finally:
            with contextlib.suppress(Exception):
                await self._publish()

    async def stop_scan(self) -> None:
        await self._bt.stop_scan()
        task, self._poll = self._poll, None
        if task is not None and task is not asyncio.current_task():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    async def session_closed(self, _session: Any) -> None:
        if len(self.hub.sessions) == 0 and self._bt.scanning:
            await self.stop_scan()

    async def stop(self) -> None:
        await self.stop_scan()


def register(hub: HubContext) -> BluetoothService:
    svc = BluetoothService(hub)
    hub.commands.register("bluetooth", m.BluetoothArgs, svc.handle)
    hub.hooks.session_closed.append(svc.session_closed)
    hub.bluetooth_service = svc
    return svc
