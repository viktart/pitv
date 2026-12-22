"""``pitvctl doctor``: dependency, permission and session checks with actionable fixes (E02-S08).

Runs inside the hub (it has the graphical session environment) via ``GET /api/v1/admin/doctor``.
If the hub is down the CLI runs :func:`run_checks` with ``hub=None`` and reports that first.
Hardware checks report ``skipped`` in fake mode.
"""

from __future__ import annotations

import asyncio
import glob
import os
import shutil
import socket
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from .app import HubContext

Status = Literal["ok", "warn", "fail", "skipped"]
CHECK_TIMEOUT_S = 4.0


@dataclass
class CheckResult:
    id: str
    status: Status
    detail: str
    fix: str = ""

    def as_dict(self) -> dict[str, str]:
        return {"id": self.id, "status": self.status, "detail": self.detail, "fix": self.fix}


async def _run(argv: Sequence[str], timeout: float = 3.0) -> tuple[int, str]:
    """Run a command; (-1, reason) if it is missing or times out."""
    try:
        proc = await asyncio.create_subprocess_exec(*argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
    except (FileNotFoundError, PermissionError):
        return -1, f"{argv[0]} not found"
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout)
    except TimeoutError:
        proc.kill()
        await proc.wait()
        return -1, f"{argv[0]} timed out"
    return proc.returncode or 0, out.decode("utf-8", "replace").strip()


Check = Callable[["HubContext | None"], Awaitable[CheckResult]]
_HARDWARE: list[tuple[str, Check]] = []
_ALWAYS: list[tuple[str, Check]] = []


def hardware(check_id: str) -> Callable[[Check], Check]:
    def deco(fn: Check) -> Check:
        _HARDWARE.append((check_id, fn))
        return fn

    return deco


def always(check_id: str) -> Callable[[Check], Check]:
    def deco(fn: Check) -> Check:
        _ALWAYS.append((check_id, fn))
        return fn

    return deco


# ------------------------------------------------------------------ always (hub itself)


@always("hub.running")
async def _hub_running(hub: HubContext | None) -> CheckResult:
    if hub is None:
        return CheckResult(
            "hub.running", "fail", "pitv-hub is not reachable on the admin socket", "systemctl --user status pitv-hub; tools/pi-logs.sh"
        )
    return CheckResult("hub.running", "ok", f"hub {hub.info().version}, {len(hub.sessions)} client(s)")


@always("hub.port")
async def _hub_port(hub: HubContext | None) -> CheckResult:
    port = hub.config.bundle.config.hub.port if hub else 8765
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return CheckResult("hub.port", "ok", f"port {port} accepts connections")
    except OSError:
        return CheckResult("hub.port", "fail", f"nothing listens on port {port}", "start the hub: systemctl --user start pitv-hub")


@always("web.client")
async def _web_client(hub: HubContext | None) -> CheckResult:
    """E15-S02: where the browser client can be opened, and whether its files are there."""
    if hub is None:
        return CheckResult("web.client", "skipped", "hub not running")
    cfg = hub.config.bundle.config
    if not cfg.web.enabled:
        return CheckResult("web.client", "skipped", "disabled (web.enabled: false)")
    from .api.webclient import resolve_root
    from .mdns import lan_ip

    root = resolve_root(cfg.web)
    if root is None:
        return CheckResult(
            "web.client",
            "warn",
            "web client files not found (no index.html)",
            "tools/deploy.sh copies web/; or set web.root in config.yaml",
        )
    scheme = "https" if cfg.hub.tls else "http"
    names = [f"{socket.gethostname().split('.')[0]}.local", lan_ip()]
    urls = "  ".join(f"{scheme}://{n}:{cfg.hub.port}/" for n in names)
    return CheckResult("web.client", "ok", f"{urls}  (files: {root})")


# ------------------------------------------------------------------------- hardware


@hardware("session.wayland")
async def _wayland(_hub: HubContext | None) -> CheckResult:
    t = os.environ.get("XDG_SESSION_TYPE", "")
    if t == "wayland":
        return CheckResult("session.wayland", "ok", "XDG_SESSION_TYPE=wayland")
    return CheckResult(
        "session.wayland",
        "fail",
        f"XDG_SESSION_TYPE={t or '(unset)'}",
        "boot the default labwc Wayland session (raspi-config → Advanced → Wayland → labwc); pi/install.sh --only session",
    )


@hardware("session.labwc")
async def _labwc(_hub: HubContext | None) -> CheckResult:
    rc, _ = await _run(["pgrep", "-x", "labwc"])
    if rc == 0:
        return CheckResult("session.labwc", "ok", "labwc is running")
    return CheckResult("session.labwc", "fail", "labwc is not running", "enable desktop autologin (pi/README.md) and reboot")


