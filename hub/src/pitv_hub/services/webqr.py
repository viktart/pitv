"""Show the web client's address as a QR code on the TV (E15-S12, FR-WCL-09).

The code holds the address only: no pairing code, no token. A phone that opens it still has to pair with the code on the TV.
The canonical address is the host name the hub advertises over mDNS (it opened on both phones in the E15-S01 spike); the caption
under the code also gives the numeric address, for a network where ``.local`` names do not resolve.
"""

from __future__ import annotations

import socket
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .. import qr
from ..mdns import lan_ip

if TYPE_CHECKING:
    from ..app import HubContext

SHOW_SECONDS = 60


@dataclass(frozen=True)
class WebAddress:
    canonical: str  # what the QR code holds
    numeric: str | None  # the same page by IP address, shown as text only


def web_address(hub: HubContext) -> WebAddress:
    cfg = hub.config.bundle.config
    scheme = "https" if cfg.hub.tls else "http"
    port = hub.listen_port or cfg.hub.port
    host = socket.gethostname().split(".")[0]
    ip = lan_ip()
    return WebAddress(
        canonical=f"{scheme}://{host}.local:{port}/",
        numeric=None if ip.startswith("127.") else f"{scheme}://{ip}:{port}/",
    )


async def show_web_qr(hub: HubContext, seconds: int = SHOW_SECONDS) -> str:
    """Draw the QR code for the web client on the TV for `seconds`; returns the address it holds."""
    if not hub.config.bundle.config.web.enabled:
        raise RuntimeError("The web client is off (web.enabled: false)")
    address = web_address(hub)
    caption = address.canonical if address.numeric is None else f"{address.canonical}    or    {address.numeric}"
    await hub.backends.overlay.qr(qr.to_rows(qr.encode(address.canonical)), caption, seconds)
    return address.canonical
