"""E15-S02: the hub serves the browser client from ``web/app`` (static files, security headers, no way out of the root)."""

from __future__ import annotations

import gzip
import json
import re
from pathlib import Path
from typing import Any

import httpx
import pytest

from pitv_hub.api.http import create_app
from pitv_hub.api.webclient import TYPES, locate, page_headers, resolve_root
from pitv_hub.app import HubContext, build_context
from pitv_hub.config import ConfigError, WebCfg
from pitv_hub.doctor import run_checks

from .conftest import Live

REPO = Path(__file__).resolve().parents[2]
WEB = REPO / "web" / "app"
BUDGET_BYTES = 150 * 1024  # FR-WCL-10: first load, compressed


def _client(hub: HubContext, ip: str = "192.168.1.50", channel: str = "lan") -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=create_app(hub, channel), client=(ip, 5555))  # type: ignore[arg-type]
    return httpx.AsyncClient(transport=transport, base_url="http://pitv.local:8765")


def _hub_with(dirs: Any, clock: Any, web_yaml: str) -> HubContext:
    cfg, state = dirs
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / "config.yaml").write_text("hub:\n  id: x\n" + web_yaml)
    return build_context(config_dir=cfg, state_dir=state, fake=True, clock=clock)


def _site(tmp_path: Path) -> Path:
    """A small web root plus things next to it that must never be reachable."""
    site = tmp_path / "site"
    (site / "sub").mkdir(parents=True)
    (site / "index.html").write_text("<!doctype html><title>t</title>")
    (site / "app.css").write_text("body{color:red}" * 40)
    (site / "sub" / "x.js").write_text("export const x = 1;\n")
    (site / "tiny.txt").write_text("hi")
    (site / ".secret").write_text("dotfile")
    (site / ".hidden.txt").write_text("dotfile")
    (site / "notes.php").write_text("<?php ?>")
    (site / "data.map").write_text("{}")
    (tmp_path / "outside.txt").write_text("outside the root")
    (site / "link.txt").symlink_to(tmp_path / "outside.txt")
    return site


# ------------------------------------------------------------------ serving and headers


async def test_root_serves_the_page_with_security_headers(live: Live) -> None:
    async with live.client() as c:
        r = await c.get("/")
    assert r.status_code == 200
    assert r.headers["content-type"] == "text/html; charset=utf-8"
    assert r.content == (WEB / "index.html").read_bytes()
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["referrer-policy"] == "no-referrer"
    assert r.headers["cache-control"] == "no-cache"
    assert r.headers["etag"].startswith('"') and "accept-encoding" in r.headers["vary"].lower()
    csp = {d.split(" ", 1)[0]: d.split(" ", 1)[1] for d in r.headers["content-security-policy"].split("; ")}
    assert csp["default-src"] == "'none'"
    assert csp["script-src"] == "'self'" and csp["style-src"] == "'self'"
    assert csp["img-src"] == "'self' data: https:"
    assert csp["connect-src"] == f"'self' ws://127.0.0.1:{live.port} wss://127.0.0.1:{live.port}"
    assert csp["manifest-src"] == "'self'" and csp["base-uri"] == "'none'"
    assert csp["form-action"] == "'self'" and csp["frame-ancestors"] == "'none'"


@pytest.mark.parametrize("host", ["evil.example.com/x; script-src *", "a b", "", "x;y", "[::1", "h:99999999"])
def test_a_odd_host_header_never_reaches_the_csp(host: str) -> None:
    assert page_headers(host)["Content-Security-Policy"].count("connect-src 'self';") == 1


async def test_every_shipped_file_is_served_with_the_right_type(live: Live) -> None:
    files = [p for p in WEB.rglob("*") if p.is_file()]
    assert files, "web/app is empty"
    async with live.client() as c:
        for path in files:
            rel = path.relative_to(WEB).as_posix()
            r = await c.get(f"/app/{rel}")
            assert r.status_code == 200, rel
            assert r.headers["content-type"] == TYPES[path.suffix], rel
            assert r.content == path.read_bytes(), rel
            assert r.headers["content-security-policy"] and r.headers["x-content-type-options"] == "nosniff", rel
    assert TYPES[".js"].startswith("text/javascript") and TYPES[".webmanifest"] == "application/manifest+json"


