"""Fixtures for the web client's browser tests: a real hub (fake backends) and Playwright browsers on phone-sized screens."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from pitv_hub.app import HubContext, build_context

from ..conftest import Live
from .browser import IPHONE, PIXEL, Device, Page


@pytest.fixture
async def hub(dirs: tuple[Path, Path]) -> AsyncIterator[HubContext]:
    """A hub on the real clock with its background tasks running (pointer pump, audio and window polls), as a browser expects."""
    config_dir, state_dir = dirs
    context = build_context(config_dir=config_dir, state_dir=state_dir, fake=True)
    context.start_background()
    try:
        yield context
    finally:
        await context.stop_background()


@pytest.fixture(params=[IPHONE, PIXEL], ids=lambda d: d.name)
def device(request: pytest.FixtureRequest) -> Device:
    """The phone the page runs on: every test runs on iPhone-style WebKit and on Pixel-style Chromium."""
    return request.param  # type: ignore[no-any-return]


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Browser tests start a browser for every test (a second or two each): run them with PITV_WEB_UI=1 (tools/test-web.sh does)."""
    if os.environ.get("PITV_WEB_UI") == "1":
        return
    skip = pytest.mark.skip(reason="browser tests: set PITV_WEB_UI=1 or run tools/test-web.sh")
    for item in items:
        if "web_ui" in str(item.path):
            item.add_marker(skip)


@pytest.fixture
async def page(device: Device) -> AsyncIterator[Page]:
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        pytest.skip("Playwright is not installed: cd hub && uv sync --group web-e2e && .venv/bin/playwright install webkit chromium")
    async with async_playwright() as pw:
        engine = getattr(pw, device.engine)
        try:
            browser = await engine.launch()
        except Exception as exc:
            pytest.skip(
                f"{device.engine} is not installed for Playwright ({str(exc).splitlines()[0]}): .venv/bin/playwright install webkit chromium"
            )
        context = await browser.new_context(**pw.devices[device.descriptor])
        p = Page(await context.new_page(), context, device.engine)
        try:
            yield p
            assert not p.errors, f"the page raised errors: {p.errors}"
        finally:
            await context.close()
            await browser.close()


class Web:
    """A hub plus helpers to walk a page through pairing."""

    def __init__(self, live: Live, page: Page) -> None:
        self.live = live
        self.page = page

    @property
    def url(self) -> str:
        return self.live.base + "/"

    async def pair(self, path: str = "/", name: str = "Test browser") -> None:
        """Open `path` unpaired and go through the pairing screens with the code the hub put on the (fake) TV."""
        page = self.page
        await page.goto(self.live.base + path)
        await page.wait_text("Pair with Pi TV")
        await page.fill("This device's name", name)
        await page.tap("Show the code on the TV")
        await page.wait_for_control("6-digit code from the TV")
        assert self.live.overlay.pairing is not None, "the hub showed no code"
        await page.fill("6-digit code from the TV", self.live.overlay.pairing[0])  # the sixth digit submits it

    async def open_remote(self, name: str = "Test browser") -> None:
        await self.pair("/", name)
        await self.page.wait_text("Connected")


@pytest.fixture
def web(live: Live, page: Page) -> Web:
    return Web(live, page)