@hardware("session.wayland_display")
async def _wayland_display(_hub: HubContext | None) -> CheckResult:
    d = os.environ.get("WAYLAND_DISPLAY")
    if d:
        return CheckResult("session.wayland_display", "ok", f"WAYLAND_DISPLAY={d}")
    return CheckResult(
        "session.wayland_display",
        "fail",
        "WAYLAND_DISPLAY is not visible to the hub",
        "the labwc autostart block must run dbus-update-activation-environment (pi/install.sh --only session), then restart pitv-hub",
    )


@hardware("input.uinput")
async def _uinput(_hub: HubContext | None) -> CheckResult:
    if os.access("/dev/uinput", os.W_OK):
        return CheckResult("input.uinput", "ok", "/dev/uinput is writable")
    return CheckResult(
        "input.uinput", "fail", "/dev/uinput is not writable by this user", "pi/install.sh --only uinput, then log out/in (group 'input')"
    )


@hardware("input.wtype")
async def _wtype(_hub: HubContext | None) -> CheckResult:
    if shutil.which("wtype") is None:
        return CheckResult("input.wtype", "fail", "wtype is not installed", "pi/install.sh --only packages")
    rc, out = await _run(["wtype", "-M", "shift", "-m", "shift"])
    if rc == 0:
        return CheckResult("input.wtype", "ok", "wtype can talk to the compositor")
    return CheckResult(
        "input.wtype", "fail", f"wtype failed: {out[:120]}", "check WAYLAND_DISPLAY and that labwc supports virtual-keyboard"
    )


@hardware("windows.wlrctl")
async def _wlrctl(_hub: HubContext | None) -> CheckResult:
    if shutil.which("wlrctl") is None:
        return CheckResult("windows.wlrctl", "fail", "wlrctl is not installed", "pi/install.sh --only packages")
    rc, out = await _run(["wlrctl", "toplevel", "list"])
    if rc == 0:
        return CheckResult("windows.wlrctl", "ok", "wlrctl toplevel list works")
    return CheckResult(
        "windows.wlrctl", "fail", f"wlrctl failed: {out[:120]}", "needs WAYLAND_DISPLAY and wlr-foreign-toplevel-management (labwc)"
    )


async def _version(check_id: str, argv: Sequence[str], fix: str, required: bool = True) -> CheckResult:
    if shutil.which(argv[0]) is None:
        return CheckResult(check_id, "fail" if required else "warn", f"{argv[0]} not found on PATH", fix)
    rc, out = await _run(argv)
    first = out.splitlines()[0] if out else ""
    if rc == 0:
        return CheckResult(check_id, "ok", first)
    return CheckResult(check_id, "fail", f"{' '.join(argv)} exited {rc}: {first[:100]}", fix)


@hardware("versions.mpv")
async def _mpv(_hub: HubContext | None) -> CheckResult:
    from . import paths

    mpv = paths.mpv_binary()
    result = await _version("versions.mpv", [mpv, "--version"], "pi/install.sh --only packages")
    if mpv != "mpv" and result.status == "ok":
        result = CheckResult(result.id, result.status, f"{result.detail} ({mpv})")  # Pi TV's own build (E04-S13)
    return result


@hardware("versions.yt_dlp")
async def _ytdlp(_hub: HubContext | None) -> CheckResult:
    return await _version("versions.yt_dlp", ["yt-dlp", "--version"], "pi/install.sh --only ytdlp")


@hardware("versions.deno")
async def _deno(_hub: HubContext | None) -> CheckResult:
    return await _version("versions.deno", ["deno", "--version"], "pi/install.sh --only deno")


@hardware("ytdlp.js_runtime")
async def _js_runtime(_hub: HubContext | None) -> CheckResult:
    if shutil.which("yt-dlp") is None:
        return CheckResult("ytdlp.js_runtime", "skipped", "yt-dlp missing")
    _, out = await _run(["yt-dlp", "-v"], timeout=CHECK_TIMEOUT_S)
    line = next((ln for ln in out.splitlines() if "JS runtimes" in ln), "")
    if "deno" in line.lower():
        return CheckResult("ytdlp.js_runtime", "ok", line.replace("[debug] ", ""))
    return CheckResult(
        "ytdlp.js_runtime",
        "fail",
        line or "yt-dlp did not report JS runtimes",
        "install Deno (pi/install.sh --only deno) and make sure ~/.deno/bin is on PATH for the hub unit",
    )


