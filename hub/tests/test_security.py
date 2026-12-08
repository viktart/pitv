"""E14-S01 automated security checks."""

from __future__ import annotations

import re
from pathlib import Path

from fastapi.routing import APIRoute

from pitv_hub.api.http import create_app

from .conftest import Live

EXEMPT = {"/api/v1/info", "/api/v1/pair/start", "/api/v1/pair/confirm", "/api/v1/ws"}


async def test_every_http_route_except_the_exempt_ones_rejects_missing_and_bad_tokens(live: Live) -> None:
    app = create_app(live.hub)
    routes = [r for r in app.routes if isinstance(r, APIRoute) and r.path not in EXEMPT and r.path.startswith("/api/")]
    assert len(routes) >= 8, "route enumeration found too few routes"
    async with live.client() as c:
        for r in routes:
            for method in sorted(r.methods - {"HEAD", "OPTIONS"}):
                path = re.sub(r"\{[^}]+\}", "x", r.path)
                for headers in ({}, {"Authorization": "Bearer nope"}):
                    resp = await c.request(method, path, headers=headers, json={} if method in {"POST", "PUT", "PATCH"} else None)
                    assert resp.status_code == 401, f"{method} {r.path} -> {resp.status_code}"


def test_no_shell_true_and_only_the_user_shell_action_uses_a_shell() -> None:
    src = Path(__file__).resolve().parent.parent / "src" / "pitv_hub"
    offenders: dict[str, list[str]] = {}
    for f in src.rglob("*.py"):
        text = f.read_text()
        if "shell=True" in text:
            offenders.setdefault("shell=True", []).append(f.name)
        if "create_subprocess_shell" in text:
            offenders.setdefault("create_subprocess_shell", []).append(f.name)
        if re.search(r"os\.system|os\.popen", text):
            offenders.setdefault("os.system", []).append(f.name)
    assert "shell=True" not in offenders and "os.system" not in offenders
    assert offenders.get("create_subprocess_shell", []) == ["process.py"]


async def test_secret_files_are_private(live: Live) -> None:
    await live.pair()
    p = live.hub.config.state_dir / "devices.json"
    assert p.exists() and p.stat().st_mode & 0o777 == 0o600
