"""mDNS advertisement via python-zeroconf (fake/dev hub only; on the Pi Avahi publishes, ADR-007)."""

from __future__ import annotations

import logging
import socket
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .app import HubContext

log = logging.getLogger("pitv.mdns")

SERVICE_TYPE = "_pitv._tcp.local."


def lan_ip() -> str:
    """Best-effort LAN address of this machine (no packet is actually sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return str(s.getsockname()[0])
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


class Advertiser:
    def __init__(self, hub: HubContext, port: int, ip: str | None = None) -> None:
        self._hub = hub
        self._port = port
        self._ip = ip or lan_ip()
        self._zc: object | None = None
        self._info: object | None = None

    async def start(self) -> None:
        from zeroconf import ServiceInfo
        from zeroconf.asyncio import AsyncZeroconf

        info = self._hub.info()
        name = info.name
        service = ServiceInfo(
            SERVICE_TYPE,
            f"{name}.{SERVICE_TYPE}",
            addresses=[socket.inet_aton(self._ip)],
            port=self._port,
            properties={"id": info.id, "api": str(info.api), "ver": info.version},
            server=f"{socket.gethostname().split('.')[0]}.local.",
        )
        zc = AsyncZeroconf()
        await zc.async_register_service(service)
        self._zc, self._info = zc, service
        log.info("advertising _pitv._tcp", extra={"hub_name": name, "ip": self._ip, "port": self._port})

    async def stop(self) -> None:
        from zeroconf import ServiceInfo
        from zeroconf.asyncio import AsyncZeroconf

        zc, info = self._zc, self._info
        if isinstance(zc, AsyncZeroconf) and isinstance(info, ServiceInfo):
            await zc.async_unregister_service(info)
            await zc.async_close()
        self._zc = self._info = None
