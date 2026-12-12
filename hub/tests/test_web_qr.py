"""Show the web client's address as a QR code on the TV (E15-S12)."""

from __future__ import annotations

import asyncio
import socket
from typing import Any

import pytest
from typer.testing import CliRunner

from pitv_hub import qr
from pitv_hub.api.auth import ADMIN_PRINCIPAL
from pitv_hub.api.commands import CommandContext
from pitv_hub.app import HubContext
from pitv_hub.backends.fake import FakeOverlay
from pitv_hub.services import webqr


def overlay(hub: HubContext) -> FakeOverlay:
    assert isinstance(hub.backends.overlay, FakeOverlay)
    return hub.backends.overlay


async def run_builtin(hub: HubContext, action_id: str) -> dict[str, Any]:
    q = hub.bus.subscribe("qr")
    ctx = CommandContext(hub=hub, principal=ADMIN_PRINCIPAL, session="s")
    await hub.commands.dispatch("action", {"id": action_id}, ctx)
    while True:
        item = await asyncio.wait_for(q.get(), 3)
        if item and item.get("evt") == "action_finished":
            data: dict[str, Any] = item["data"]
            return data


async def test_the_code_holds_the_canonical_address_and_the_caption_gives_the_numeric_one(hub: HubContext) -> None:
    hub.listen_port = 18080
    address = await webqr.show_web_qr(hub)
    host = socket.gethostname().split(".")[0]
    assert address == f"http://{host}.local:18080/"
    [(rows, caption, seconds)] = overlay(hub).qrs
    assert list(rows) == qr.to_rows(qr.encode(address)) and seconds == webqr.SHOW_SECONDS == 60
    assert caption.startswith(address)
    numeric = webqr.web_address(hub).numeric
    assert numeric is None or (numeric in caption and numeric.startswith("http://") and ":18080/" in numeric)


async def test_the_port_comes_from_the_config_until_the_server_says_otherwise(hub: HubContext) -> None:
    configured = hub.config.bundle.config.hub.port
    assert webqr.web_address(hub).canonical.endswith(f".local:{configured}/")
    hub.listen_port = 9999
    assert webqr.web_address(hub).canonical.endswith(".local:9999/")


async def test_https_when_the_hub_speaks_tls(hub: HubContext) -> None:
    hub.config.bundle.config.hub.tls = True
    assert webqr.web_address(hub).canonical.startswith("https://")


async def test_the_code_never_contains_a_pairing_code_or_a_token(hub: HubContext) -> None:
    await webqr.show_web_qr(hub)
    [(rows, caption, _)] = overlay(hub).qrs
    address = webqr.web_address(hub)
    assert rows == tuple(qr.to_rows(qr.encode(address.canonical)))
    assert "?" not in caption and "#" not in caption and "token" not in caption.lower()


async def test_it_refuses_when_the_web_client_is_off(hub: HubContext) -> None:
    hub.config.bundle.config.web.enabled = False
    with pytest.raises(RuntimeError, match=r"web\.enabled"):
        await webqr.show_web_qr(hub)
    assert overlay(hub).qrs == []


async def test_it_is_a_built_in_action(hub: HubContext) -> None:
    assert hub.actions_service is not None
    entry = next(a for a in hub.actions_service.list_actions() if a.id == "sys.web-qr")
    assert entry.title == "Show web remote QR" and entry.confirm is False
    result = await run_builtin(hub, "sys.web-qr")
    assert result["exit_code"] == 0 and len(overlay(hub).qrs) == 1
    assert overlay(hub).toasts == [], "a toast would take the code off the screen"


async def test_a_failed_run_says_why(hub: HubContext) -> None:
    hub.config.bundle.config.web.enabled = False
    result = await run_builtin(hub, "sys.web-qr")
    assert result["exit_code"] != 0
    assert "web.enabled" in (result["output_tail"] or ""), result
    assert overlay(hub).toasts == [("Failed (1)", "error")], "a failure is still told on the TV"


def test_pitvctl_web_qr_runs_the_built_in_action(monkeypatch: pytest.MonkeyPatch) -> None:
    from pitv_hub import cli

    seen: list[tuple[str, dict[str, Any]]] = []

    def fake_cmd(name: str, **args: Any) -> dict[str, Any]:
        seen.append((name, args))
        return {"run_id": "r1"}

    monkeypatch.setattr(cli, "_cmd", fake_cmd)
    result = CliRunner().invoke(cli.app, ["web", "qr"])
    assert result.exit_code == 0, result.output
    assert seen == [("action", {"id": "sys.web-qr", "confirm": False})]
