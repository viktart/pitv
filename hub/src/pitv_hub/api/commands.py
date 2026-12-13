"""Command registry shared by the WebSocket ``cmd`` messages, HTTP routes and ``pitvctl`` (E02-S04)."""

from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Generic, TypeVar

from pydantic import ValidationError

from . import models as m
from .auth import Principal

if TYPE_CHECKING:
    from ..app import HubContext

log = logging.getLogger("pitv.commands")

A = TypeVar("A", bound=m.Msg)


@dataclass
class CommandContext:
    hub: HubContext
    principal: Principal
    session: str | None = None
    remote_ip: str | None = None


@dataclass
class _Entry(Generic[A]):
    args_model: type[A]
    handler: Callable[[CommandContext, A], Awaitable[dict[str, Any]]]


def validation_details(exc: ValidationError) -> dict[str, Any]:
    return {"errors": [{"loc": [str(p) for p in e["loc"]], "msg": e["msg"]} for e in exc.errors()]}


class CommandRegistry:
    def __init__(self) -> None:
        self._entries: dict[str, _Entry[Any]] = {}

    def register(self, name: str, args_model: type[A], handler: Callable[[CommandContext, A], Awaitable[dict[str, Any]]]) -> None:
        self._entries[name] = _Entry(args_model, handler)

    def register_default(self, name: str, args_model: type[A], handler: Callable[[CommandContext, A], Awaitable[dict[str, Any]]]) -> None:
        """Register only if nothing real is registered yet (used for ``not_implemented`` stubs)."""
        self._entries.setdefault(name, _Entry(args_model, handler))

    def names(self) -> list[str]:
        return sorted(self._entries)

    def has(self, name: str) -> bool:
        return name in self._entries

    async def dispatch(self, name: str, raw_args: dict[str, Any], ctx: CommandContext) -> dict[str, Any]:
        entry = self._entries.get(name)
        if entry is None:
            raise m.ApiError("unknown_command", f"Unknown command {name!r}")
        try:
            args = entry.args_model.model_validate(raw_args)
        except ValidationError as exc:
            raise m.ApiError("invalid_args", f"Invalid arguments for {name!r}", details=validation_details(exc)) from exc
        ctx.hub.activity.touch()
        t0 = time.perf_counter()
        try:
            return await entry.handler(ctx, args)
        finally:
            ctx.hub.metrics.record_command((time.perf_counter() - t0) * 1000)


async def _not_implemented(name: str) -> dict[str, Any]:
    raise m.ApiError("not_implemented", f"Command {name!r} is not implemented in this hub version")


def register_stubs(registry: CommandRegistry) -> None:
    """Every command in the protocol catalog answers ``not_implemented`` until its epic lands."""
    for name, model in m.COMMAND_ARGS.items():

        def make(n: str) -> Callable[[CommandContext, Any], Awaitable[dict[str, Any]]]:
            async def handler(_ctx: CommandContext, _args: Any) -> dict[str, Any]:
                return await _not_implemented(n)

            return handler

        registry.register_default(name, model, make(name))