async def test_gzip_only_when_asked_and_worth_it(hub: HubContext, dirs: Any, clock: Any, tmp_path: Path) -> None:
    site = _site(tmp_path)
    hub = _hub_with(dirs, clock, f"web:\n  root: {site}\n")
    async with _client(hub) as c:
        packed = await c.get("/app/app.css", headers={"Accept-Encoding": "gzip"})
        plain = await c.get("/app/app.css", headers={"Accept-Encoding": "identity"})
        tiny = await c.get("/app/tiny.txt", headers={"Accept-Encoding": "gzip"})
    assert packed.headers["content-encoding"] == "gzip" and packed.content == (site / "app.css").read_bytes()
    assert int(packed.headers["content-length"]) < len((site / "app.css").read_bytes())
    assert "content-encoding" not in plain.headers and plain.content == (site / "app.css").read_bytes()
    assert "content-encoding" not in tiny.headers and tiny.content == b"hi"  # under the size threshold
    assert packed.headers["etag"] != plain.headers["etag"]  # one validator per representation


async def test_conditional_requests_answer_304(live: Live) -> None:
    async with live.client() as c:
        first = await c.get("/app/app.css", headers={"Accept-Encoding": "identity"})
        etag = first.headers["etag"]
        again = await c.get("/app/app.css", headers={"If-None-Match": etag, "Accept-Encoding": "identity"})
        stale = await c.get("/app/app.css", headers={"If-None-Match": '"nope"', "Accept-Encoding": "identity"})
    assert again.status_code == 304 and again.content == b"" and again.headers["etag"] == etag
    assert again.headers["content-security-policy"]
    assert stale.status_code == 200 and stale.content == first.content


async def test_head_reports_the_length_without_a_body(live: Live) -> None:
    async with live.client() as c:
        get = await c.get("/", headers={"Accept-Encoding": "identity"})
        head = await c.request("HEAD", "/", headers={"Accept-Encoding": "identity"})
    assert head.status_code == 200 and head.content == b""
    assert int(head.headers["content-length"]) == len(get.content)


async def test_edited_files_are_picked_up_without_a_restart(dirs: Any, clock: Any, tmp_path: Path) -> None:
    site = _site(tmp_path)
    hub = _hub_with(dirs, clock, f"web:\n  root: {site}\n")
    async with _client(hub) as c:
        first = await c.get("/app/sub/x.js")
        (site / "sub" / "x.js").write_text("export const x = 22222;\n")
        second = await c.get("/app/sub/x.js")
    assert first.text == "export const x = 1;\n" and second.text == "export const x = 22222;\n"
    assert first.headers["etag"] != second.headers["etag"]


# ------------------------------------------------------------ source filter and channels


@pytest.mark.parametrize("ip", ["8.8.8.8", "100.64.1.2", "2001:4860:4860::8888"])
async def test_non_local_sources_cannot_load_the_page(hub: HubContext, ip: str) -> None:
    async with _client(hub, ip) as c:
        for path in ("/", "/app/main.js", "/app/index.html"):
            r = await c.get(path)
            assert r.status_code == 403 and r.json()["error"]["code"] == "forbidden_source", (ip, path)


async def test_the_page_needs_no_token(hub: HubContext) -> None:
    async with _client(hub) as c:
        assert (await c.get("/")).status_code == 200
        assert (await c.get("/app/main.js")).status_code == 200
        assert (await c.get("/api/v1/state")).status_code == 401  # the API behind it still does


async def test_the_admin_socket_does_not_serve_the_client(hub: HubContext) -> None:
    transport = httpx.ASGITransport(app=create_app(hub, "admin"))
    async with httpx.AsyncClient(transport=transport, base_url="http://hub") as c:
        for path in ("/", "/app/main.js", "/app/index.html"):
            assert (await c.get(path)).status_code == 404, path


# ------------------------------------------------------------------ nothing outside the root


