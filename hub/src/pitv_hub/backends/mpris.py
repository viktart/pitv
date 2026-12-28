"""MediaSessionBackend over the desktop session bus (E13-S10 and S12, ADR-022/024): MPRIS players.

The YouTube TV app (VacuumTube, Electron) registers ``org.mpris.MediaPlayer2.chromium.instance<pid>``. Its ``Pause`` method is
idempotent, which the media key is not (that one toggles). Checked on the Pi on 2026-12-20: ``PlaybackStatus`` follows the
page's video element, and ``Pause`` silences it at once.

Listing and the occasional commands go through ``busctl --user``. The properties are read once a second while the app is in
front, so they come over one D-Bus connection that stays open (``dbus-fast``, Linux only): a ``busctl`` process per read cost
about 1 % of a core on the Pi, the open connection 0.06 % (E13-S12 part A, 2026-12-28).
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import stat
from pathlib import Path
from typing import Any, Literal, cast
from urllib.parse import unquote, urlsplit

from .base import MediaInfo, MediaPlayer, ProcessBackend

log = logging.getLogger("pitv.mpris")

PREFIX = "org.mpris.MediaPlayer2."
_PATH = "/org/mpris/MediaPlayer2"
_IFACE = "org.mpris.MediaPlayer2.Player"
_TIMEOUT_S = 2.0
_STATUSES = ("Playing", "Paused", "Stopped")
_OBJECT_PATH = re.compile(r"^(/[A-Za-z0-9_]+)+$")
ART_MAX_BYTES = 1 << 20
_PICTURE_MAGIC = (b"\x89PNG\r\n\x1a\n", b"\xff\xd8\xff")


def parse_players(listing: str) -> list[tuple[str, str]]:
    """(bus name, process name) of every MPRIS player in ``busctl --user --no-legend list`` output."""
    out: list[tuple[str, str]] = []
    for line in listing.splitlines():
        cols = line.split()
        if len(cols) >= 3 and cols[0].startswith(PREFIX):
            out.append((cols[0], cols[2]))
    return out


def parse_status(output: str) -> Literal["Playing", "Paused", "Stopped"]:
    """``s "Playing"`` -> ``Playing``; anything unreadable counts as stopped."""
    text = output.strip()
    if text.startswith("s "):
        value = text[2:].strip().strip('"')
        if value in _STATUSES:
            return cast("Literal['Playing', 'Paused', 'Stopped']", value)
    return "Stopped"


def _seconds(value: Any) -> float | None:
    """MPRIS times are microseconds."""
    return value / 1_000_000 if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def parse_info(props: dict[str, Any]) -> MediaInfo:
    """``GetAll`` of the Player interface, with the D-Bus variants already unwrapped."""
    meta = props.get("Metadata")
    meta = meta if isinstance(meta, dict) else {}
    status = props.get("PlaybackStatus")
    artists = meta.get("xesam:artist")
    artist = ", ".join(a for a in artists if isinstance(a, str) and a) if isinstance(artists, list) else ""
    title, art, track = meta.get("xesam:title"), meta.get("mpris:artUrl"), meta.get("mpris:trackid")
    length = _seconds(meta.get("mpris:length"))
    return MediaInfo(
        status=cast("Literal['Playing', 'Paused', 'Stopped']", status) if status in _STATUSES else "Stopped",
        position=_seconds(props.get("Position")),
        length=length or None,
        title=title if isinstance(title, str) else "",
        artist=artist or None,
        art_url=art if isinstance(art, str) and art else None,
        track_id=track if isinstance(track, str) else None,
        can_seek=props.get("CanSeek") is True,
        can_go_next=props.get("CanGoNext") is True,
        can_go_previous=props.get("CanGoPrevious") is True,
    )


def read_picture(art_url: str, roots: tuple[Path, ...]) -> bytes | None:
    """A ``file://`` picture another program named. Only a regular file of our own user, directly or deeper under ``roots``, no
    symbolic link as the last part, small, and really a PNG or JPEG: the name comes from the session bus and must not be a way
    to read any other file."""
    try:
        parts = urlsplit(art_url)
        if parts.scheme != "file" or parts.netloc not in ("", "localhost"):
            return None
        path = Path(unquote(parts.path))
        parent = path.parent.resolve(strict=True)
        if not any(parent == r or r in parent.parents for r in (root.resolve() for root in roots)):
            return None
        fd = os.open(parent / path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as f:
            st = os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_size > ART_MAX_BYTES:
                return None
            data = f.read(ART_MAX_BYTES + 1)
    except (OSError, ValueError):
        return None
    return data if len(data) <= ART_MAX_BYTES and data.startswith(_PICTURE_MAGIC) else None


def _picture_roots() -> tuple[Path, ...]:
    """Where Chromium writes a session's artwork."""
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    return (Path("/tmp"), Path(runtime)) if runtime else (Path("/tmp"),)  # noqa: S108 - read only, checked in read_picture


