"""Static files of the browser client (E15-S02, ADR-015): ``GET /`` and ``GET /app/*`` on the LAN channel only.

No authentication (the page must load before pairing) but the source-IP filter still applies. Files come from
``web.root`` (default ``web/app`` of the checkout) and are re-read when they change, so editing a file and
reloading the page is the whole dev loop. Nothing outside that directory can be reached: no dot files, no ``..``,
no symlink that leaves the root, and only a short list of file types.
"""

from __future__ import annotations

import gzip
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import FastAPI, Request, Response

from .. import paths
from ..icons import GLYPHS, render_icon
from . import models as m

if TYPE_CHECKING:
    from ..app import HubContext
    from ..config import WebCfg

TYPES: dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".webmanifest": "application/manifest+json",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
    ".txt": "text/plain; charset=utf-8",
}
COMPRESSIBLE = {".html", ".js", ".mjs", ".css", ".json", ".webmanifest", ".svg", ".txt"}
MIN_GZIP_BYTES = 256
MAX_FILE_BYTES = 1024 * 1024
GLYPH_SIZES = (64, 128, 256)
_GLYPH_NAME = re.compile(r"^[a-z0-9_]{1,40}$")
_HOST = re.compile(r"^(?:[A-Za-z0-9._~-]+|\[[0-9A-Fa-f:.]+\])(?::\d{1,5})?$")


def resolve_root(cfg: WebCfg) -> Path | None:
    """Directory to serve, or None when it does not exist or has no ``index.html``."""
    root = Path(cfg.root).expanduser() if cfg.root else paths.repo_root() / "web" / "app"
    if not root.is_absolute():
        root = paths.repo_root() / root
    root = root.resolve()
    return root if (root / "index.html").is_file() else None


def locate(root: Path, rel: str) -> Path | None:
    """Map a URL path below the root to a real file inside it, or None."""
    if not rel or "\x00" in rel or "\\" in rel:
        return None
    if any(part in ("", ".", "..") or part.startswith(".") for part in rel.split("/")):
        return None
    candidate = (root / rel).resolve()  # follows symlinks, so one that leaves the root fails the next check
    try:
        candidate.relative_to(root)
    except ValueError:
        return None
    if candidate.suffix.lower() not in TYPES or not candidate.is_file():
        return None
    return candidate


@dataclass(frozen=True)
class Asset:
    stamp: tuple[int, int]
    media_type: str
    body: bytes
    gz: bytes | None
    etag: str


class AssetCache:
    """Reads files lazily and again when their mtime or size changes."""

    def __init__(self) -> None:
        self._items: dict[Path, Asset] = {}

    def get(self, path: Path) -> Asset | None:
        try:
            st = path.stat()
        except OSError:
            return None
        if st.st_size > MAX_FILE_BYTES:
            return None
        stamp = (st.st_mtime_ns, st.st_size)
        cached = self._items.get(path)
        if cached is not None and cached.stamp == stamp:
            return cached
        try:
            body = path.read_bytes()
        except OSError:
            return None
        suffix = path.suffix.lower()
        gz: bytes | None = None
        if suffix in COMPRESSIBLE and len(body) >= MIN_GZIP_BYTES:
            packed = gzip.compress(body, compresslevel=9, mtime=0)
            gz = packed if len(packed) < len(body) else None
        asset = Asset(stamp, TYPES[suffix], body, gz, '"' + hashlib.sha1(body, usedforsecurity=False).hexdigest()[:20] + '"')
        self._items[path] = asset
        return asset


def page_headers(host: str | None) -> dict[str, str]:
    """Security headers for every page response (FR-WCL-01, ADR-015).

    ``connect-src`` names the request's own host for WebSockets because older Safari versions do not let ``'self'``
    cover ``ws:``. The host is only used when it looks like a plain host[:port].
    """
    connect = "'self'"
    if host and _HOST.match(host):
        connect += f" ws://{host} wss://{host}"
    csp = "; ".join(
        (
            "default-src 'none'",
            "script-src 'self'",
            "style-src 'self'",
            "img-src 'self' data: https:",
            f"connect-src {connect}",
            "manifest-src 'self'",
            "base-uri 'none'",
            "form-action 'self'",
            "frame-ancestors 'none'",
        )
    )
    return {
        "Content-Security-Policy": csp,
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "no-referrer",
        "Cache-Control": "no-cache",
    }


