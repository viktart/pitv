from __future__ import annotations

import asyncio
import uuid

import pytest

from pitv_hub.app import HubContext
from pitv_hub.mdns import SERVICE_TYPE, Advertiser


async def test_fake_hub_advertises_pitv_service_with_txt_records(hub: HubContext) -> None:
    """E02-S06 [fake]: `dns-sd -B _pitv._tcp` shows the same record on a real LAN."""
    from zeroconf.asyncio import AsyncZeroconf

    name = f"Pi TV test {uuid.uuid4().hex[:8]}"  # unique: a real hub on the same LAN also advertises "Pi TV"
    hub.config.bundle.config.hub.name = name
    adv = Advertiser(hub, port=18765, ip="127.0.0.1")
    try:
        await adv.start()
    except OSError as exc:
        pytest.skip(f"mDNS not available in this environment: {exc}")
    zc = AsyncZeroconf()
    try:
        info = None
        for _ in range(20):
            info = await zc.async_get_service_info(SERVICE_TYPE, f"{name}.{SERVICE_TYPE}", timeout=1000)
            if info:
                break
            await asyncio.sleep(0.2)
        if info is None:
            pytest.skip("mDNS multicast loopback not available here")
        assert info.port == 18765
        props = {k.decode(): v.decode() if v else "" for k, v in info.properties.items()}
        assert props == {"id": hub.config.hub_id, "api": "1", "ver": "0.1.0"}
    finally:
        await zc.async_close()
        await adv.stop()
