"""``pitvctl``: command-line client for the hub (E02-S07).

Talks to the hub over the admin Unix socket (``$XDG_RUNTIME_DIR/pitv/hub.sock``), authenticated with
``admin.token`` (mode 0600), so it also works over SSH (``ssh pitv pitvctl status``).
Commands are sent through the same WebSocket ``cmd`` pipeline the phone uses.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Annotated, Any, NoReturn

import httpx
import typer

from . import __version__, paths

app = typer.Typer(no_args_is_help=True, add_completion=False, help="Control the Pi TV hub.")
devices_app = typer.Typer(no_args_is_help=True, help="Paired devices.")
launcher_app = typer.Typer(no_args_is_help=True, help="TV launcher.")
web_app = typer.Typer(no_args_is_help=True, help="The browser remote (E15).")
push_app = typer.Typer(no_args_is_help=True, help="Optional Apple push for the iPhone lock-screen card (E10-S14, ADR-017).")
bluetooth_app = typer.Typer(no_args_is_help=True, help="Bluetooth audio devices (E16).")
app.add_typer(devices_app, name="devices")
app.add_typer(web_app, name="web")
app.add_typer(bluetooth_app, name="bluetooth")
app.add_typer(push_app, name="push")
app.add_typer(launcher_app, name="launcher")
page_app = typer.Typer(no_args_is_help=True, help="Videos in web pages (the Brave extension, E13-S11).")
app.add_typer(page_app, name="page")

JsonOpt = Annotated[bool, typer.Option("--json", help="machine-readable output")]
EXIT_NOT_IMPLEMENTED = 2


class CliError(Exception):
    def __init__(self, message: str, code: int = 1) -> None:
        super().__init__(message)
        self.code = code


def _fail(message: str, code: int = 1) -> NoReturn:
    typer.echo(f"error: {message}", err=True)
    raise typer.Exit(code)


def _admin_token() -> str:
    path = paths.admin_token_file()
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise CliError(f"cannot read admin token {path}: {exc.strerror} (has the hub run once as this user?)") from exc


def _client() -> httpx.Client:
    sock = paths.admin_socket()
    if not sock.exists():
        raise CliError(f"hub not reachable: no admin socket at {sock}. Is it running? systemctl --user status pitv-hub")
    return httpx.Client(
        transport=httpx.HTTPTransport(uds=str(sock)),
        base_url="http://pitv-hub",
        headers={"Authorization": f"Bearer {_admin_token()}"},
        timeout=15,
    )


def _api(method: str, path: str, **kw: Any) -> Any:
    with _client() as c:
        try:
            r = c.request(method, path, **kw)
        except httpx.TransportError as exc:
            raise CliError(f"hub not reachable on {paths.admin_socket()}: {exc}") from exc
    if r.status_code == 204:
        return None
    body = r.json() if r.content else {}
    if r.status_code >= 400:
        err = body.get("error", {})
        code = EXIT_NOT_IMPLEMENTED if err.get("code") == "not_implemented" else 1
        raise CliError(f"{err.get('code', r.status_code)}: {err.get('message', r.text)}", code)
    return body


async def _ws_cmd_async(cmd: str, args: dict[str, Any], wait: float = 20) -> dict[str, Any]:
    from websockets.asyncio.client import unix_connect

    sock = paths.admin_socket()
    if not sock.exists():
        raise CliError(f"hub not reachable: no admin socket at {sock}. Is it running? systemctl --user status pitv-hub")
    async with unix_connect(str(sock), "ws://pitv-hub/api/v1/ws", additional_headers={"Authorization": f"Bearer {_admin_token()}"}) as ws:
        await asyncio.wait_for(ws.recv(), 5)  # hello
        await ws.send(json.dumps({"t": "cmd", "id": 1, "cmd": cmd, "args": args}))
        while True:
            msg = json.loads(await asyncio.wait_for(ws.recv(), wait))
            if msg.get("t") == "ack" and msg.get("id") == 1:
                if msg.get("ok"):
                    return dict(msg.get("result") or {})
                err = msg.get("error", {})
                code = EXIT_NOT_IMPLEMENTED if err.get("code") == "not_implemented" else 1
                raise CliError(f"{err.get('code')}: {err.get('message')}", code)


def _cmd(cmd: str, _wait: float = 20, **args: Any) -> dict[str, Any]:
    clean = {k: v for k, v in args.items() if v is not None}
    try:
        return asyncio.run(_ws_cmd_async(cmd, clean, _wait))
    except (OSError, TimeoutError) as exc:
        raise CliError(f"hub not reachable: {exc}") from exc


def _print(data: Any, as_json: bool = True) -> None:
    typer.echo(json.dumps(data, indent=2, ensure_ascii=False) if as_json else str(data))


def _run(fn: Any) -> Any:
    try:
        return fn()
    except CliError as exc:
        _fail(str(exc), exc.code)


# ------------------------------------------------------------------ commands


@app.command()
def status(as_json: JsonOpt = False) -> None:
    """Hub, playback, volume and system status."""

    def go() -> None:
        info = _api("GET", "/api/v1/info")
        state = _api("GET", "/api/v1/state")
        system = _api("GET", "/api/v1/system/status")
        if as_json:
            _print({"info": info, "state": state, "system": system})
            return
        pb = state["playback"]
        typer.echo(f"{info['name']} (id {info['id'][:8]}…) hub {info['version']} api {info['api']}")
        typer.echo(f"foreground: {state['foreground']['app']}")
        title = (pb.get("item") or {}).get("title") or (pb.get("item") or {}).get("url") or "-"
        where = " (in the browser)" if pb.get("player") == "page" else ""
        typer.echo(f"playback:   {pb['status']}{where} {title} pos={pb.get('position')} dur={pb.get('duration')} speed={pb['speed']}")
        v = state["volume"]
        typer.echo(f"volume:     {v['level']}%{' (muted)' if v['muted'] else ''}")
        typer.echo(f"tv:         power={state['tv']['power']} cec={state['tv']['cec_available']}")
        typer.echo(f"system:     up {system['uptime_s']}s, ips {', '.join(system.get('ips', []))}, cpu {system.get('cpu_temp_c')} °C")

    _run(go)


@app.command()
def play(
    url: str,
    mode: Annotated[str | None, typer.Option(help="auto | now | queue | browser | app (open in the YouTube app)")] = None,
    app: Annotated[str | None, typer.Option(help="with --mode app: the apps.yaml id (default: the first app that opens the link)")] = None,
) -> None:
    """Play a URL on the TV."""
    _run(lambda: _print(_cmd("play", url=url, mode=mode, app=app, source="pitvctl")))


@app.command()
def playback(op: str, value: Annotated[str | None, typer.Argument()] = None) -> None:
    """Playback control: toggle|play|pause|stop|seek|seek_to|speed|next|subtitles|audio_track [value].

    previous and speed_step down|up|toggle (a video in the YouTube app).

    fill true|false (full screen for a video in a web page). subtitle_style '{"size": 150}'.
    select_track '{"kind": "subtitles", "id": null}' (ids: pitvctl page status).
    """

    def go() -> None:
        parsed: bool | float | str | dict[str, Any] | None = value
        if value in ("true", "false"):
            parsed = value == "true"
        elif value is not None and value.startswith("{"):
            try:
                parsed = json.loads(value)
            except ValueError as exc:
                raise CliError(f"not valid JSON: {exc}") from exc
        elif value is not None:
            try:
                parsed = float(value)
            except ValueError:
                parsed = value
        _print(_cmd("playback", op=op, value=parsed))

    _run(go)


@app.command()
def key(
    name: Annotated[str | None, typer.Argument(help="up|down|left|right|ok|back|menu|playpause|…")] = None,
    combo: Annotated[str | None, typer.Option("--combo", help="e.g. ctrl+l")] = None,
    action: Annotated[str, typer.Option(help="tap | down | up")] = "tap",
) -> None:
    """Send a key (or a key combo) to the focused app."""
    _run(lambda: _print(_cmd("key", key=name, combo=combo, action=action)))


@app.command()
def text(value: str) -> None:
    """Type Unicode text into the focused app."""
    _run(lambda: _print(_cmd("text", text=value)))


@app.command()
def nav(to: Annotated[str, typer.Argument(help="home | desktop | tv")]) -> None:
    """Switch between the launcher (home), the desktop and TV mode."""
    _run(lambda: _print(_cmd("nav", to=to)))


@app.command()
def volume(
    op: Annotated[str, typer.Argument(help="set|step|mute|unmute|toggle_mute")], value: Annotated[int | None, typer.Argument()] = None
) -> None:
    """Volume control."""
    _run(lambda: _print(_cmd("volume", op=op, value=value)))


def _push_show(state: dict[str, Any]) -> None:
    typer.echo(
        f"push: {state['state']}"
        + (f", bundle {state['bundle_id']}" if state.get("bundle_id") else "")
        + f", {state['iphones']} iPhone(s), {state['cards']} card(s)"
        + (", titles hidden" if state.get("no_titles") else "")
        + (f"\nlast result: {state['last_result']}" if state.get("last_result") else "")
        + (f"\nerror: {state['error']}" if state.get("error") else "")
    )


@push_app.command("enable")
def push_enable(
    *,
    key: Annotated[Path, typer.Option(help="the APNs .p8 key from your Apple developer account")],
    key_id: Annotated[str, typer.Option(help="the key's 10-character ID")],
    team_id: Annotated[str, typer.Option(help="your 10-character Team ID")],
    bundle_id: Annotated[str, typer.Option(help="the iOS app's bundle id, e.g. com.example.pitv.app")],
    no_titles: Annotated[bool, typer.Option("--no-titles", help="never send titles or site names to Apple")] = False,
) -> None:
    """Turn on Apple push. Off by default: until you run this, nothing leaves your network."""

    def go() -> None:
        import time

        from .backends.apns import sign_jwt
        from .services.push import PushSettings

        try:
            sign_jwt(key.read_bytes(), key_id, team_id, time.time())  # validates the key without any network
        except (OSError, ValueError) as exc:
            raise CliError(f"cannot use that key: {exc}") from exc
        state = paths.state_dir()
        target = state / "apns" / "AuthKey.p8"
        target.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(key.read_bytes())
        settings_file = state / "push.json"
        try:
            settings = PushSettings.model_validate_json(settings_file.read_text())
        except (OSError, ValueError):
            settings = PushSettings()
        settings.enabled, settings.key_id, settings.team_id, settings.bundle_id = True, key_id, team_id, bundle_id
        settings.no_titles, settings.error = no_titles, None
        settings_file.write_text(settings.model_dump_json())
        os.chmod(settings_file, 0o600)
        typer.echo(
            f"The key is copied to {target} (mode 0600). Delete your own copy of {key.name}: it can be downloaded only once from Apple, so keep it in a safe place only if you need it."
        )
        try:
            _push_show(_cmd("push", op="reload"))
        except CliError:
            typer.echo("The hub is not running; push starts with it.")

    _run(go)


@push_app.command("status")
def push_status(as_json: JsonOpt = False) -> None:
    """off / on / error, the bundle id, how many iPhones and cards are registered, and the last result. Never the key or tokens."""

    def go() -> None:
        state = _cmd("push", op="status")
        if as_json:
            _print(state, True)
        else:
            _push_show(state)

    _run(go)


@push_app.command("test")
def push_test() -> None:
    """Start a "Pi TV push test" card for 30 seconds on every registered iPhone and report what Apple answered."""
    _run(lambda: _print(_cmd("push", 60, op="test")))


@push_app.command("disable")
def push_disable() -> None:
    """Stop sending, end open cards, and delete the key and every token."""
    _run(lambda: _push_show(_cmd("push", 30, op="disable")))


@app.command("audio-settings")
def audio_settings(
    *,
    max_volume: Annotated[int | None, typer.Option(help="volume ceiling, 30-150")] = None,
    start_volume: Annotated[int | None, typer.Option(help="volume at boot, 0-100")] = None,
    no_start_volume: Annotated[bool, typer.Option("--no-start-volume", help="do not set a volume at boot")] = False,
    delay_ms: Annotated[int | None, typer.Option(help="audio delay of --output, -500 to 1000 ms")] = None,
    output: Annotated[str | None, typer.Option(help="output name for --delay-ms (default: the current output)")] = None,
    test: Annotated[bool, typer.Option("--test", help="play a short test tone")] = False,
) -> None:
    """Show or change the sound settings (volume ceiling, start volume, per-output delay)."""
    fields: dict[str, Any] = {"max_volume": max_volume, "start_volume": start_volume, "delay_ms": delay_ms, "output": output}
    if no_start_volume:
        fields["clear_start_volume"] = True
    op = "test" if test else "set" if any(v is not None for v in fields.values()) else "get"
    _run(lambda: _print(_cmd("audio_settings", op=op, **fields)))


def _bt_lines(state: dict[str, Any]) -> str:
    rows = [
        f"{d['address']}  {d['name']}  [{'connected' if d['connected'] else 'paired' if d['paired'] else 'new'}]"
        for d in state.get("devices", [])
    ]
    return "\n".join(rows) or "no audio devices found"


@bluetooth_app.command("list")
def bluetooth_list(as_json: JsonOpt = False) -> None:
    """Audio devices BlueZ knows (paired ones, and the ones a scan found a moment ago)."""

    def go() -> None:
        state = _cmd("bluetooth", op="list")
        _print(state if as_json else _bt_lines(state), as_json)

    _run(go)


@bluetooth_app.command("scan")
def bluetooth_scan(seconds: Annotated[int, typer.Option(help="how long to look")] = 12) -> None:
    """Look for nearby audio devices and list them. Put the speaker in pairing mode first."""

    async def go() -> dict[str, Any]:
        from websockets.asyncio.client import unix_connect

        sock = paths.admin_socket()
        if not sock.exists():
            raise CliError(f"hub not reachable: no admin socket at {sock}")
        async with unix_connect(
            str(sock), "ws://pitv-hub/api/v1/ws", additional_headers={"Authorization": f"Bearer {_admin_token()}"}
        ) as ws:
            await asyncio.wait_for(ws.recv(), 5)

            async def call(n: int, op: str) -> dict[str, Any]:
                await ws.send(json.dumps({"t": "cmd", "id": n, "cmd": "bluetooth", "args": {"op": op}}))
                while True:
                    msg = json.loads(await asyncio.wait_for(ws.recv(), 30))
                    if msg.get("t") == "ack" and msg.get("id") == n:
                        if not msg.get("ok"):
                            raise CliError(f"{msg['error']['code']}: {msg['error']['message']}")
                        return dict(msg.get("result") or {})

            await call(1, "scan")  # a scan ends when this connection closes, so it stays open while we wait
            await asyncio.sleep(seconds)
            state = await call(2, "list")
            await call(3, "stop_scan")
            return state

    def run() -> None:
        _print(_bt_lines(asyncio.run(go())), False)

    _run(run)


def _bt_action(op: str, address: str) -> None:
    _run(lambda: _print(_bt_lines(_cmd("bluetooth", 60, op=op, address=address)), False))


@bluetooth_app.command("pair")
def bluetooth_pair(address: str) -> None:
    """Pair, trust and connect a device (it must have been found by a scan or already be known)."""
    _bt_action("pair", address)


@bluetooth_app.command("connect")
def bluetooth_connect(address: str) -> None:
    """Connect a paired device."""
    _bt_action("connect", address)


@bluetooth_app.command("disconnect")
def bluetooth_disconnect(address: str) -> None:
    """Disconnect a device but keep it paired."""
    _bt_action("disconnect", address)


@bluetooth_app.command("forget")
def bluetooth_forget(address: str) -> None:
    """Remove a paired device."""
    _bt_action("forget", address)


@app.command()
def launch(app_id: str) -> None:
    """Launch (or focus) an app from apps.yaml."""
    _run(lambda: _print(_cmd("launch", app=app_id)))


@app.command()
def action(action_id: str, confirm: Annotated[bool, typer.Option("--confirm")] = False) -> None:
    """Run an action from actions.yaml."""
    _run(lambda: _print(_cmd("action", id=action_id, confirm=confirm)))


@web_app.command("qr")
def web_qr() -> None:
    """Show a QR code with the web client's address on the TV for 60 seconds."""
    _run(lambda: _print(_cmd("action", id="sys.web-qr", confirm=False)))


