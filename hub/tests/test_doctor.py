from __future__ import annotations

from pitv_hub.app import HubContext
from pitv_hub.doctor import CheckResult, exit_code, run_checks


async def test_fake_mode_skips_hardware_checks_and_passes(hub: HubContext) -> None:
    results = await run_checks(hub)
    by_id = {r.id: r for r in results}
    assert by_id["hub.running"].status == "ok"
    hardware = [r for r in results if r.id not in ("hub.running", "hub.port", "web.client", "push", "apps.link_app")]
    assert hardware and all(r.status == "skipped" for r in hardware)
    assert len({r.id for r in results}) == len(results)  # unique ids
    # the hub port is real even in fake mode (nothing listens in this test)
    assert by_id["hub.port"].status == "fail"
    assert by_id["hub.port"].fix
    assert by_id["push"].status == "ok" and "off" in by_id["push"].detail  # push is off by default: nothing is sent


async def test_covers_the_checks_listed_in_the_story(hub: HubContext) -> None:
    ids = {r.id for r in await run_checks(hub)}
    assert ids >= {
        "session.wayland", "session.labwc", "session.wayland_display", "input.uinput", "input.wtype", "windows.wlrctl",
        "versions.mpv", "versions.yt_dlp", "versions.deno", "ytdlp.js_runtime", "cec.device", "audio.sink", "avahi.service",
        "launcher.running", "overlay.running", "uxplay.unit", "power.throttled", "power.cpu_temp", "disk.free", "hub.port", "timer.ytdlp",
    }  # fmt: skip


async def test_without_a_hub_the_cli_fallback_reports_it_first() -> None:
    results = await run_checks(None)
    hub_check = next(r for r in results if r.id == "hub.running")
    assert hub_check.status == "fail" and "pitv-hub" in hub_check.fix
    assert exit_code(results) == 1


def test_exit_code_is_nonzero_only_on_failure() -> None:
    assert exit_code([CheckResult("a", "ok", ""), CheckResult("b", "warn", ""), CheckResult("c", "skipped", "")]) == 0
    assert exit_code([CheckResult("a", "ok", ""), CheckResult("b", "fail", "")]) == 1
