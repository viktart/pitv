"""Placeholder for a real backend that is not implemented (yet) or not usable on this machine."""

from __future__ import annotations

from typing import Any

from .base import BackendUnavailableError


class Unavailable:
    """Every attribute access or call raises :class:`BackendUnavailableError` with a clear message."""

    def __init__(self, name: str, reason: str = "not implemented yet") -> None:
        object.__setattr__(self, "_name", name)
        object.__setattr__(self, "_reason", reason)

    def __getattr__(self, attr: str) -> Any:
        if attr in ("available", "running"):
            return False
        if attr == "subscribe":
            return lambda _listener: None
        name = object.__getattribute__(self, "_name")
        reason = object.__getattribute__(self, "_reason")

        async def _call(*_a: Any, **_k: Any) -> Any:
            raise BackendUnavailableError(f"{name} backend: {reason}")

        return _call