@app.command()
def pair() -> None:
    """Show the currently valid pairing code(s) (for headless setups)."""

    def go() -> None:
        pending = _api("GET", "/api/v1/admin/pairing")["pending"]
        if not pending:
            typer.echo("No pairing in progress. Start one from the phone app (it shows the code on the TV).")
        for p in pending:
            typer.echo(f"{p['device_name']}: code {p['code']} (expires in {p['expires_in']} s)")

    _run(go)


@app.command()
def reload() -> None:
    """Re-read config.yaml, apps.yaml and actions.yaml."""

    def go() -> None:
        r = _api("POST", "/api/v1/admin/reload")
        changed = [k for k, v in r.items() if v] or ["nothing"]
        typer.echo("reloaded; changed: " + ", ".join(changed))

    _run(go)


@app.command()
def logs(
    follow: Annotated[bool, typer.Option("-f", "--follow")] = False, since: Annotated[str | None, typer.Option(help="e.g. 10m")] = None
) -> None:
    """Hub logs from journald."""
    argv = ["journalctl", "--user-unit", "pitv-hub", "-o", "cat", "--no-pager"]
    if follow:
        argv.append("-f")
    if since:
        argv += ["--since", f"-{since}" if since[0].isdigit() else since]
    if shutil.which("journalctl") is None:
        _fail("journalctl not found (this command runs on the Pi)")
    os.execvp(argv[0], argv)  # noqa: S606


