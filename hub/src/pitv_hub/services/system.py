"""System status and power operations (E02 minimal; E07 extends: CEC, display modes, ...)."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

from .. import __version__
from ..api import models as m
from ..api.commands import CommandContext

if TYPE_CHECKING:
    from ..app import HubContext


async def get_status(hub: HubContext) -> m.SystemStatus:
    raw: dict[str, Any] = await hub.backends.system.status()
    raw.setdefault("uptime_s", int(time.monotonic() - hub.started_monotonic))
    return m.SystemStatus(hub_version=__version__, **raw)


async def handle_system(ctx: CommandContext, args: m.SystemArgs) -> dict[str, Any]:
    hub = ctx.hub
    if args.op == "status":
        return (await get_status(hub)).model_dump(mode="json")
    if not args.confirm:
        raise m.ApiError("invalid_args", f"{args.op} requires confirm=true")
    backend = hub.backends.system
    if args.op == "reboot":
        await backend.reboot()
    elif args.op == "shutdown":
        await backend.shutdown()
    else:
        await backend.restart_hub()
    return {}