@pytest.mark.parametrize(
    "url",
    [
        "/app/%2e%2e/outside.txt",
        "/app/..%2foutside.txt",
        "/app/%2e%2e%2foutside.txt",
        "/app/sub/%2e%2e/%2e%2e/outside.txt",
        "/app//etc/passwd",
        "/app/sub//x.js",
        "/app/.secret",
        "/app/.hidden.txt",
        "/app/sub/.%2e/index.html",
        "/app/link.txt",  # a symlink that leaves the root
        "/app/%00",
        "/app/index.html%00.png",
        "/app/a%5Cb",
        "/app/notes.php",  # not on the type list
        "/app/data.map",
        "/app/sub",  # a directory
        "/app/",
        "/app/nothing.js",
    ],
)
async def test_nothing_outside_the_root_or_off_the_type_list_is_served(dirs: Any, clock: Any, tmp_path: Path, url: str) -> None:
    site = _site(tmp_path)
    hub = _hub_with(dirs, clock, f"web:\n  root: {site}\n")
    async with _client(hub) as c:
        r = await c.get(url)
    assert r.status_code == 404, (url, r.text[:80])
    assert r.json()["error"]["code"] == "not_found"
    assert "outside the root" not in r.text and "dotfile" not in r.text


def test_locate_maps_only_real_files_inside_the_root(tmp_path: Path) -> None:
    root = _site(tmp_path).resolve()
    assert locate(root, "index.html") == root / "index.html"
    assert locate(root, "sub/x.js") == root / "sub" / "x.js"
    for bad in (
        "",
        "..",
        "../outside.txt",
        "sub/../../outside.txt",
        ".secret",
        ".hidden.txt",
        "sub/",
        "link.txt",
        "notes.php",
        "a\\b",
        "x\x00.js",
    ):
        assert locate(root, bad) is None, bad


# ------------------------------------------------------------------------ config switches


async def test_disabled_client_is_404_but_the_api_stays_up(dirs: Any, clock: Any) -> None:
    hub = _hub_with(dirs, clock, "web:\n  enabled: false\n")
    async with _client(hub) as c:
        for path in ("/", "/app/main.js"):
            r = await c.get(path)
            assert r.status_code == 404 and "disabled" in r.json()["error"]["message"]
        assert (await c.get("/api/v1/info")).status_code == 200


async def test_reload_switches_the_client_off_and_on(dirs: Any, clock: Any) -> None:
    hub = _hub_with(dirs, clock, "")
    cfg, _ = dirs
    async with _client(hub) as c:
        assert (await c.get("/")).status_code == 200
        (cfg / "config.yaml").write_text("hub:\n  id: x\nweb:\n  enabled: false\n")
        hub.config.reload()
        assert (await c.get("/")).status_code == 404
        (cfg / "config.yaml").write_text("hub:\n  id: x\n")
        hub.config.reload()
        assert (await c.get("/")).status_code == 200


async def test_missing_root_is_a_404_not_a_crash(dirs: Any, clock: Any, tmp_path: Path) -> None:
    hub = _hub_with(dirs, clock, f"web:\n  root: {tmp_path / 'nope'}\n")
    async with _client(hub) as c:
        r = await c.get("/")
    assert r.status_code == 404 and "web.root" in r.json()["error"]["message"]