@app.command()
def doctor(as_json: JsonOpt = False) -> None:
    """Check dependencies, permissions and session state."""
    from .doctor import CheckResult, exit_code, run_checks

    def go() -> int:
        try:
            checks = _api("GET", "/api/v1/admin/doctor")["checks"]
            results = [CheckResult(**c) for c in checks]
        except CliError:
            results = asyncio.run(run_checks(None))  # hub down: run what can run locally
        if as_json:
            _print({"ok": exit_code(results) == 0, "checks": [r.as_dict() for r in results]})
        else:
            icon = {"ok": "ok  ", "warn": "WARN", "fail": "FAIL", "skipped": "skip"}
            for r in results:
                typer.echo(f"[{icon[r.status]}] {r.id:<26} {r.detail}")
                if r.fix and r.status in ("warn", "fail"):
                    typer.echo(f"       fix: {r.fix}")
        return exit_code(results)

    code = go()
    raise typer.Exit(code)


@page_app.command("status")
def page_status(as_json: JsonOpt = False) -> None:
    """Whether the extension is connected, and the page video it picked."""

    def go() -> None:
        st = _api("GET", "/api/v1/admin/page")
        if as_json:
            _print(st)
            return
        if not st["connected"]:
            typer.echo("extension: not connected")
            return
        typer.echo(f"extension: {st.get('ext_version') or '?'} ({st.get('browser') or 'browser'})")
        v = st.get("video")
        if not v:
            typer.echo("video:     none in the visible tab")
            return
        typer.echo(f"video:     {v['status']} {v.get('media_title') or v.get('top_title') or '-'} ({v['origin']})")
        typer.echo(f"position:  {v.get('position')} of {v.get('duration')}, speed {v['speed']}, adapter {v.get('adapter') or '-'}")
        for kind, items in (v.get("tracks") or {}).items():
            if items is not None:
                names = ", ".join(("* " if t["selected"] else "") + t["label"] for t in items) or "none"
                typer.echo(f"{kind + ':':<11}{names}")

    _run(go)


