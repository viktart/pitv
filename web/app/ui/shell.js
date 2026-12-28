// @ts-check
// The One-remote shell (ADR-013 layout A): a status pill and Settings on top, "what the TV is doing" (a button that
// opens the player while something plays), the control surface, the Back/Home/Desktop and transport rows and the
// volume bar, and a dock of sheets (Apps, Actions, TV & audio). `slots` and `registerSheet` are where the screens of
// E15-S06…S08 plug in.

import { hasMedia } from '../core/remote.js';
import { closableName, connectionBanner, connectionLabel, onTvSummary, showsAppStrip } from '../core/view-model.js';
import { h } from './dom.js';

/**
 * @typedef {object} SheetContext
 * @property {() => void} close
 * @property {(id: string) => void} openSheet
 * @property {(fn: () => void) => void} afterOpen run once the sheet is on screen (focus a field there, still inside the user's tap)
 */
/**
 * @typedef {object} Sheet
 * @property {string} title
 * @property {(body: HTMLElement, context: SheetContext) => void | (() => void)} render called every time the sheet opens; may return a cleanup
 */

/**
 * @param {object} options
 * @param {{ get: () => import('../core/store.js').AppState, subscribe: (fn: (s: import('../core/store.js').AppState) => void) => () => void }} options.store
 * @param {() => void} [options.closeFront] "Close app" in the top bar
 */
export function createShell({ store, closeFront = () => {} }) {
  const pillDot = h('span', { class: 'dot' });
  const pillLabel = h('span', { 'data-role': 'pill-label' });
  const pill = h('span', { class: 'pill', role: 'status' }, pillDot, pillLabel);
  const banner = h('p', { class: 'banner', role: 'status', hidden: true });
  const notice = h('p', { class: 'notice', role: 'alert', hidden: true });
  const toast = h('p', { class: 'toast', role: 'status', hidden: true });
  const onTv = h('p', { class: 'on-tv', 'data-role': 'on-tv' });
  const close = h('button', {
    class: 'btn quiet',
    type: 'button',
    hidden: true,
    'data-role': 'close-app',
    onClick: () => closeFront(),
  }, 'Close app');
  const player = h('button', {
    class: 'btn quiet',
    type: 'button',
    hidden: true,
    'data-sheet': 'player',
    onClick: () => openSheet('player'),
  }, 'Now playing');

  /** @type {Map<string, Sheet>} */
  const sheets = new Map();
  /** @param {string} id @param {string} label @param {string} [cls] */
  const sheetButton = (id, label, cls = 'dock-btn') =>
    h('button', { class: `btn ${cls}`, type: 'button', 'data-sheet': id, onClick: () => openSheet(id) }, label);

  /** @param {string} name @param {string} aria */
  const slot = (name, aria) =>
    h('section', { class: 'slot placeholder', 'data-slot': name, 'aria-label': aria }, h('p', { class: 'dim' }, aria));
  const strip = h('section', { class: 'app-strip', 'aria-label': 'YouTube video', hidden: true });
  const slots = {
    strip,
    surface: slot('surface', 'Control surface'),
    controls: slot('controls', 'Back, Home, Desktop and transport'),
    volume: slot('volume', 'Volume'),
  };
  const controls = h('div', { class: 'controls' }, slots.surface, slots.controls, slots.volume);

  const card = h('section', { class: 'card', 'aria-label': 'On the TV' }, h('h2', {}, 'On the TV'), onTv, player);
  const element = h(
    'div',
    { class: 'screen shell', dataset: { connection: 'offline' } },
    h('header', { class: 'topbar' }, pill, close, sheetButton('settings', 'Settings', 'quiet')),
    banner,
    notice,
    card,
    strip,
    controls,
    toast,
    h(
      'nav',
      { class: 'dock', 'aria-label': 'More controls' },
      sheetButton('apps', 'Apps'),
      sheetButton('actions', 'Actions'),
      sheetButton('tv', 'TV & audio'),
      sheetButton('send', 'Send link'),
    ),
  );

  const off = store.subscribe((state) => {
    const { label, tone } = connectionLabel(state.connection);
    pillLabel.textContent = label;
    pill.dataset.tone = tone;
    element.dataset.connection = state.connection;
    const text = connectionBanner(state.connection);
    banner.textContent = text;
    banner.hidden = text === '';
    onTv.textContent = onTvSummary(state);
    player.hidden = !hasMedia(state.playback);
    strip.hidden = !showsAppStrip(state); // the YouTube app's strip takes the card's place
    card.hidden = !strip.hidden;
    strip.inert = state.connection !== 'connected';
    const name = closableName(state.foreground);
    close.hidden = name === null || state.connection !== 'connected';
    close.setAttribute('aria-label', name === null ? 'Close app' : `Close ${name}`);
    controls.inert = state.connection !== 'connected'; // nothing to press while the TV cannot be reached
  });

  /** @param {string} id @param {Sheet} sheet */
  function registerSheet(id, sheet) {
    sheets.set(id, sheet);
  }

  /** @param {string} id */
  function openSheet(id) {
    const sheet = sheets.get(id);
    if (!sheet) return;
    const body = h('div', { class: 'sheet-body' });
    const dialog = h(
      'dialog',
      { class: 'sheet', 'aria-label': sheet.title },
      h(
        'div',
        { class: 'sheet-head' },
        h('h2', {}, sheet.title),
        h('button', { class: 'btn quiet', type: 'button', onClick: () => dialog.close() }, 'Close'),
      ),
      body,
    );
    /** @type {Array<() => void>} */
    const opened = [];
    const cleanup = sheet.render(body, {
      close: () => dialog.close(),
      openSheet,
      afterOpen: (fn) => void opened.push(fn),
    });
    dialog.addEventListener('close', () => {
      if (typeof cleanup === 'function') cleanup();
      dialog.remove();
    });
    dialog.addEventListener('click', (event) => {
      if (event.target === dialog) dialog.close(); // a tap on the backdrop
    });
    element.append(dialog);
    dialog.showModal();
    for (const fn of opened) fn();
  }

  /** @type {any} */
  let toastTimer = null;
  /** A short message at the bottom of the screen (a command that failed, …). @param {string} text */
  function showToast(text) {
    toast.textContent = text;
    toast.hidden = false;
    if (toastTimer !== null) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      toast.hidden = true;
      toastTimer = null;
    }, 3000);
  }

  /** @param {string} title */
  const comingLater = (title) => ({
    title,
    render: (/** @type {HTMLElement} */ body) =>
      void body.append(h('p', { class: 'dim' }, `${title} arrives in a later story.`)),
  });
  registerSheet('apps', comingLater('Apps'));
  registerSheet('actions', comingLater('Actions'));
  registerSheet('tv', comingLater('TV & audio'));
  registerSheet('send', comingLater('Send a link'));
  return {
    element,
    slots,
    registerSheet,
    openSheet,
    showToast,
    /** Ask the user to reload (the hub was updated while this page stayed open). */
    showReloadNotice() {
      notice.replaceChildren(
        'The hub was updated. ',
        h('button', { class: 'btn link', type: 'button', onClick: () => location.reload() }, 'Reload'),
      );
      notice.hidden = false;
    },
    dispose() {
      off();
      if (toastTimer !== null) clearTimeout(toastTimer);
    },
  };
}
