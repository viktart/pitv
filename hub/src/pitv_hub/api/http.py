"""FastAPI application: HTTP routes + WebSocket (docs/api-protocol.md).

Two instances share one :class:`~pitv_hub.app.HubContext`:

* ``channel="lan"``: served on TCP; device bearer tokens; no admin routes.
* ``channel="admin"``: served on the Unix socket ``hub.sock``; ``admin.token`` only; adds ``/api/v1/admin/*``.
"""

from __future__ import annotations

import logging
import secrets
import time
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Annotated, Any, Literal

from fastapi import Depends, FastAPI, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from .. import API_VERSION, MIN_CLIENT_API
from ..logsetup import request_id
from ..services import system as system_service
from ..services.app_player import picture_type
from . import bridge
from . import models as m
from .auth import (
    ADMIN_PRINCIPAL,
    SESSION_COOKIE,
    SESSION_MAX_AGE_S,
    Principal,
    SourceFilterMiddleware,
    bearer_from_headers,
    cookie_credential,
    origin_error,
    parse_networks,
    unauthorized,
)
from .commands import CommandContext
from .webclient import add_web_routes
from .ws import ws_endpoint

if TYPE_CHECKING:
    from ..app import HubContext

log = logging.getLogger("pitv.http")
Channel = Literal["lan", "admin"]


def _error_response(err: m.ApiError) -> JSONResponse:
    return JSONResponse(status_code=err.status, content=m.ErrorResponse(error=err.body()).model_dump(mode="json", exclude_none=True))


def authenticate(hub: HubContext, channel: Channel, token: str | None) -> Principal:
    """Resolve a bearer token to a principal or raise ``unauthorized``."""
    if not token:
        raise unauthorized()
    if channel == "admin":
        if hub.admin.verify(token):
            return ADMIN_PRINCIPAL
        raise unauthorized()
    dev = hub.devices.authenticate(token)
    if dev is None:
        raise unauthorized()
    hub.devices.touch(dev.id)
    return Principal(device_id=dev.id, name=dev.name, platform=dev.platform)