@page_app.command("dump")
def page_dump() -> None:
    """What every frame of the visible tab holds (videos, tracks, menu labels), to write new player adapters. Not stored."""
    _run(lambda: _print(_api("POST", "/api/v1/admin/page/dump")))


@app.command("ytdlp-update")
def ytdlp_update() -> None:
    """Update yt-dlp (and Deno weekly) now."""
    candidates = [
        Path(os.environ.get("PITV_ROOT", "")) / "pi/lib/ytdlp-update.sh",
        Path.home() / "pitv/pi/lib/ytdlp-update.sh",
        Path(__file__).resolve().parents[3] / "pi/lib/ytdlp-update.sh",
    ]
    script = next((c for c in candidates if c.is_file()), None)
    if script is None:
        _fail("pi/lib/ytdlp-update.sh not found (deploy the repo first: tools/deploy.sh)")
    raise typer.Exit(subprocess.run([str(script)], check=False).returncode)  # noqa: S603


@launcher_app.command("render")
def launcher_render() -> None:
    """Regenerate the Flex Launcher config from apps.yaml (E06)."""
    from pathlib import Path

    from . import paths
    from .config import ConfigManager
    from .services import launcher

    cm = ConfigManager(paths.config_dir(), paths.state_dir())
    try:
        bundle = cm.load()
    except Exception as exc:
        _fail(str(exc))
    dest = Path.home() / ".config" / "flex-launcher" / "config.ini"
    text = launcher.render(
        bundle.apps, icon_dir=Path.home() / ".config" / "flex-launcher" / "icons", backgrounds_dir=paths.config_dir() / "backgrounds"
    )
    icons_dir = Path.home() / ".config" / "flex-launcher" / "icons"
    icons_changed = launcher.write_icons(bundle.apps, icons_dir, paths.config_dir() / "icons")
    changed = launcher.write(text, dest)
    typer.echo(f"{dest}: {'updated' if changed else 'unchanged'}; icons in {icons_dir}: {'updated' if icons_changed else 'unchanged'}")