@hardware("cec.device")
async def _cec(hub: HubContext | None) -> CheckResult:
    devices = glob.glob("/dev/cec*")
    if not devices:
        return CheckResult(
            "cec.device", "warn", "no /dev/cec* device", "check the HDMI cable/port (use HDMI0) and that the TV has CEC enabled"
        )
    if hub is not None and hub.backends.cec.available:
        status = await hub.backends.cec.power_status()
        if status == "unknown":
            return CheckResult(
                "cec.device", "warn", f"{devices[0]} present, but the TV did not answer", "enable HDMI-CEC in the TV settings"
            )
        return CheckResult("cec.device", "ok", f"{devices[0]}: TV power {status}")
    return CheckResult("cec.device", "ok", f"{devices[0]} present (TV query arrives with E07)")


@hardware("audio.sink")
async def _audio(_hub: HubContext | None) -> CheckResult:
    if shutil.which("wpctl") is None:
        return CheckResult("audio.sink", "fail", "wpctl not found", "pi/install.sh --only packages")
    rc, out = await _run(["wpctl", "inspect", "@DEFAULT_AUDIO_SINK@"])
    if rc != 0:
        return CheckResult("audio.sink", "fail", "no default audio sink", "turn the TV on, then pi/install.sh --only audio")
    desc = next((ln.strip() for ln in out.splitlines() if "node.description" in ln or "node.name" in ln), "")
    if "hdmi" in out.lower():
        return CheckResult("audio.sink", "ok", desc or "HDMI is the default sink")
    return CheckResult("audio.sink", "warn", desc or "default sink is not HDMI", "wpctl status; pi/install.sh --only audio")


@hardware("avahi.service")
async def _avahi(_hub: HubContext | None) -> CheckResult:
    if os.path.exists("/etc/avahi/services/pitv.service"):
        return CheckResult("avahi.service", "ok", "/etc/avahi/services/pitv.service present")
    return CheckResult("avahi.service", "fail", "Avahi service file missing; phones cannot discover the hub", "pi/install.sh --only avahi")


async def _proc_check(check_id: str, pattern: str, epic: str) -> CheckResult:
    rc, _ = await _run(["pgrep", "-f", pattern])
    if rc == 0:
        return CheckResult(check_id, "ok", f"{pattern} is running")
    return CheckResult(check_id, "warn", f"{pattern} is not running", f"installed by {epic}; check the hub log")


@hardware("launcher.running")
async def _launcher(_hub: HubContext | None) -> CheckResult:
    return await _proc_check("launcher.running", "flex-launcher|pitv-launcher", "E06")


@hardware("page.bridge")
async def _page_bridge(hub: HubContext | None) -> CheckResult:
    """E13-S11: the browser extension that reports videos in web pages. Information only: everything else works without it."""
    bridge = hub.page_bridge if hub is not None else None
    if bridge is not None and bridge.connected:
        version = f" {bridge.ext_version}" if bridge.ext_version else ""
        return CheckResult("page.bridge", "ok", f"Page video: extension{version} connected")
    rc, _out = await _run(["pgrep", "-x", "brave"])
    if rc == 0:
        return CheckResult(
            "page.bridge", "ok", "Page video: extension not connected (pi/install.sh --only brave-extension, then restart Brave)"
        )
    return CheckResult("page.bridge", "ok", "Page video: Brave is not running")


@hardware("overlay.running")
async def _overlay(_hub: HubContext | None) -> CheckResult:
    return await _proc_check("overlay.running", "pitv[-_]overlay", "E06")


@hardware("uxplay.unit")
async def _uxplay(_hub: HubContext | None) -> CheckResult:
    rc, out = await _run(["systemctl", "--user", "is-active", "pitv-uxplay"])
    if rc == -1:
        return CheckResult("uxplay.unit", "skipped", out)
    return CheckResult(
        "uxplay.unit", "ok" if out == "active" else "warn", f"pitv-uxplay is {out or 'unknown'}", "optional: toggled by the hub (E12)"
    )


@hardware("power.throttled")
async def _throttled(_hub: HubContext | None) -> CheckResult:
    if shutil.which("vcgencmd") is None:
        return CheckResult("power.throttled", "skipped", "vcgencmd not found (not a Raspberry Pi?)")
    rc, out = await _run(["vcgencmd", "get_throttled"])
    value = out.split("=", 1)[-1].strip()
    if rc == 0 and value == "0x0":
        return CheckResult("power.throttled", "ok", "throttled=0x0")
    return CheckResult("power.throttled", "warn", f"throttled={value}", "use the official 27 W supply and an active cooler")


@hardware("power.cpu_temp")
async def _temp(_hub: HubContext | None) -> CheckResult:
    try:
        with open("/sys/class/thermal/thermal_zone0/temp", encoding="ascii") as fh:
            c = int(fh.read().strip()) / 1000
    except (OSError, ValueError):
        return CheckResult("power.cpu_temp", "skipped", "no thermal sensor")
    if c < 75:
        return CheckResult("power.cpu_temp", "ok", f"{c:.1f} °C")
    return CheckResult("power.cpu_temp", "warn", f"{c:.1f} °C", "improve cooling")