def _unwrap(value: Any) -> Any:
    """dbus-fast ``Variant`` values, at any depth, as plain Python."""
    if hasattr(value, "signature") and hasattr(value, "value"):
        return _unwrap(value.value)
    if isinstance(value, dict):
        return {k: _unwrap(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_unwrap(v) for v in value]
    return value


class DbusProperties:
    """``Properties.GetAll`` over one session-bus connection, opened on first use and again after a failure."""

    def __init__(self) -> None:
        self._bus: Any = None
        self._lock = asyncio.Lock()
        self._missing = False

    async def _connect(self) -> Any:
        async with self._lock:
            if self._bus is None or not self._bus.connected:
                from dbus_fast.aio import MessageBus  # Linux only (the "linux" extra)

                self._bus = await asyncio.wait_for(MessageBus().connect(), _TIMEOUT_S)
            return self._bus

    async def get_all(self, bus_name: str, interface: str) -> dict[str, Any] | None:
        if self._missing:
            return None
        try:
            from dbus_fast import Message, MessageType

            bus = await self._connect()
            reply = await asyncio.wait_for(
                bus.call(
                    Message(
                        destination=bus_name,
                        path=_PATH,
                        interface="org.freedesktop.DBus.Properties",
                        member="GetAll",
                        signature="s",
                        body=[interface],
                    )
                ),
                _TIMEOUT_S,
            )
        except ImportError:
            self._missing = True
            log.warning("dbus-fast is not installed: the YouTube app is not shown in Now Playing")
            return None
        except Exception as exc:  # the bus went away, or did not answer in time: a new connection next time
            log.debug("session bus read failed: %s", type(exc).__name__)
            self.close()
            return None
        if reply is None or reply.message_type != MessageType.METHOD_RETURN:
            return None
        return cast("dict[str, Any]", _unwrap(reply.body[0]))

    def close(self) -> None:
        bus, self._bus = self._bus, None
        if bus is not None:
            bus.disconnect()


class BusctlMediaBackend:
    def __init__(self, process: ProcessBackend, properties: DbusProperties | None = None) -> None:
        self._process = process
        self._properties = properties or DbusProperties()

    async def players(self) -> list[MediaPlayer]:
        res = await self._process.run(["busctl", "--user", "--no-pager", "--no-legend", "list"], timeout=_TIMEOUT_S, max_output=1 << 16)
        if res.exit_code != 0:
            log.debug("busctl list failed", extra={"code": res.exit_code})
            return []
        found: list[MediaPlayer] = []
        for bus_name, proc in parse_players(res.output):
            st = await self._process.run(
                ["busctl", "--user", "get-property", bus_name, _PATH, _IFACE, "PlaybackStatus"], timeout=_TIMEOUT_S
            )
            found.append(MediaPlayer(bus_name, proc, parse_status(st.output) if st.exit_code == 0 else "Stopped"))
        return found

    async def read(self, bus_name: str) -> MediaInfo | None:
        self._check(bus_name)
        props = await self._properties.get_all(bus_name, _IFACE)
        return parse_info(props) if props is not None else None

    async def artwork(self, art_url: str) -> bytes | None:
        return read_picture(art_url, _picture_roots())

    @staticmethod
    def _check(bus_name: str) -> None:
        if not bus_name.startswith(PREFIX):
            raise ValueError("not an MPRIS bus name")

    async def _call(self, bus_name: str, method: str, *args: str) -> bool:
        self._check(bus_name)
        # "--": a negative seek offset is an argument, not an option
        argv = ["busctl", "--user", "call", "--", bus_name, _PATH, _IFACE, method, *args]
        res = await self._process.run(argv, timeout=_TIMEOUT_S)
        if res.exit_code != 0:
            log.warning("a media player call failed", extra={"method": method, "code": res.exit_code})
        return res.exit_code == 0

    async def pause(self, bus_name: str) -> bool:
        return await self._call(bus_name, "Pause")

    async def play(self, bus_name: str) -> bool:
        return await self._call(bus_name, "Play")

    async def seek(self, bus_name: str, offset: float) -> bool:
        return await self._call(bus_name, "Seek", "x", str(round(offset * 1_000_000)))

    async def set_position(self, bus_name: str, track_id: str, position: float) -> bool:
        if not _OBJECT_PATH.match(track_id):
            return False
        return await self._call(bus_name, "SetPosition", "ox", track_id, str(round(position * 1_000_000)))

    async def next(self, bus_name: str) -> bool:
        return await self._call(bus_name, "Next")

    async def previous(self, bus_name: str) -> bool:
        return await self._call(bus_name, "Previous")