# -------------------------------------------------------------------- devices


@devices_app.command("list")
def devices_list(as_json: JsonOpt = False) -> None:
    """List paired devices."""

    def go() -> None:
        devices = _api("GET", "/api/v1/devices")["devices"]
        if as_json:
            _print({"devices": devices})
            return
        if not devices:
            typer.echo("no paired devices")
        for d in devices:
            typer.echo(f"{d['id']}  {d['name']:<24} {d['platform']:<8} paired {d['paired_at']} last_seen {d.get('last_seen')}")

    _run(go)


@devices_app.command("revoke")
def devices_revoke(device_id: str) -> None:
    """Revoke a device (its token stops working and live connections close)."""

    def go() -> None:
        _api("DELETE", f"/api/v1/devices/{device_id}")
        typer.echo(f"revoked {device_id}")

    _run(go)


@devices_app.command("add")
def devices_add(name: Annotated[str, typer.Option("--name", help="label, e.g. 'iPhone Shortcut'")]) -> None:
    """Create a device token without the TV flow (for Shortcuts). The token is printed once."""

    def go() -> None:
        r = _api("POST", "/api/v1/devices", json={"name": name, "platform": "other"})
        typer.echo(f"device {r['device_id']} created. Token (shown once):")
        typer.echo(r["token"])

    _run(go)


