// @ts-check
// The One-remote shell (ADR-013 layout A): a status pill and Settings on top, "what the TV is doing" (a button that
// opens the player while something plays), the control surface, the Back/Home/Desktop and transport rows and the
// volume bar, and a dock of sheets (Apps, Actions, TV & audio). `slots` and `registerSheet` are where the screens of
// E15-S06…S08 plug in.

import { hasMedia } from '../core/remote.js';
import { connectionBanner, connectionLabel, onTvSummary } from '../core/view-model.js';
import { h } from './dom.js';

/**
 * @typedef {object} SheetContext
 * @property {() => void} close
 * @property {(id: string) => void} openSheet
 */
/**
 * @typedef {object} Sheet
 * @property {string} title
 * @property {(body: HTMLElement, context: SheetContext) => void | (() => void)} render called every time the sheet opens; may return a cleanup
 */

/**
 * @param {object} options
 * @param {{ get: () => import('../core/store.js').AppState, subscribe: (fn: (s: import('../core/store.js').AppState) => void) => () => void }} options.store
 * @param {import('../core/protocol.js').HubInfo} options.info
 * @param {string} options.host the address the page was opened from
 * @param {{ haptics: boolean }} options.prefs
 * @param {{ supported: boolean, tap: () => void }} options.haptics
 */
export function createShell({ store, info, host, prefs, haptics }) {
  const pillDot = h('span', { class: 'dot' });
  const pillLabel = h('span', { 'data-role': 'pill-label' });
  const pill = h('span', { class: 'pill', role: 'status' }, pillDot, pillLabel);
  const banner = h('p', { class: 'banner', role: 'status', hidden: true });
  const notice = h('p', { class: 'notice', role: 'alert', hidden: true });
  const toast = h('p', { class: 'toast', role: 'status', hidden: true });
  const onTv = h('p', { class: 'on-tv', 'data-role': 'on-tv' });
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
  const slots = {
    surface: slot('surface', 'Control surface'),
    controls: slot('controls', 'Back, Home, Desktop and transport'),
    volume: slot('volume', 'Volume'),
  };
  const controls = h('div', { class: 'controls' }, slots.surface, slots.controls, slots.volume);

  const element = h(
    'div',
    { class: 'screen shell', dataset: { connection: 'offline' } },
    h('header', { class: 'topbar' }, pill, sheetButton('settings', 'Settings', 'quiet')),
    banner,
    notice,
    h('section', { class: 'card', 'aria-label': 'On the TV' }, h('h2', {}, 'On the TV'), onTv, player),
    controls,
    toast,
    h(
      'nav',
      { class: 'dock', 'aria-label': 'More controls' },
      sheetButton('apps', 'Apps'),
      sheetButton('actions', 'Actions'),
      sheetButton('tv', 'TV & audio'),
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
    const cleanup = sheet.render(body, { close: () => dialog.close(), openSheet });
    dialog.addEventListener('close', () => {
      if (typeof cleanup === 'function') cleanup();
      dialog.remove();
    });
    dialog.addEventListener('click', (event) => {
      if (event.target === dialog) dialog.close(); // a tap on the backdrop
    });
    element.append(dialog);
    dialog.showModal();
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
  registerSheet('settings', {
    title: 'Settings',
    render(body) {
      const state = store.get();
      const rows = [
        ['TV', info.name],
        ['Hub version', info.version],
        ['API', String(info.api)],
        ['Address', host],
        ['This browser', state.deviceId ?? 'not paired'],
        ['Connection', connectionLabel(state.connection).label],
      ];
      if (haptics.supported) {
        const toggle = h('input', {
          id: 'haptics',
          type: 'checkbox',
          checked: prefs.haptics,
          onChange: () => {
            prefs.haptics = toggle.checked;
            if (toggle.checked) haptics.tap(); // a sample, so the switch can be felt
          },
        });
        body.append(h('p', { class: 'setting' }, h('label', { for: 'haptics' }, 'Haptic feedback'), toggle));
      }
      body.append(h('dl', { class: 'facts' }, ...rows.flatMap(([k, v]) => [h('dt', {}, k), h('dd', {}, v)])));
    },
  });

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