def _matches(header: str | None, etag: str) -> bool:
    if not header:
        return False
    tags = [t.strip().removeprefix("W/") for t in header.split(",")]
    return "*" in tags or etag in tags


def add_web_routes(app: FastAPI, hub: HubContext) -> None:
    cache = AssetCache()

    async def serve(request: Request, rel: str) -> Response:
        cfg = hub.config.bundle.config.web  # read per request: `pitvctl reload` can switch the client off
        if not cfg.enabled:
            raise m.ApiError("not_found", "The web client is disabled (web.enabled: false)")
        root = resolve_root(cfg)
        if root is None:
            raise m.ApiError("not_found", "Web client files not found (see web.root)")
        path = locate(root, rel)
        asset = cache.get(path) if path is not None else None
        if asset is None:
            raise m.ApiError("not_found", "No such file")
        headers = page_headers(request.headers.get("host"))
        headers["Vary"] = "Accept-Encoding"
        use_gzip = asset.gz is not None and "gzip" in request.headers.get("accept-encoding", "").lower()
        body = asset.gz if use_gzip and asset.gz is not None else asset.body
        etag = asset.etag[:-1] + '-gz"' if use_gzip else asset.etag
        headers["ETag"] = etag
        if use_gzip:
            headers["Content-Encoding"] = "gzip"
        if _matches(request.headers.get("if-none-match"), etag):
            return Response(status_code=304, headers=headers)
        headers["Content-Length"] = str(len(body))
        return Response(content=b"" if request.method == "HEAD" else body, media_type=asset.media_type, headers=headers)

    async def index(request: Request) -> Response:
        return await serve(request, "index.html")

    async def files(request: Request, rel: str) -> Response:
        return await serve(request, rel)

    glyphs: dict[tuple[str, int], tuple[bytes, str]] = {}

    async def glyph(request: Request, name: str) -> Response:
        """A launcher glyph as a PNG (white on transparent) for the Apps and Actions tiles; unknown names get the generic one."""
        cfg = hub.config.bundle.config.web
        if not cfg.enabled:
            raise m.ApiError("not_found", "The web client is disabled (web.enabled: false)")
        if not _GLYPH_NAME.match(name):
            raise m.ApiError("not_found", "No such glyph")
        try:
            size = int(request.query_params.get("size", GLYPH_SIZES[1]))
        except ValueError:
            size = GLYPH_SIZES[1]
        size = size if size in GLYPH_SIZES else GLYPH_SIZES[1]
        key = (name if name in GLYPHS else "apps", size)  # keyed by what is drawn, so the cache stays tiny
        if key not in glyphs:
            png = render_icon(key[0], size)
            glyphs[key] = (png, '"' + hashlib.sha1(png, usedforsecurity=False).hexdigest()[:20] + '"')
        png, etag = glyphs[key]
        headers = page_headers(request.headers.get("host"))
        headers["ETag"] = etag
        if _matches(request.headers.get("if-none-match"), etag):
            return Response(status_code=304, headers=headers)
        headers["Content-Length"] = str(len(png))
        return Response(content=b"" if request.method == "HEAD" else png, media_type="image/png", headers=headers)

    app.add_api_route("/", index, methods=["GET", "HEAD"], include_in_schema=False)
    # the page that confirms a link handed over by a bookmarklet, a Shortcut or another page (E15-S09): the same page, the client routes
    app.add_api_route("/send", index, methods=["GET", "HEAD"], include_in_schema=False)
    # before the catch-all below: these are drawn by the hub, they are not files
    app.add_api_route("/app/glyphs/{name}.png", glyph, methods=["GET", "HEAD"], include_in_schema=False)
    app.add_api_route("/app/{rel:path}", files, methods=["GET", "HEAD"], include_in_schema=False)
