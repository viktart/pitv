"""The player adapters against saved page structures (E13-S11): run in a real DOM (Chromium), with PITV_PAGE_VIDEO=1."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("PITV_PAGE_VIDEO") != "1", reason="browser tests: set PITV_PAGE_VIDEO=1")

EXTENSION = Path(__file__).resolve().parents[3] / "pi" / "native-host" / "extension"
SUBTITLES = ["English SDH - 1", "English full - 2", "Deutsch - 3"]
# What the real player does on a click, as far as the adapter cares: the choice moves, and the gear toggles the settings menu.
BEHAVE = """(closesOnChoice) => {
  window.gear = 0;
  const dropdowns = [...document.querySelectorAll('.dropdown_d1')];
  for (const d of dropdowns) d.querySelector('.head_h1').addEventListener('click', () => d.classList.toggle('opened_o1'));
  document.querySelector('[data-gear]').addEventListener('click', () => {
    window.gear += 1;
    document.querySelector('.overlay_o1').classList.toggle('hidden_h1');
  });
  for (const item of document.querySelectorAll('li, .menu_m1 > div')) {
    item.addEventListener('click', () => {
      const active = [...item.parentElement.children].find((e) => /active_/.test(e.className));
      const name = active.className.match(/active_\\w+/)[0];
      active.classList.remove(name);
      item.classList.add(name);
      if (closesOnChoice) {
        document.querySelector('.overlay_o1').classList.add('hidden_h1');
        for (const d of dropdowns) d.classList.remove('opened_o1');
      }
    });
  }
}"""
CLOSED = "[document.querySelector('.overlay_o1').classList.contains('hidden_h1'), !document.querySelector('.opened_o1')]"


@pytest.fixture
async def page() -> AsyncIterator[Any]:
    playwright = pytest.importorskip("playwright.async_api")
    async with playwright.async_playwright() as pw:
        browser = await pw.chromium.launch()
        try:
            yield await browser.new_page()
        finally:
            await browser.close()


async def load(page: Any, snapshot: str) -> None:
    await page.set_content((EXTENSION / "test" / "snapshots" / snapshot).read_text(encoding="utf-8"))
    await page.add_script_tag(path=str(EXTENSION / "adapters.js"))


async def read(page: Any, kind: str) -> list[dict[str, Any]] | None:
    return await page.evaluate("k => PitvAdapters.read(document, PitvAdapters.find(document), k, {open: true})", kind)  # type: ignore[no-any-return]


async def select(page: Any, kind: str, ident: str | None) -> bool:
    script = "([k, i, t]) => PitvAdapters.select(document, PitvAdapters.find(document), k, i, t)"
    return bool(await page.evaluate(script, [kind, ident, SUBTITLES]))


def chosen(tracks: list[dict[str, Any]] | None) -> list[str]:
    return [t["label"] for t in tracks or [] if t["selected"]]


async def test_venom_reads_voice_over_and_quality_without_opening_anything(page: Any) -> None:
    await load(page, "venom.html")
    await page.evaluate(BEHAVE, False)
    assert await page.evaluate("PitvAdapters.find(document).name") == "venom"
    audio, quality = await read(page, "audio"), await read(page, "quality")
    assert [t["label"] for t in audio or []] == ["Studio One", "Studio One (dub)", "Original"] and chosen(audio) == ["Studio One"]
    assert [t["id"] for t in quality or []] == ["480p", "720p", "1080p"] and chosen(quality) == ["720p"]
    assert await page.evaluate("window.gear") == 0


@pytest.mark.parametrize("closes", [False, True], ids=["menu-stays-open", "menu-closes-on-choice"])
async def test_venom_switches_through_the_players_own_menus(page: Any, closes: bool) -> None:
    await load(page, "venom.html")
    await page.evaluate(BEHAVE, closes)
    for kind, ident in (("audio", "Original"), ("quality", "1080p")):
        assert await select(page, kind, ident) and chosen(await read(page, kind)) == [ident]
        assert await page.evaluate(CLOSED) == [True, True], f"the {kind} menu was left open"
    on = "[...document.querySelectorAll('li[class*=active_]')].map(e => e.textContent)"
    assert await select(page, "subtitles", "English full - 2")
    assert "English full - 2" in await page.evaluate(on)
    assert await select(page, "subtitles", None)  # "off" is the entry that is not a track, whatever language it is in
    assert "aus" in await page.evaluate(on)
    assert await page.evaluate(CLOSED) == [True, True]
    assert not await select(page, "quality", "4320p")
    assert await page.evaluate(CLOSED) == [True, True]


@pytest.mark.parametrize("closes", [False, True], ids=["menu-stays-open", "menu-closes-on-choice"])
async def test_venom_keeps_season_episode_and_voice_over_apart(page: Any, closes: bool) -> None:
    # On a series all three were one "Audio" list (owner, 2026-12-23).
    await load(page, "venom.html")
    await page.evaluate(BEHAVE, closes)
    season, episode, audio = await read(page, "season"), await read(page, "episode"), await read(page, "audio")
    assert [t["label"] for t in season or []] == ["1 season", "2 season"] and chosen(season) == ["1 season"]
    assert [t["label"] for t in episode or []] == ["1 episode", "2 episode", "3 episode"] and chosen(episode) == ["2 episode"]
    assert [t["label"] for t in audio or []] == ["Studio One", "Studio One (dub)", "Original"]
    opened = "[...document.querySelectorAll('.dropdown_d1')].map(d => d.classList.contains('opened_o1'))"
    for kind, ident in (("episode", "3 episode"), ("season", "2 season"), ("audio", "Original")):
        assert await select(page, kind, ident) and chosen(await read(page, kind)) == [ident]
        assert await page.evaluate(opened) == [False, False, False], f"a dropdown was left open after {kind}"


async def test_a_playlist_bar_gives_season_episode_voice_over_and_next(page: Any) -> None:
    await load(page, "playlist.html")
    await page.evaluate("""() => {
      window.next = 0;
      document.querySelector('.playlist-next').addEventListener('click', () => { window.next += 1; });
      for (const b of document.querySelectorAll('.playlist-dropdown > button')) b.addEventListener('click', () => {
        for (const other of b.parentElement.children) other.className = other === b ? 'is-active' : '';
      });
    }""")
    assert await page.evaluate("PitvAdapters.find(document).name") == "playlist-bar"
    season, episode, audio = await read(page, "season"), await read(page, "episode"), await read(page, "audio")
    assert [t["label"] for t in season or []] == ["Сезон 1", "Сезон 2"] and chosen(season) == ["Сезон 1"]
    assert chosen(episode) == ["Серия 2"] and len(episode or []) == 3
    assert [t["label"] for t in audio or []] == ["Studio One (dub)", "Studio Two", "English (Original)"]
    assert await read(page, "quality") is None
    for kind, ident in (("season", "Сезон 2"), ("episode", "Серия 3"), ("audio", "English (Original)")):
        assert await select(page, kind, ident) and chosen(await read(page, kind)) == [ident]
    assert await page.evaluate("PitvAdapters.next(document, PitvAdapters.find(document))") and await page.evaluate("window.next") == 1


async def test_an_adapter_that_does_not_find_its_menu_says_so(page: Any) -> None:
    await load(page, "venom.html")
    await page.evaluate("document.querySelector('.overlay_o1').remove()")
    assert await read(page, "quality") is None
    assert not await select(page, "quality", "720p")
    await page.set_content("<video></video>")
    await page.add_script_tag(path=str(EXTENSION / "adapters.js"))
    assert await page.evaluate("PitvAdapters.find(document)") is None
