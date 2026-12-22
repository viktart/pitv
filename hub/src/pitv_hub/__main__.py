"""``pitv-hub`` entry point: ``pitv-hub [--fake] [--config-dir DIR]``."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import logging
import os
import signal
import socket
import sys
from collections.abc import Sequence
from pathlib import Path

import uvicorn

from . import __version__, paths
from .api.http import create_app
from .api.webclient import resolve_root
from .app import HubContext, build_context
from .backends import build_backends
from .backends.base import ToastLevel
from .backends.fake import FakeOverlay
from .config import ConfigError
from .logsetup import configure_logging
from .mdns import Advertiser

log = logging.getLogger("pitv.main")


class ConsoleOverlay(FakeOverlay):
    """Fake-hub stand-in for the TV: prints the pairing code in the terminal (E03-S05).

    This is deliberate terminal output (the "TV"), not a log line: codes never go to the logger.
    """

    async def pairing_code(self, code: str, seconds: int) -> None:
        await super().pairing_code(code, seconds)
        print(f"\n  >>> PAIRING CODE: {code}   (valid {seconds} s)\n", flush=True)

    async def pairing_locked(self, seconds: int) -> None:
        await super().pairing_locked(seconds)
        print(f"\n  >>> Pairing locked for {seconds} s\n", flush=True)

    async def toast(self, text: str, level: ToastLevel = "info", ms: int = 3000) -> None:
        await super().toast(text, level, ms)
        print(f"  [toast:{level}] {text}", flush=True)

    async def qr(self, rows: Sequence[str], caption: str, seconds: int) -> None:
        await super().qr(rows, caption, seconds)
        pad = ["0" * (len(rows[0]) + 4)] * 2
        grid = [*pad, *("00" + r + "00" for r in rows), *pad]  # a quiet zone of two modules, enough for a terminal
        art = "\n".join("  " + "".join("  " if c == "1" else "██" for c in row) for row in grid)  # dark on a light block, as on the TV
        print(f"\n{art}\n  {caption}  (shown for {seconds} s)\n", flush=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="pitv-hub", description="Pi TV hub")
    p.add_argument("--fake", action="store_true", default=os.environ.get("PITV_FAKE") == "1", help="use fake backends (no Pi hardware)")
    p.add_argument("--config-dir", type=Path, default=None, help="override ~/.config/pitv (or $PITV_CONFIG_DIR)")
    p.add_argument("--host", default="0.0.0.0", help="bind address (default: all interfaces)")  # noqa: S104
    p.add_argument("--port", type=int, default=None, help="override hub.port")
    p.add_argument("--no-advertise", action="store_true", help="in fake mode, do not publish mDNS")
    p.add_argument("--no-admin-socket", action="store_true", help="do not serve the pitvctl Unix socket")
    p.add_argument("--log-level", default=os.environ.get("PITV_LOG_LEVEL", "INFO"))
    p.add_argument("--version", action="version", version=f"pitv-hub {__version__}")
    return p.parse_args(argv)


async def serve(hub: HubContext, host: str, port: int, admin_socket: Path | None, advertise: bool) -> None:
    hub.listen_port = port
    loop = asyncio.get_running_loop()
    servers: list[uvicorn.Server] = []

    ssl_certfile: str | None = None
    ssl_keyfile: str | None = None
    if hub.config.bundle.config.hub.tls:
        from .tlscert import ensure_cert

        cert, key = ensure_cert(hub.config.state_dir)
        ssl_certfile, ssl_keyfile = str(cert), str(key)
    lan = uvicorn.Server(
        uvicorn.Config(
            create_app(hub, "lan"),
            host=host,
            port=port,
            log_config=None,
            ws_ping_interval=None,
            ws_ping_timeout=None,
            ssl_certfile=ssl_certfile,
            ssl_keyfile=ssl_keyfile,
        )
    )
    servers.append(lan)
    admin: uvicorn.Server | None = None
    admin_sock: socket.socket | None = None
    if admin_socket is not None:
        admin_socket.parent.mkdir(parents=True, exist_ok=True)
        os.chmod(admin_socket.parent, 0o700)
        with contextlib.suppress(FileNotFoundError):
            admin_socket.unlink()
        # Bind the socket ourselves: uvicorn would chmod a socket it binds to 0666. Created 0600 from the start.
        admin_sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        old_umask = os.umask(0o177)
        try:
            admin_sock.bind(str(admin_socket))
        finally:
            os.umask(old_umask)
        # WebSocket pings on: the page bridge has no application-level timeout, so this is what notices a dead link (E13-S11)
        admin = uvicorn.Server(
            uvicorn.Config(create_app(hub, "admin"), uds=str(admin_socket), log_config=None, ws_ping_interval=20, ws_ping_timeout=20)
        )
        servers.append(admin)

    for s in servers:
        s.capture_signals = contextlib.nullcontext  # type: ignore[method-assign,assignment]  # we own signals (SIGTERM/SIGINT/SIGHUP)

    def _stop() -> None:
        log.info("shutting down")
        for s in servers:
            s.should_exit = True

    for sig in (signal.SIGINT, signal.SIGTERM):
        with contextlib.suppress(NotImplementedError):
            loop.add_signal_handler(sig, _stop)
    hub.install_sighup(loop)
    hub.start_background()

    advertiser = Advertiser(hub, port) if advertise else None
    tasks = [
        asyncio.create_task(s.serve(sockets=[admin_sock] if s is admin and admin_sock is not None else None), name="uvicorn")
        for s in servers
    ]
    try:
        while not all(s.started for s in servers) and not any(t.done() for t in tasks):
            await asyncio.sleep(0.05)
        if advertiser is not None:
            await advertiser.start()
        log.info("hub ready", extra={"version": __version__, "port": port, "fake": hub.fake, "hub_id": hub.config.hub_id})
        web = hub.config.bundle.config.web
        web_root = resolve_root(web) if web.enabled else None
        log.info("web client", extra={"enabled": web.enabled, "root": str(web_root) if web_root else "none"})
        await asyncio.gather(*tasks)
    finally:
        if advertiser is not None:
            await advertiser.stop()
        await hub.stop_background()
        if admin_sock is not None:
            admin_sock.close()
        if admin_socket is not None:
            with contextlib.suppress(FileNotFoundError):
                admin_socket.unlink()


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    configure_logging(args.log_level)
    backends = build_backends(args.fake)
    if args.fake:
        backends.overlay = ConsoleOverlay()  # the terminal is the "TV": pairing codes print here
        os.environ.setdefault("PITV_FAKE_APP_WINDOWS", "1")  # a launched app gets a window, so the phone sees the foreground change
    try:
        hub = build_context(config_dir=args.config_dir, fake=args.fake, backends=backends)
    except ConfigError as exc:
        print(f"configuration error:\n{exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    port = args.port or hub.config.bundle.config.hub.port
    admin_socket = None if args.no_admin_socket else paths.admin_socket()
    advertise = args.fake and not args.no_advertise
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(serve(hub, args.host, port, admin_socket, advertise))


if __name__ == "__main__":
    main()