def create_app(hub: HubContext, channel: Channel = "lan") -> FastAPI:
    app = FastAPI(title="Pi TV hub", version=hub.info().version, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.hub = hub
    app.state.channel = channel
    app.add_middleware(SourceFilterMiddleware, extra_networks=lambda: parse_networks(hub.config.bundle.config.hub.extra_allowed_networks))

    # ---------------------------------------------------------------- errors
    @app.exception_handler(m.ApiError)
    async def _api_error(_req: Request, exc: m.ApiError) -> JSONResponse:
        return _error_response(exc)

    @app.exception_handler(RequestValidationError)
    async def _validation(_req: Request, exc: RequestValidationError) -> JSONResponse:
        details = {"errors": [{"loc": [str(p) for p in e["loc"]], "msg": e["msg"]} for e in exc.errors()]}
        return _error_response(m.ApiError("invalid_args", "Invalid request", details=details))

    @app.exception_handler(StarletteHTTPException)
    async def _http_exc(_req: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = "not_found" if exc.status_code == 404 else "invalid_args" if exc.status_code in (400, 405, 422) else "internal"
        return _error_response(m.ApiError(code, str(exc.detail), status=exc.status_code))

    @app.exception_handler(Exception)
    async def _unexpected(_req: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error", exc_info=exc)
        return _error_response(m.ApiError("internal", "Internal error"))

    @app.middleware("http")
    async def _request_log(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        rid = "r_" + secrets.token_hex(4)
        tok = request_id.set(rid)
        t0 = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            request_id.reset(tok)
        # note: path only, never the query string (it may carry ?token=)
        log.debug(
            "http",
            extra={"method": request.method, "path": request.url.path, "dur_ms": round((time.perf_counter() - t0) * 1000, 2), "req": rid},
        )
        return response

    # ------------------------------------------------------------------ deps
    def request_token(request: Request) -> str | None:
        """Bearer token, else (LAN channel, web client enabled) the session cookie after its Origin check."""
        token = bearer_from_headers(request.headers)
        if token is None and channel == "lan" and hub.config.bundle.config.web.enabled:
            token = cookie_credential(request.cookies, request.headers, method=request.method, scheme=request.url.scheme)
        return token

    async def principal_dep(request: Request) -> Principal:
        return authenticate(hub, channel, request_token(request))

    Auth = Depends(principal_dep)

    def cmd_ctx(request: Request, principal: Principal) -> CommandContext:
        return CommandContext(hub=hub, principal=principal, remote_ip=request.client.host if request.client else None)

    # ------------------------------------------------------------ no-auth routes
    @app.get("/api/v1/info")
    async def info() -> dict[str, Any]:
        return hub.info().model_dump(mode="json")

    @app.post("/api/v1/pair/start")
    async def pair_start(body: m.PairStartRequest, request: Request) -> dict[str, Any]:
        if not (MIN_CLIENT_API <= body.client_api <= API_VERSION):
            raise m.ApiError(
                "incompatible_api", f"Client API {body.client_api} is not supported (hub supports {MIN_CLIENT_API}…{API_VERSION})"
            )
        ip = request.client.host if request.client else "local"
        pairing_id, expires = await hub.pairing.start(ip, body.device_name, body.platform)
        return m.PairStartResponse(pairing_id=pairing_id, expires_in=expires).model_dump(mode="json")

    @app.post("/api/v1/pair/confirm")
    async def pair_confirm(body: m.PairConfirmRequest, request: Request) -> Response:
        cookie_mode = body.session == "cookie"
        if cookie_mode:
            if channel != "lan" or not hub.config.bundle.config.web.enabled:
                raise m.ApiError("invalid_args", "Cookie sessions are not available (web.enabled: false)")
            # The page that asks for a cookie must be the hub's own: refuse a cross-site form or script.
            origin = request.headers.get("origin")
            host = request.headers.get("host")
            if origin is None or not host or origin.lower() != f"{request.url.scheme}://{host}".lower():
                raise origin_error()
        dev, token = await hub.pairing.confirm(body.pairing_id, body.code)
        payload = m.PairConfirmResponse(device_id=dev.id, token=None if cookie_mode else token, hub=hub.hub_ref())
        response = JSONResponse(payload.model_dump(mode="json", exclude_none=True))
        if cookie_mode:
            response.set_cookie(
                SESSION_COOKIE, token, max_age=SESSION_MAX_AGE_S, path="/api/v1", httponly=True, samesite="strict",
                secure=hub.config.bundle.config.hub.tls,
            )  # fmt: skip
            response.headers["Cache-Control"] = "no-store"
        return response

    if channel == "lan":

        @app.post("/api/v1/session/logout", status_code=204)
        async def session_logout(body: m.SessionLogoutBody | None = None, p: Principal = Auth) -> Response:
            """Forget this browser: clear the cookie, and with ``revoke`` also revoke the device behind it.

            Needs a valid session like every other route (FR-SEC-01); a revoked or stale cookie is inert and is
            replaced by the next pairing.
            """
            if body and body.revoke and not p.is_admin:
                hub.devices.revoke(p.device_id)
            response = Response(status_code=204)
            response.delete_cookie(
                SESSION_COOKIE, path="/api/v1", httponly=True, samesite="strict", secure=hub.config.bundle.config.hub.tls
            )
            return response

    # --------------------------------------------------------- authenticated routes
    @app.get("/api/v1/state")
    async def get_state(_p: Principal = Auth) -> dict[str, Any]:
        await hub.refresh_live_state()
        return hub.state.snapshot().model_dump(mode="json")

    @app.post("/api/v1/play", status_code=202)
    async def play(body: m.PlayRequest, request: Request, p: Principal = Auth) -> dict[str, Any]:
        return await hub.commands.dispatch("play", body.model_dump(), cmd_ctx(request, p))

    @app.get("/api/v1/play/options")
    async def get_play_options(url: Annotated[str, Query(min_length=1, max_length=8192)], _p: Principal = Auth) -> dict[str, Any]:
        """The choices to offer for a link, in the order to show them (E13-S10, ADR-022). Starts nothing, needs no network."""
        assert hub.playback is not None
        return (await hub.playback.play_options(url)).model_dump(mode="json")

    @app.get("/api/v1/artwork/{art_id}")
    async def artwork(art_id: str, _p: Principal = Auth) -> Response:
        """The picture of the video in the YouTube app (E13-S12): the app only offers it as a file on the Pi."""
        data = hub.playback.app_player.artworks.get(art_id) if hub.playback is not None else None
        if data is None:
            raise m.ApiError("not_found", "No such picture")
        return Response(
            content=data,
            media_type=picture_type(data),
            headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"},
        )

    @app.get("/api/v1/bluetooth")
    async def get_bluetooth(request: Request, p: Principal = Auth) -> dict[str, Any]:
        return await hub.commands.dispatch("bluetooth", {"op": "list"}, cmd_ctx(request, p))

    @app.get("/api/v1/apps")
    async def get_apps(_p: Principal = Auth) -> dict[str, Any]:
        assert hub.apps_service is not None
        return m.AppsResponse(apps=await hub.apps_service.list_apps()).model_dump(mode="json")

    @app.post("/api/v1/apps/{app_id}/launch", status_code=202)
    async def launch(app_id: str, request: Request, p: Principal = Auth) -> dict[str, Any]:
        return await hub.commands.dispatch("launch", {"app": app_id}, cmd_ctx(request, p))

    @app.post("/api/v1/apps/{app_id}/close", status_code=202)
    async def close_app(app_id: str, request: Request, p: Principal = Auth) -> dict[str, Any]:
        return await hub.commands.dispatch("close_app", {"app": app_id}, cmd_ctx(request, p))

    @app.get("/api/v1/actions")
    async def get_actions(_p: Principal = Auth) -> dict[str, Any]:
        assert hub.actions_service is not None
        return m.ActionsResponse(actions=hub.actions_service.list_actions()).model_dump(mode="json")

    @app.post("/api/v1/actions/{action_id}/run", status_code=202)
    async def run_action(action_id: str, request: Request, body: m.ActionRunBody | None = None, p: Principal = Auth) -> dict[str, Any]:
        confirm = body.confirm if body else False
        return await hub.commands.dispatch("action", {"id": action_id, "confirm": confirm}, cmd_ctx(request, p))

    @app.get("/api/v1/devices")
    async def list_devices(p: Principal = Auth) -> dict[str, Any]:
        devices = [
            m.Device(id=d.id, name=d.name, platform=d.platform, paired_at=d.paired_at, last_seen=d.last_seen, is_self=d.id == p.device_id)
            for d in hub.devices.list()
        ]
        return m.DevicesResponse(devices=devices).model_dump(mode="json")

    @app.delete("/api/v1/devices/{device_id}", status_code=204)
    async def revoke_device(device_id: str, _p: Principal = Auth) -> Response:
        if not hub.devices.revoke(device_id):
            raise m.ApiError("not_found", f"No device {device_id!r}")
        return Response(status_code=204)

    @app.get("/api/v1/system/status")
    async def system_status(_p: Principal = Auth) -> dict[str, Any]:
        return (await system_service.get_status(hub)).model_dump(mode="json")

    @app.post("/api/v1/system/{op}", status_code=202)
    async def system_op(op: str, request: Request, body: m.SystemOpBody | None = None, p: Principal = Auth) -> dict[str, Any]:
        if op not in ("reboot", "shutdown", "restart_hub"):
            raise m.ApiError("not_found", f"Unknown system operation {op!r}")
        return await hub.commands.dispatch("system", {"op": op, "confirm": body.confirm if body else False}, cmd_ctx(request, p))

    @app.get("/api/v1/debug/screenshot")
    async def screenshot(_p: Principal = Auth) -> Response:
        if not hub.config.bundle.config.debug.screenshots:
            raise m.ApiError("not_found", "Screenshots are disabled (debug.screenshots: false)")
        raise m.ApiError("not_implemented", "Screenshot capture arrives with E03/E07")

    app.add_api_websocket_route("/api/v1/ws", ws_endpoint)

    if channel == "lan":
        app.add_api_websocket_route(bridge.PATH, bridge.not_on_lan)
        add_web_routes(app, hub)  # the browser client (E15-S02); never on the admin socket
    if channel == "admin":
        app.add_api_websocket_route(bridge.PATH, bridge.bridge_endpoint)
        _add_admin_routes(app, hub, Auth)
    return app


def _add_admin_routes(app: FastAPI, hub: HubContext, auth: Any) -> None:
    """Routes for ``pitvctl`` only (Unix socket + admin token)."""

    @app.post("/api/v1/devices", status_code=201)
    async def add_device(body: dict[str, Any], _p: Principal = auth) -> dict[str, Any]:
        name = str(body.get("name", "")).strip()
        if not name:
            raise m.ApiError("invalid_args", "name is required")
        dev, token = hub.devices.add(name, str(body.get("platform", "other")))
        return {"device_id": dev.id, "token": token}

    @app.get("/api/v1/admin/pairing")
    async def pending_pairing(_p: Principal = auth) -> dict[str, Any]:
        return {
            "pending": [
                {"pairing_id": p.pairing_id, "device_name": p.device_name, "code": p.code, "expires_in": p.expires_in}
                for p in hub.pairing.pending()
            ]
        }

    @app.post("/api/v1/admin/reload")
    async def reload_config(_p: Principal = auth) -> dict[str, Any]:
        from ..config import ConfigError

        try:
            result = hub.config.reload()
        except ConfigError as exc:
            raise m.ApiError("invalid_args", str(exc), details={"problems": exc.problems, "file": exc.file}) from exc
        return {"config": result.config_changed, "apps": result.apps_changed, "actions": result.actions_changed}

    @app.get("/api/v1/admin/page")
    async def page_status(_p: Principal = auth) -> dict[str, Any]:
        assert hub.page_bridge is not None
        return hub.page_bridge.status()

    @app.post("/api/v1/admin/page/dump")
    async def page_dump(_p: Principal = auth) -> dict[str, Any]:
        """What every frame of the visible tab holds, to write player adapters. Returned, never stored or logged."""
        assert hub.page_bridge is not None
        return await hub.page_bridge.command("dump", timeout=8.0)

    @app.get("/api/v1/admin/doctor")
    async def doctor(_p: Principal = auth) -> dict[str, Any]:
        from ..doctor import run_checks

        results = await run_checks(hub)
        return {"checks": [r.as_dict() for r in results]}
