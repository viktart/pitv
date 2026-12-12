"""Fixtures for the web client's browser tests: a real hub (fake backends) and a headless Chrome on a phone-sized screen."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from pitv_hub.app import HubContext, build_context

from ..conftest import Live
from .cdp import IPHONE, Chrome, Device, Page, find_chrome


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


@pytest.fixture
async def chrome() -> AsyncIterator[Chrome]:
    executable = find_chrome()
    if executable is None:
        pytest.skip("no Chrome or Chromium found (set PITV_CHROME) for the web UI tests")
    browser = await Chrome.launch(executable)
    try:
        yield browser
    finally:
        await browser.close()


@pytest.fixture
def device() -> Device:
    """The phone the page runs on. Tests that must hold on both parametrize this fixture with IPHONE and PIXEL."""
    return IPHONE


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Browser tests start Chrome for every test (about a second each): run them with PITV_WEB_UI=1 (tools/test-web.sh does)."""
    if os.environ.get("PITV_WEB_UI") == "1":
        return
    skip = pytest.mark.skip(reason="browser tests: set PITV_WEB_UI=1 or run tools/test-web.sh")
    for item in items:
        if "web_ui" in str(item.path):
            item.add_marker(skip)


@pytest.fixture
async def page(chrome: Chrome, device: Device) -> AsyncIterator[Page]:
    p = await chrome.page(device)
    yield p
    assert not p.errors, f"the page raised errors: {p.errors}"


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
