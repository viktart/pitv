"""The page bridge (E13-S11, ADR-023): the Brave extension's native host talks to the hub here (api-protocol.md section 6).

Local only: the route exists on the admin Unix socket with the admin token. On the LAN port it answers 404. The hub sends operation
names and values, never code, and only what arrives in the models below is used.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated, Any, Literal

from fastapi import WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from pydantic import Field, TypeAdapter, field_validator

from . import models as m
from .auth import bearer_from_headers

if TYPE_CHECKING:
    from ..app import HubContext

PATH = "/api/v1/bridge/page"
MAX_MESSAGE = 64 * 1024
CLOSE_REPLACED = 4409  # a newer bridge connection took over

PageStatus = Literal["loading", "playing", "paused", "ended"]
PageError = Literal["unsupported", "blocked", "gone", "timeout"]


class PageVideo(m.Msg):
    """The one video the extension picked in the visible tab."""

    tab: int
    frame: int
    top_url: Annotated[str, Field(max_length=8192)]
    top_title: str = ""
    origin: Annotated[str, Field(max_length=255)]
    media_title: str | None = None
    artwork: Annotated[str | None, Field(max_length=8192)] = None
    status: PageStatus
    position: float | None = None
    duration: float | None = None
    live: bool = False
    speed: float = 1.0
    muted: bool = False
    tracks: m.Tracks | None = None
    adapter: Annotated[str | None, Field(max_length=64)] = None
    fill: bool = False
    subtitle_style: m.SubtitleStyle | None = None  # what the content script applies; None: nothing yet

    @field_validator("top_title", "media_title")
    @classmethod
    def _cut_title(cls, v: str | None) -> str | None:
        return v[:300] if v else v

    @field_validator("artwork")
    @classmethod
    def _web_artwork(cls, v: str | None) -> str | None:
        return v if v and v.startswith(("https://", "http://")) else None  # phones fetch it: nothing else makes sense

    @field_validator("tracks")
    @classmethod
    def _bounded(cls, v: m.Tracks | None) -> m.Tracks | None:
        if v is None:
            return None

        def cut(items: list[m.Track] | None) -> list[m.Track] | None:
            if items is None:
                return None
            return [t.model_copy(update={"label": t.label[: m.TRACK_LABEL_MAX]}) for t in items[: m.TRACKS_MAX]]

        return m.Tracks(**{kind: cut(getattr(v, kind)) for kind in m.Tracks.model_fields})


class BridgeHello(m.Msg):
    t: Literal["hello"] = "hello"
    ext_version: Annotated[str, Field(max_length=32)]
    browser: Annotated[str, Field(max_length=64)] = ""


class BridgePageState(m.Msg):
    t: Literal["page_state"] = "page_state"
    state: PageVideo | None


class BridgeAck(m.Msg):
    t: Literal["page_ack"] = "page_ack"
    id: int
    ok: bool
    error: PageError | None = None
    data: dict[str, Any] | None = None  # "dump" only


class BridgeCmd(m.Msg):
    """Hub to extension."""

    t: Literal["page_cmd"] = "page_cmd"
    id: int
    op: str
    value: Any = None


BridgeMessage = Annotated[BridgeHello | BridgePageState | BridgeAck, Field(discriminator="t")]
INCOMING: TypeAdapter[BridgeHello | BridgePageState | BridgeAck] = TypeAdapter(BridgeMessage)


async def not_on_lan(websocket: WebSocket) -> None:
    """The LAN port does not have the bridge, whatever token is sent."""
    body = m.ErrorResponse(error=m.ErrorBody(code="not_found", message="Not Found")).model_dump(mode="json", exclude_none=True)
    try:
        await websocket.send_denial_response(JSONResponse(body, status_code=404))
    except RuntimeError:  # server without the denial-response extension
        await websocket.close(code=1008)


async def bridge_endpoint(websocket: WebSocket) -> None:
    """Admin channel only. No application-level idle timeout: the server's WebSocket pings keep the link checked."""
    hub: HubContext = websocket.app.state.hub
    token = bearer_from_headers(websocket.headers)
    if not token or not hub.admin.verify(token):
        body = m.ErrorResponse(error=m.ErrorBody(code="unauthorized", message="Missing or invalid admin token"))
        try:
            await websocket.send_denial_response(JSONResponse(body.model_dump(mode="json", exclude_none=True), status_code=401))
        except RuntimeError:
            await websocket.close(code=1008)
        return
    assert hub.page_bridge is not None
    await websocket.accept()
    link = hub.page_bridge.attach(websocket.send_text, websocket.close)
    try:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                break
            if (text := message.get("text")) is not None:  # the bridge speaks text; anything else is ignored
                await hub.page_bridge.handle(link, text)
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        hub.page_bridge.detach(link)
