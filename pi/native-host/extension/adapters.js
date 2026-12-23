// @ts-check
/// <reference path="./types.d.ts" />
// Player adapters (E13-S11, ADR-023): the menus that only the page's player can switch (audio, quality, season, episode).
// Each adapter is data: where the items are, which one is selected, and what opens the menu. Items are found by stable
// structure or by their text, never by a whole class name (players add a build hash to it). An adapter that does not find
// its menu reports that kind as unavailable rather than guessing.
// A classic script (content scripts are not modules): it sets globalThis.PitvAdapters.

(() => {
  const LABEL_MAX = 80;
  const OPEN_WAIT_MS = 1200; // the hub waits 1.5 s for an answer

  /** @param {Element} el */
  const text = (el) => (el.textContent ?? '').replace(/\s+/g, ' ').trim().slice(0, LABEL_MAX);

  const QUALITY = /^(auto(\s*\(.*\))?|\d{3,4}p(\d{2})?)$/i;
  // A series has dropdowns for the season, the episode and the voice-over that look the same: the entries tell them apart.
  const SEASON = /^(\d+\s*(season|сезон)|(season|сезон)\s*\d+)$/i;
  const EPISODE = /^(\d+\s*(episode|серия|серія|эпизод)|(episode|серия|серія|эпизод)\s*\d+)$/i;

  /** @param {RegExp} name @returns {MenuSpec} one of the dropdowns above the player, all of whose entries match */
  const dropdown = (name) => ({ ...DROPDOWN, fits: (labels) => labels.every((l) => name.test(l)) });
  const DROPDOWN = {
    list: '[class*="dyn_"] [class*="menu_"]',
    item: ':scope > [class*="item_"]',
    selected: '[class*="active_"]',
    box: '[class*="dropdown_"]', // the element that holds this list and its button
    open: '[class*="head_"]',
    opened: '[class*="opened_"]',
  };

  /**
   * @typedef {object} MenuSpec
   * @property {string} [list] the containers to choose one of (the one whose items pass `fits`)
   * @property {string} item the entries (inside `list` when given)
   * @property {string} selected a selector the selected entry matches
   * @property {string} [open] what to click to open or close the menu (its closest button, if inside one)
   * @property {string} [opened] matches only while the menu is open; without it: while its entries can be seen
   * @property {(labels: string[], tracks: string[]) => boolean} [fits]
   * @property {string} [box] when there are several menus alike: `open` and `opened` are looked for around the entries
   *
   * @typedef {'audio'|'quality'|'subtitles'|'season'|'episode'} Kind
   * @typedef {{name: string, probe: string, audio?: MenuSpec, quality?: MenuSpec, subtitles?: MenuSpec, season?: MenuSpec,
   *   episode?: MenuSpec, next?: string}} Adapter
   */

  // A bar of button lists over a PlayerJS player. A click on a hidden entry chooses it, so nothing has to be opened.
  const BAR = { list: '.playlist-dropdown', item: ':scope > button', selected: '.is-active' };
  /** @param {(label: string) => boolean} mine @returns {MenuSpec} the list whose entries are all of one kind */
  const bar = (mine) => ({ ...BAR, fits: (labels) => labels.every(mine) });

  /** @type {Adapter[]} */
  const list = [
    {
      name: 'venom', // player-venom on dash.js: a voice-over dropdown and a settings menu with sections
      probe: 'span[class*="quality_"], [class*="dropdown_"] [class*="headText_"]',
      season: dropdown(SEASON),
      episode: dropdown(EPISODE),
      audio: { ...DROPDOWN, fits: (labels) => !labels.every((l) => SEASON.test(l) || EPISODE.test(l)) },
      quality: {
        list: '[class*="menu_"] ul',
        item: 'li[class*="item_"]',
        selected: '[class*="active_"]',
        open: 'span[class*="quality_"]',
        opened: '[class*="menu_"][class*="overlay_"]:not([class*="hidden_"])',
        fits: (labels) => labels.length > 0 && labels.every((l) => QUALITY.test(l)), // section titles are localized
      },
      subtitles: {
        list: '[class*="menu_"] ul',
        item: 'li[class*="item_"]',
        selected: '[class*="active_"]',
        open: 'span[class*="quality_"]',
        opened: '[class*="menu_"][class*="overlay_"]:not([class*="hidden_"])',
        fits: (labels, tracks) => tracks.length > 0 && tracks.every((t) => labels.includes(t)),
      },
    },
    {
      name: 'playlist-bar', // PlayerJS with a season, episode and voice-over bar; its own menus are not read
      probe: '.playlist-dropdown > button',
      season: bar((l) => SEASON.test(l)),
      episode: bar((l) => EPISODE.test(l)),
      audio: bar((l) => !SEASON.test(l) && !EPISODE.test(l)),
      next: '.playlist-next',
    },
    {
      name: 'pitv-test', // tools/page-video: menus that exist only while open, like many players
      probe: '[data-pitv-test-player]',
      season: {
        item: '[data-menu="season"] li',
        selected: '[aria-checked="true"]',
        open: '[data-open="season"]',
      },
      episode: {
        item: '[data-menu="episode"] li',
        selected: '[aria-checked="true"]',
        open: '[data-open="episode"]',
      },
      audio: {
        item: '[data-menu="audio"] li',
        selected: '[aria-checked="true"]',
        open: '[data-open="audio"]',
      },
      quality: {
        item: '[data-menu="quality"] li',
        selected: '[aria-checked="true"]',
        open: '[data-open="quality"]',
      },
      next: '[data-next]',
    },
  ];

  /** @param {ParentNode} doc @returns {Adapter|null} */
  const find = (doc) => list.find((a) => doc.querySelector(a.probe)) ?? null;

  /** @param {ParentNode} doc @param {MenuSpec} spec @param {string[]} tracks @returns {Element[]} */
  function entries(doc, spec, tracks) {
    const containers = spec.list ? [...doc.querySelectorAll(spec.list)] : [doc];
    for (const c of containers) {
      const items = [...c.querySelectorAll(spec.item)];
      if (items.length && (!spec.fits || spec.fits(items.map(text), tracks))) return items;
    }
    return [];
  }

  /** @param {ParentNode} doc @param {MenuSpec} spec @param {Element[]} items */
  function opener(doc, spec, items) {
    const scope = spec.box ? items[0]?.closest(spec.box) : doc;
    const el = spec.open ? scope?.querySelector(spec.open) : null;
    return /** @type {HTMLElement|null} */ (el ? el.closest('button') ?? el : null);
  }

  /**
   * Whether the menu is open right now. Its button toggles it, and some players close it themselves on a choice, so it is
   * clicked only when the menu is in the other state.
   * @param {ParentNode} doc @param {MenuSpec} spec @param {Element[]} items
   */
  function isOpen(doc, spec, items) {
    if (spec.box) return items[0]?.closest(spec.box)?.matches(spec.opened ?? '') ?? false;
    if (spec.opened) return doc.querySelector(spec.opened) !== null;
    return items.some((el) => el.getClientRects().length > 0);
  }

  /** Items as protocol tracks; equal labels get a number so that every id names one entry. */
  function tracksOf(/** @type {Element[]} */ items, /** @type {string} */ selected) {
    /** @type {Map<string, number>} */
    const seen = new Map();
    return items.map((el) => {
      const label = text(el);
      const n = (seen.get(label) ?? 0) + 1;
      seen.set(label, n);
      return { id: n === 1 ? label : `${label} #${n}`, label, lang: null, selected: el.matches(selected) };
    });
  }

  /** @param {() => boolean} ready */
  async function waitFor(ready, ms = OPEN_WAIT_MS) {
    const deadline = Date.now() + ms;
    while (!ready()) {
      if (Date.now() >= deadline) return false;
      await new Promise((r) => setTimeout(r, 60));
    }
    return true;
  }

  /**
   * One kind of menu as it is now. `peek` reads without touching the page; if the entries only exist while the menu is
   * open, `open: true` opens it, reads it and closes it again.
   * @param {ParentNode} doc @param {Adapter} adapter @param {Kind} kind @param {{open: boolean}} how
   */
  async function read(doc, adapter, kind, how = { open: false }) {
    const spec = adapter[kind];
    if (!spec) return null;
    let items = entries(doc, spec, []);
    if (items.length) return tracksOf(items, spec.selected);
    const button = how.open ? opener(doc, spec, []) : null;
    if (!button) return null;
    button.click();
    await waitFor(() => (items = entries(doc, spec, [])).length > 0);
    const out = items.length ? tracksOf(items, spec.selected) : null;
    button.click();
    return out;
  }

  /**
   * Click the entry with this id (null: the "off" entry of the subtitles menu). False when the menu or the entry is not there.
   * @param {ParentNode} doc @param {Adapter} adapter @param {Kind} kind
   * @param {string|null} id @param {string[]} tracks the subtitle track labels
   */
  async function select(doc, adapter, kind, id, tracks = []) {
    const spec = adapter[kind];
    if (!spec) return false;
    let items = entries(doc, spec, tracks);
    let button = opener(doc, spec, items);
    const wasOpen = isOpen(doc, spec, items);
    if (!wasOpen) button?.click();
    if (!items.length) await waitFor(() => (items = entries(doc, spec, tracks)).length > 0);
    else items = entries(doc, spec, tracks); // opening may have drawn them again
    button ??= opener(doc, spec, items);
    const at = tracksOf(items, spec.selected).findIndex((t) => (id === null ? !tracks.includes(t.label) : t.id === id));
    const target = /** @type {HTMLElement|undefined} */ (items[at]);
    target?.click();
    await new Promise((r) => setTimeout(r, 60)); // a player that redraws later has done so
    if (!wasOpen && button?.isConnected && isOpen(doc, spec, entries(doc, spec, tracks))) button.click(); // leave the menu closed
    return target !== undefined;
  }

  /** @param {ParentNode} doc @param {Adapter} adapter */
  function next(doc, adapter) {
    const el = /** @type {HTMLElement|null} */ (adapter.next ? doc.querySelector(adapter.next) : null);
    el?.click();
    return el !== null;
  }

  /** @type {any} */ (globalThis).PitvAdapters = { list, find, read, select, next };
})();