def test_root_resolution(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    site = _site(tmp_path)
    monkeypatch.setenv("PITV_ROOT", str(tmp_path))
    assert resolve_root(WebCfg(root=str(site))) == site.resolve()  # absolute
    assert resolve_root(WebCfg(root="site")) == site.resolve()  # relative to the checkout
    assert resolve_root(WebCfg()) is None  # default web/app is missing under this fake checkout
    (tmp_path / "web" / "app").mkdir(parents=True)
    (tmp_path / "web" / "app" / "index.html").write_text("x")
    assert resolve_root(WebCfg()) == (tmp_path / "web" / "app").resolve()
    assert resolve_root(WebCfg(root=str(tmp_path / "web"))) is None  # no index.html in it


def test_config_defaults_and_strictness(dirs: Any, clock: Any) -> None:
    hub = _hub_with(dirs, clock, "")
    web = hub.config.bundle.config.web
    assert web.enabled is True and web.root == ""
    with pytest.raises(ConfigError):
        _hub_with((dirs[0].parent / "c2", dirs[1].parent / "s2"), clock, "web:\n  bogus: 1\n")


# ------------------------------------------------------------------------------ doctor


async def test_doctor_reports_where_to_open_the_client(hub: HubContext) -> None:
    check = next(r for r in await run_checks(hub) if r.id == "web.client")
    assert check.status == "ok" and ".local:8765/" in check.detail and str(WEB) in check.detail


async def test_doctor_warns_when_the_files_are_missing(dirs: Any, clock: Any, tmp_path: Path) -> None:
    hub = _hub_with(dirs, clock, f"web:\n  root: {tmp_path / 'nope'}\n")
    check = next(r for r in await run_checks(hub) if r.id == "web.client")
    assert check.status == "warn" and "deploy" in check.fix


async def test_doctor_skips_when_disabled_or_without_a_hub(dirs: Any, clock: Any) -> None:
    hub = _hub_with(dirs, clock, "web:\n  enabled: false\n")
    assert next(r for r in await run_checks(hub) if r.id == "web.client").status == "skipped"
    assert next(r for r in await run_checks(None) if r.id == "web.client").status == "skipped"


# ------------------------------------------------------- what we ship (FR-WCL-01, FR-WCL-10)

_REF = re.compile(r"""(?:src|href)=["'](/app/[^"'#?]+)["']""")
_IMPORT = re.compile(
    r"""(?:^|\n)[ \t]*(?:import\s*(?:[\w*{}\s,$]+?\s*from\s*)?|export\s*(?:\*|\{[^}]*\})\s*from\s*)["']([^"']+)["']|\bimport\(\s*["']([^"']+)["']\s*\)"""
)


def _first_load_files() -> set[Path]:
    """index.html plus everything it references, following ES module imports."""
    seen: set[Path] = set()
    todo = [WEB / "index.html"]
    while todo:
        path = todo.pop()
        if path in seen:
            continue
        seen.add(path)
        text = path.read_text(encoding="utf-8") if path.suffix in (".html", ".js", ".mjs") else ""  # icons are binary
        if path.suffix == ".html":
            todo += [WEB / ref.removeprefix("/app/") for ref in _REF.findall(text)]
        elif path.suffix in (".js", ".mjs"):
            for static, dynamic in _IMPORT.findall(text):
                spec = static or dynamic
                assert spec.startswith("."), f"{path.name} imports {spec!r}: only relative imports are allowed (no npm, no URLs)"
                todo.append((path.parent / spec).resolve())
    return seen


def test_first_load_fits_the_size_budget() -> None:
    files = _first_load_files()
    assert {p.name for p in files} >= {"index.html", "main.js", "app.css"}
    total = sum(len(gzip.compress(p.read_bytes(), compresslevel=9)) for p in files)
    assert total <= BUDGET_BYTES, f"first load is {total} bytes compressed (budget {BUDGET_BYTES})"


def test_pages_have_no_inline_code_and_no_outside_references() -> None:
    for path in (p for p in WEB.rglob("*") if p.suffix in (".html", ".css", ".js", ".mjs")):
        text = path.read_text(encoding="utf-8")
        urls = text.replace("http://www.w3.org/2000/svg", "")  # the SVG namespace is an identifier, never fetched
        assert "http://" not in urls and "https://" not in urls, f"{path.name}: external URL (no CDN, ADR-015)"
        if path.suffix == ".html":
            assert not re.search(r"<script(?![^>]*\bsrc=)", text), f"{path.name}: inline <script>"
            assert "<style" not in text and not re.search(r"\sstyle\s*=", text), f"{path.name}: inline style"
            assert not re.search(r"\son[a-z]+\s*=", text), f"{path.name}: inline event handler"
        if path.suffix in (".js", ".mjs"):
            assert "eval(" not in text and "new Function(" not in text, f"{path.name}: eval"
            # hub and user text must only ever enter the page as text nodes; the CSP also blocks inline styles
            code = re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.DOTALL)
            for bad in (
                r"\.innerHTML\b",
                r"\.outerHTML\b",
                r"insertAdjacentHTML",
                r"document\.write",
                r"setAttribute\(\s*['\"]style",
                r"\.cssText\b",
            ):
                assert not re.search(bad, code), f"{path.name}: {bad}"