@app.command()
def version() -> None:
    """Print the pitvctl version."""
    typer.echo(__version__)


def main() -> None:
    try:
        app()
    except CliError as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(exc.code) from exc


if __name__ == "__main__":
    main()


# ------------------------------------------------------------- backup/restore (E14-S07)

_BACKUP_NAMES = {"config.yaml", "apps.yaml", "actions.yaml", "backgrounds"}


def _safe_member(name: str) -> bool:
    p = Path(name)
    return not p.is_absolute() and ".." not in p.parts and (p.parts[0] in _BACKUP_NAMES or name == "devices.json")


@app.command()
def backup(
    out: Annotated[Path, typer.Argument(help="Tarball to write")],
    with_devices: Annotated[bool, typer.Option("--with-devices", help="Also include devices.json (token hashes)")] = False,
) -> None:
    """Write ~/.config/pitv (config, apps, actions) to a .tar.gz."""
    import tarfile

    cfg = paths.config_dir()
    if not cfg.is_dir():
        _fail(f"no config directory at {cfg}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(out, "w:gz") as tar:
        for item in sorted(cfg.iterdir()):
            if item.name in _BACKUP_NAMES:
                tar.add(item, arcname=item.name)
        if with_devices and paths.devices_file().exists():
            tar.add(paths.devices_file(), arcname="devices.json")
    os.chmod(out, 0o600)
    typer.echo(f"wrote {out}")


@app.command()
def restore(file: Annotated[Path, typer.Argument(help="Tarball made by `pitvctl backup`")]) -> None:
    """Validate and restore a backup (existing files are saved as *.bak)."""
    import tarfile

    if not file.is_file():
        _fail(f"{file} not found")
    try:
        with tarfile.open(file, "r:gz") as tar:
            members = tar.getmembers()
            bad = [m.name for m in members if not (m.isfile() or m.isdir()) or not _safe_member(m.name)]
            if bad or not any(m.name == "config.yaml" for m in members):
                _fail(f"not a valid Pi TV backup (unexpected entries: {', '.join(bad) or 'config.yaml missing'})")
            cfg = paths.config_dir()
            cfg.mkdir(parents=True, exist_ok=True)
            for m in members:
                dest = paths.devices_file() if m.name == "devices.json" else cfg / m.name
                if m.isdir():
                    dest.mkdir(parents=True, exist_ok=True)
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                if dest.exists():
                    shutil.copy2(dest, dest.with_name(dest.name + ".bak"))
                src = tar.extractfile(m)
                assert src is not None
                dest.write_bytes(src.read())
                if m.name == "devices.json":
                    os.chmod(dest, 0o600)
    except tarfile.TarError as exc:
        _fail(f"cannot read {file}: {exc}")
    typer.echo("restored; run `pitvctl reload` (or restart the hub) to apply")


@app.command("self-update")
def self_update_cmd(root: Annotated[Path | None, typer.Option(help="Checkout to update (default ~/pitv)")] = None) -> None:
    """Pull ~/pitv, reinstall, restart and run doctor; roll back to the previous commit if that fails."""
    from .selfupdate import self_update

    res = self_update(root or Path.home() / "pitv")
    typer.echo(res.message)
    raise typer.Exit(0 if res.ok else 1)


@app.command("tls")
def tls_cmd(mode: Annotated[str, typer.Argument(help="on | off | status")]) -> None:
    """Enable or disable the pinned TLS mode (edits config.yaml; restart the hub and re-pair phones afterwards)."""
    import re

    from .tlsswitch import set_tls

    cfgfile = paths.config_dir() / "config.yaml"
    if mode == "status":
        typer.echo("on" if re.search(r"^\s+tls:\s*true", cfgfile.read_text() if cfgfile.exists() else "", re.M) else "off")
        return
    if mode not in ("on", "off"):
        _fail("mode must be on, off or status")
    changed = set_tls(cfgfile, mode == "on")
    typer.echo(f"tls {mode}" + ("" if changed else " (already)"))
    typer.echo("Restart with: systemctl --user restart pitv-hub, then re-pair every phone.")
