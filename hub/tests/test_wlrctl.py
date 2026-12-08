from __future__ import annotations

from pitv_hub.backends.base import RunResult
from pitv_hub.backends.fake import FakeProcess
from pitv_hub.backends.wlrctl import WlrctlBackend, parse_list


def test_parse_list_skips_junk_and_keeps_titles_with_colons() -> None:
    out = "mpv: file.mp4\npitv-launcher: Pi TV\nbrave-browser: Netflix: Home\nnonsense\n: no app id\n"
    assert parse_list(out) == [("mpv", "file.mp4"), ("pitv-launcher", "Pi TV"), ("brave-browser", "Netflix: Home")]


async def test_list_focus_minimize_close_use_app_id_matchers() -> None:
    p = FakeProcess()
    p.results[("wlrctl", "toplevel", "list")] = RunResult(0, "mpv: a\nmpv: b\npitv-launcher: Pi TV\n")
    p.results[("wlrctl", "toplevel", "find", "app_id:mpv", "state:focused")] = RunResult(0, "")
    p.default_result = RunResult(1, "")
    b = WlrctlBackend(p)
    wins = await b.list()
    assert [w.app_id for w in wins] == ["mpv", "pitv-launcher"]
    assert wins[0].focused and not wins[1].focused
    assert (await b.focused()) is not None
    p.default_result = RunResult(0, "")
    assert await b.focus("mpv") and await b.minimize("mpv") and await b.close("mpv")
    argvs = [tuple(c[1][0]) for c in p.calls if c[0] == "run"]
    assert ("wlrctl", "toplevel", "focus", "app_id:mpv") in argvs


async def test_failures_do_not_raise() -> None:
    p = FakeProcess()
    p.default_result = RunResult(127, "cannot start")
    b = WlrctlBackend(p)
    assert await b.list() == []
    assert await b.focused() is None
    assert not await b.focus("x")