def test_web_has_no_node_tooling_or_third_party_code() -> None:
    web = REPO / "web"
    banned = {"package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "node_modules", "bun.lockb", "deno.lock"}
    present = {p.name for p in web.rglob("*") if p.name in banned}
    assert not present, f"web/ must stay build-free and dependency-free: {sorted(present)}"
    assert (web / "deno.json").is_file() and '"check"' in (web / "deno.json").read_text() and '"test"' in (web / "deno.json").read_text()


def test_the_client_has_no_code_path_that_reads_or_stores_a_token() -> None:
    """FR-WCL-03: the session lives in an HttpOnly cookie; page scripts never see a token (comments may say so).

    ``core/prefs.js`` is the one file allowed to use ``localStorage``, for non-secret preferences; it must not
    mention a token either.
    """
    forbidden = re.compile(
        r"\btoken\b|[?&]token=|\bauthorization\b|\bbearer\b|\bsessionStorage\b|document\.cookie|\bindexedDB\b",
        re.IGNORECASE,
    )
    local_storage = re.compile(r"\blocalStorage\b")
    checked = 0
    for path in WEB.rglob("*.js"):
        code = re.sub(r"/\*.*?\*/|//[^\n]*", "", path.read_text(encoding="utf-8"), flags=re.DOTALL)
        hit = forbidden.search(code)
        assert hit is None, f"{path.relative_to(REPO)}: {hit and hit.group(0)!r} in code"
        if path.name != "prefs.js":
            assert local_storage.search(code) is None, f"{path.relative_to(REPO)}: localStorage outside core/prefs.js"
        checked += 1
    assert checked >= 6, "expected the core modules to be checked"


def test_manifest_icons_and_head_links() -> None:
    manifest = json.loads((WEB / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert manifest["name"] == "Pi TV" and manifest["display"] == "standalone"
    assert manifest["start_url"] == "/" and manifest["scope"] == "/"
    assert manifest["theme_color"] == manifest["background_color"] == "#101216"
    sizes = {i["sizes"] for i in manifest["icons"]}
    assert {"any", "192x192", "512x512"} <= sizes
    for icon in manifest["icons"]:
        assert (WEB / icon["src"].removeprefix("/app/")).is_file(), icon["src"]
    html = (WEB / "index.html").read_text(encoding="utf-8")
    for rel, href in (
        ("manifest", "/app/manifest.webmanifest"),
        ("icon", "/app/icons/icon.svg"),
        ("apple-touch-icon", "/app/icons/apple-touch-icon.png"),
    ):
        assert re.search(rf'<link[^>]*rel="{rel}"[^>]*href="{re.escape(href)}"', html), rel
        assert (WEB / href.removeprefix("/app/")).is_file()
    assert 'name="theme-color"' in html and 'name="viewport"' in html and "viewport-fit=cover" in html
    assert 'name="apple-mobile-web-app-title"' in html


def _png_size(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR"
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def test_png_icons_have_the_advertised_sizes_and_are_opaque() -> None:
    assert _png_size(WEB / "icons" / "apple-touch-icon.png") == (180, 180)
    assert _png_size(WEB / "icons" / "icon-192.png") == (192, 192)
    assert _png_size(WEB / "icons" / "icon-512.png") == (512, 512)
    for name in ("apple-touch-icon.png", "icon-192.png", "icon-512.png"):
        assert (WEB / "icons" / name).read_bytes()[25] == 2, f"{name} must be RGB (no alpha): iOS paints transparency black"


def test_stylesheet_rules_for_phones() -> None:
    css = (WEB / "app.css").read_text(encoding="utf-8")
    root = css[css.index(":root") : css.index("}", css.index(":root"))]
    for token in ("--bg", "--fg", "--accent", "--surface", "--line", "--tap: 3rem"):
        assert token in root, token  # dark theme tokens live in one place
    assert "touch-action: manipulation" in css
    assert "prefers-reduced-motion: reduce" in css
    for side in ("top", "right", "bottom", "left"):
        assert f"env(safe-area-inset-{side})" in css, side
    assert not re.search(r"font-size:\s*[\d.]+px", css), "font sizes are in rem so browser text zoom works"
    assert re.search(r"\.btn\s*\{[^}]*min-height:\s*var\(--tap\)", css), "buttons are at least 3rem tall"
    assert re.search(r"max-width:\s*var\(--column\)", css), "a centered column keeps wide screens usable"


# ------------------------------------------------------------------ launcher glyphs for the Apps and Actions tiles


def _png_width(data: bytes) -> int:
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR"
    return int.from_bytes(data[16:20], "big")


async def test_glyphs_are_the_launchers_pngs_with_the_page_security_headers(hub: HubContext) -> None:
    async with _client(hub) as c:
        r = await c.get("/app/glyphs/smart_display.png")
        assert r.status_code == 200 and r.headers["content-type"] == "image/png"
        assert _png_width(r.content) == 128  # the default size
        assert r.headers["x-content-type-options"] == "nosniff" and r.headers["content-security-policy"]
        etag = r.headers["etag"]
        again = await c.get("/app/glyphs/smart_display.png", headers={"If-None-Match": etag})
        head = await c.request("HEAD", "/app/glyphs/smart_display.png")
    assert again.status_code == 304 and again.content == b""
    assert head.status_code == 200 and head.content == b"" and int(head.headers["content-length"]) == len(r.content)


async def test_unknown_names_get_the_generic_glyph_and_sizes_are_limited(hub: HubContext) -> None:
    async with _client(hub) as c:
        generic = await c.get("/app/glyphs/apps.png")
        unknown = [await c.get(f"/app/glyphs/never_heard_of_{i}.png") for i in range(5)]
        movie = await c.get("/app/glyphs/movie.png")
        small = await c.get("/app/glyphs/movie.png?size=64")
        big = await c.get("/app/glyphs/movie.png?size=256")
        odd = [await c.get(f"/app/glyphs/movie.png?size={v}") for v in ("9999", "0", "abc", "-5")]
    assert all(u.content == generic.content for u in unknown), "unknown names fall back to the generic glyph"
    assert movie.content != generic.content
    assert [_png_width(small.content), _png_width(big.content)] == [64, 256]
    assert all(_png_width(o.content) == 128 for o in odd), "a size that is not offered gets the default"


@pytest.mark.parametrize("name", ["Bad", "a.b", "a-b", "x" * 41, "..%2f..%2fetc", "a b", "%00"])
async def test_glyph_names_are_plain_lowercase_words(hub: HubContext, name: str) -> None:
    async with _client(hub) as c:
        r = await c.get(f"/app/glyphs/{name}.png")
    assert r.status_code == 404


async def test_glyphs_follow_the_web_client_switch_the_filter_and_the_admin_socket(dirs: Any, clock: Any) -> None:
    off = _hub_with(dirs, clock, "web:\n  enabled: false\n")
    async with _client(off) as c:
        assert (await c.get("/app/glyphs/movie.png")).status_code == 404
    on = build_context(config_dir=dirs[0].parent / "c2", state_dir=dirs[1].parent / "s2", fake=True, clock=clock)
    async with _client(on, ip="8.8.8.8") as c:
        assert (await c.get("/app/glyphs/movie.png")).status_code == 403
    async with _client(on, channel="admin") as c:
        assert (await c.get("/app/glyphs/movie.png")).status_code == 404


async def test_the_glyph_route_does_not_hide_the_pages_own_icons(hub: HubContext) -> None:
    async with _client(hub) as c:
        r = await c.get("/app/icons/icon-192.png")
    assert r.status_code == 200 and _png_width(r.content) == 192


async def test_send_serves_the_page_so_the_client_can_confirm_a_handed_over_link(live: Live) -> None:
    async with live.client() as c:
        index = await c.get("/", headers={"Accept-Encoding": "identity"})
        send = await c.get("/send?url=https%3A%2F%2Fyoutu.be%2Fabc", headers={"Accept-Encoding": "identity"})
        head = await c.request("HEAD", "/send")
        other = await c.get("/sender")
    assert send.status_code == 200 and send.content == index.content
    assert send.headers["content-type"] == "text/html; charset=utf-8" and send.headers["content-security-policy"]
    assert head.status_code == 200 and head.content == b""
    assert other.status_code == 404, "only /send, not anything that starts with it"


async def test_send_is_not_on_the_admin_socket_nor_for_strangers(hub: HubContext) -> None:
    transport = httpx.ASGITransport(app=create_app(hub, "admin"))
    async with httpx.AsyncClient(transport=transport, base_url="http://hub") as c:
        assert (await c.get("/send")).status_code == 404
    async with _client(hub, "8.8.8.8") as c:
        assert (await c.get("/send")).status_code == 403
