"""Quick actions: user-defined (actions.yaml) and ``sys.*`` built-ins (E08-S02, S03).

Only entries from actions.yaml or the built-ins run; the network can never supply a command (FR-SEC-06).
"""

from __future__ import annotations

import asyncio
import logging
import os
import secrets
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from ..api import models as m
from ..api.commands import CommandContext
from ..config import ActionEntry

if TYPE_CHECKING:
    from ..app import HubContext

log = logging.getLogger("pitv.actions")

MAX_CONCURRENT = 4
CAPTURE_BYTES = 16 * 1024
EVENT_TAIL_BYTES = 4 * 1024


@dataclass(frozen=True)
class Builtin:
    id: str
    title: str
    icon: str
    confirm: bool
    handler: Callable[[HubContext], Awaitable[str]]
    output: Literal["toast", "none"] = "toast"  # "none": silent on success (the action puts its own thing on the TV), a failure still shows


async def _update_ytdlp(hub: HubContext) -> str:
    from .. import paths

    res = await hub.backends.process.run([str(paths.pitv_root() / "pi/lib/ytdlp-update.sh")], timeout=180, max_output=CAPTURE_BYTES)
    if res.exit_code != 0:
        raise RuntimeError(res.output[-200:] or "update failed")
    return res.output


async def _restart_hub(hub: HubContext) -> str:
    await hub.backends.system.restart_hub()
    return ""


async def _reboot(hub: HubContext) -> str:
    await hub.backends.system.reboot()
    return ""


async def _shutdown(hub: HubContext) -> str:
    await hub.backends.system.shutdown()
    return ""


async def _airplay_toggle(hub: HubContext) -> str:
    st = await hub.backends.mirror.airplay_status()
    await hub.backends.mirror.airplay_set(not st.enabled)
    return "AirPlay off" if st.enabled else "AirPlay on"


async def _tv_off(hub: HubContext) -> str:
    if not hub.backends.cec.available:
        raise RuntimeError("No HDMI-CEC device")
    await hub.backends.cec.standby()
    return "TV off"


async def _web_qr(hub: HubContext) -> str:
    from .webqr import show_web_qr

    await show_web_qr(hub)
    return ""  # and the action is declared output="none": a toast would replace the QR code on the TV at once


BUILTINS = [
    Builtin("sys.update-ytdlp", "Update yt-dlp", "sync", False, _update_ytdlp),
    Builtin("sys.restart-hub", "Restart Pi TV hub", "restart_alt", True, _restart_hub),
    Builtin("sys.reboot", "Reboot Pi", "restart_alt", True, _reboot),
    Builtin("sys.shutdown", "Shut down Pi", "power_settings_new", True, _shutdown),
    Builtin("sys.airplay-toggle", "Toggle AirPlay", "cast", False, _airplay_toggle),
    Builtin("sys.tv-off", "TV off", "tv_off", False, _tv_off),
    Builtin("sys.web-qr", "Show web remote QR", "qr_code_2", False, _web_qr, output="none"),
]


@dataclass
class _Run:
    run_id: str
    action_id: str
    task: asyncio.Task[None]
    cancelled: bool = False