@hardware("disk.free")
async def _disk(_hub: HubContext | None) -> CheckResult:
    free_gb = shutil.disk_usage(os.path.expanduser("~")).free / 1e9
    if free_gb > 2:
        return CheckResult("disk.free", "ok", f"{free_gb:.1f} GB free")
    return CheckResult("disk.free", "fail", f"only {free_gb:.1f} GB free", "free up space (apt clean, old logs)")


@hardware("bluetooth.adapter")
async def _bluetooth(_hub: HubContext | None) -> CheckResult:
    rc, out = await _run(["bluetoothctl", "show"])
    if rc == -1:
        return CheckResult("bluetooth.adapter", "skipped", out)
    if rc == 0 and "Powered: yes" in out:
        return CheckResult("bluetooth.adapter", "ok", "adapter present and powered")
    if rc == 0:
        return CheckResult("bluetooth.adapter", "warn", "adapter is powered off", "bluetoothctl power on")
    return CheckResult("bluetooth.adapter", "warn", "no Bluetooth adapter or service", "systemctl status bluetooth; sudo apt install bluez")


@always("push")
async def _push(hub: HubContext | None) -> CheckResult:
    if hub is None or hub.push_service is None or not hub.push_service.enabled:
        return CheckResult("push", "ok", "off (nothing is sent to Apple)")
    svc = hub.push_service
    if svc.settings.error:
        return CheckResult("push", "fail", svc.settings.error, "pitvctl push enable --key … again, or pitvctl push disable")
    problem = svc.check_key()
    if problem:
        return CheckResult("push", "fail", f"the stored key does not work: {problem}", "pitvctl push enable --key … again")
    rc, _out = await _run(["getent", "hosts", "api.push.apple.com"])
    if rc != 0:
        return CheckResult("push", "warn", "on, but api.push.apple.com does not resolve", "check the Pi's internet connection")
    return CheckResult("push", "ok", f"on, {svc.status()['iphones']} iPhone(s)")


@always("apps.link_app")
async def _link_app(hub: HubContext | None) -> CheckResult:
    """E13-S10: "Open in YouTube" needs an apps.yaml entry with open_urls and url_args. An older apps.yaml has none (a hint, not a failure)."""
    if hub is None or hub.apps_service is None:
        return CheckResult("apps.link_app", "ok", "no hub to ask")
    linked = hub.apps_service.link_apps()
    if linked:
        names = ", ".join(a.id for a in linked)
        return CheckResult("apps.link_app", "ok", f"links open in: {names}")
    if hub.backends.process.available("vacuumtube"):
        return CheckResult(
            "apps.link_app", "warn", "VacuumTube is installed, but no app in apps.yaml opens YouTube links",
            "add open_urls and url_args to the youtube app in ~/.config/pitv/apps.yaml (docs/architecture.md section 3.4)",
        )  # fmt: skip
    return CheckResult("apps.link_app", "ok", "no app opens links (YouTube app not installed)")


@hardware("timer.ytdlp")
async def _timer(_hub: HubContext | None) -> CheckResult:
    rc, out = await _run(["systemctl", "--user", "is-active", "pitv-ytdlp-update.timer"])
    if rc == -1:
        return CheckResult("timer.ytdlp", "skipped", out)
    if out == "active":
        return CheckResult("timer.ytdlp", "ok", "yt-dlp update timer is active")
    return CheckResult("timer.ytdlp", "fail", f"timer is {out or 'inactive'}", "pi/install.sh --only units")


async def _guarded(check_id: str, fn: Check, hub: HubContext | None) -> CheckResult:
    try:
        return await asyncio.wait_for(fn(hub), CHECK_TIMEOUT_S + 2)
    except TimeoutError:
        return CheckResult(check_id, "fail", "check timed out")
    except Exception as exc:  # a broken check must not hide the others
        return CheckResult(check_id, "fail", f"check crashed: {exc!r}")


async def run_checks(hub: HubContext | None) -> list[CheckResult]:
    fake = bool(hub and hub.fake)
    tasks: list[Awaitable[CheckResult]] = [_guarded(i, fn, hub) for i, fn in _ALWAYS]
    for check_id, fn in _HARDWARE:
        if fake:
            tasks.append(_skipped(check_id))
        else:
            tasks.append(_guarded(check_id, fn, hub))
    return list(await asyncio.gather(*tasks))


async def _skipped(check_id: str) -> CheckResult:
    return CheckResult(check_id, "skipped", "fake mode: no hardware")


def exit_code(results: Sequence[CheckResult]) -> int:
    return 1 if any(r.status == "fail" for r in results) else 0