class ActionService:
    def __init__(self, hub: HubContext) -> None:
        self.hub = hub
        self._runs: dict[str, _Run] = {}

    # ------------------------------------------------------------------ list
    def list_actions(self) -> list[m.Action]:
        cfg = self.hub.config.bundle.config.actions
        hidden = set(cfg.hide_builtins)
        out = [
            m.Action(id=b.id, title=b.title, icon=b.icon, confirm=b.confirm, output=b.output, group="System")
            for b in BUILTINS
            if b.id not in hidden
        ]
        out += [
            m.Action(id=a.id, title=a.title, icon=a.icon, confirm=a.confirm, output=a.output, group=a.group)
            for a in self.hub.config.bundle.actions
        ]
        return out

    def _find(self, action_id: str) -> ActionEntry | Builtin:
        hidden = set(self.hub.config.bundle.config.actions.hide_builtins)
        for b in BUILTINS:
            if b.id == action_id and b.id not in hidden:
                return b
        for a in self.hub.config.bundle.actions:
            if a.id == action_id:
                return a
        raise m.ApiError("not_found", f"Unknown action '{action_id}'")

    # ------------------------------------------------------------------- run
    async def run(self, ctx: CommandContext, a: m.ActionArgs) -> dict[str, Any]:
        action = self._find(a.id)
        if action.confirm and not a.confirm:
            raise m.ApiError("invalid_args", f"Action '{a.id}' needs confirm=true")
        if any(r.action_id == a.id for r in self._runs.values()):
            raise m.ApiError("busy", f"Action '{a.id}' is already running")
        if len(self._runs) >= MAX_CONCURRENT:
            raise m.ApiError("busy", "Too many actions are running")
        run_id = "r_" + secrets.token_hex(4)
        task = asyncio.create_task(self._execute(run_id, action), name=f"action-{a.id}")
        self._runs[run_id] = _Run(run_id, a.id, task)
        log.info("action started", extra={"action": a.id, "run": run_id, "by": ctx.principal.name})
        return {"run_id": run_id}

    async def cancel(self, _ctx: CommandContext, a: m.ActionCancelArgs) -> dict[str, Any]:
        run = self._runs.get(a.run_id)
        if run is None:
            raise m.ApiError("not_found", f"No running action '{a.run_id}'")
        run.cancelled = True
        run.task.cancel()
        return {}

    async def _execute(self, run_id: str, action: ActionEntry | Builtin) -> None:
        t0 = time.monotonic()
        run = self._runs[run_id]
        code, output, mode = 0, "", "toast"
        try:
            if isinstance(action, Builtin):
                mode = action.output
                try:
                    output = await action.handler(self.hub)
                except Exception as exc:
                    code, output = 1, str(exc)
            else:
                mode = action.output
                argv = list(action.command) if action.command else ["bash", "-lc", action.shell or ""]
                res = await self.hub.backends.process.run(
                    argv, timeout=action.timeout_s, env=action.env or None, cwd=os.path.expanduser(action.cwd) if action.cwd else None,
                    max_output=CAPTURE_BYTES,
                )  # fmt: skip
                code, output = (124 if res.timed_out else res.exit_code), res.output
        except asyncio.CancelledError:
            code, output = -15, "Cancelled"
        except Exception as exc:
            log.exception("action crashed", extra={"action": run.action_id})
            code, output = 1, str(exc)
        finally:
            self._runs.pop(run_id, None)
        dur = int((time.monotonic() - t0) * 1000)
        log.info("action finished", extra={"action": run.action_id, "run": run_id, "code": code, "dur_ms": dur})
        failed_quiet_builtin = code != 0 and isinstance(action, Builtin) and action.output == "none"  # nothing else is on screen: say why
        tail = (
            output.encode("utf-8", "replace")[-EVENT_TAIL_BYTES:].decode("utf-8", "ignore")
            if mode != "none" or failed_quiet_builtin
            else None
        )
        self.hub.bus.publish(
            "action_finished", m.ActionFinished(run_id=run_id, id=run.action_id, exit_code=code, duration_ms=dur, output_tail=tail)
        )
        if mode == "toast" or failed_quiet_builtin:
            line = next((ln.strip() for ln in output.splitlines() if ln.strip()), "")
            text = line[:120] if code == 0 and line else ("Done" if code == 0 else f"Failed ({code})")
            try:
                await self.hub.backends.overlay.toast(text, "info" if code == 0 else "error")
            except Exception:
                log.debug("overlay unavailable for action toast")

    async def stop(self) -> None:
        for r in list(self._runs.values()):
            r.task.cancel()
        await asyncio.gather(*(r.task for r in self._runs.values()), return_exceptions=True)


def register(hub: HubContext) -> ActionService:
    svc = ActionService(hub)
    hub.commands.register("action", m.ActionArgs, svc.run)
    hub.commands.register("action_cancel", m.ActionCancelArgs, svc.cancel)
    hub.actions_service = svc
    return svc
