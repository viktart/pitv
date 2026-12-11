// @ts-check
// The One-remote shell (ADR-013 layout A): a status pill and Settings on top, "what the TV is doing", the control
// surface, the Back/Home/Play/Keyboard row and the volume bar, and a dock of sheets (Apps, Actions, TV & audio).
// This story builds the frame and the live parts; the controls arrive in E15-S06…S08 and plug into `slots` and
// `registerSheet`.

import { connectionBanner, connectionLabel, onTvSummary } from '../core/view-model.js';
import { h } from './dom.js';

/**
 * @typedef {object} Sheet
 * @property {string} title
 * @property {(body: HTMLElement) => void} render called every time the sheet opens
 */

/**
 * @param {object} options
 * @param {{ get: () => import('../core/store.js').AppState, subscribe: (fn: (s: import('../core/store.js').AppState) => void) => () => void }} options.store
 * @param {import('../core/protocol.js').HubInfo} options.info
 * @param {string} options.host the address the page was opened from
 */
export function createShell({ store, info, host }) {
  const pillDot = h('span', { class: 'dot' });
  const pillLabel = h('span', { 'data-role': 'pill-label' });
  const pill = h('span', { class: 'pill', role: 'status' }, pillDot, pillLabel);
  const banner = h('p', { class: 'banner', role: 'status', hidden: true });
  const notice = h('p', { class: 'notice', role: 'alert', hidden: true });
  const onTv = h('p', { class: 'on-tv', 'data-role': 'on-tv' });

  /** @type {Map<string, Sheet>} */
  const sheets = new Map();
  /** @param {string} id @param {string} label @param {string} [cls] */
  const sheetButton = (id, label, cls = 'dock-btn') =>
    h('button', { class: `btn ${cls}`, type: 'button', 'data-sheet': id, onClick: () => openSheet(id) }, label);

  const slots = {
    surface: h(
      'section',
      { class: 'slot', 'data-slot': 'surface', 'aria-label': 'Control surface' },
      h('p', { class: 'dim' }, 'D-pad, touch and trackpad'),
    ),
    controls: h(
      'section',
      { class: 'slot', 'data-slot': 'controls', 'aria-label': 'Back, Home, Play and Keyboard' },
      h('p', { class: 'dim' }, 'Back, Home, Play/Pause, Keyboard'),
    ),
    volume: h(
      'section',
      { class: 'slot', 'data-slot': 'volume', 'aria-label': 'Volume' },
      h('p', { class: 'dim' }, 'Volume'),
    ),
  };

  const element = h(
    'div',
    { class: 'screen shell', dataset: { connection: 'offline' } },
    h('header', { class: 'topbar' }, pill, sheetButton('settings', 'Settings', 'quiet')),
    banner,
    notice,
    h('section', { class: 'card', 'aria-label': 'On the TV' }, h('h2', {}, 'On the TV'), onTv),
    h('div', { class: 'controls' }, slots.surface, slots.controls, slots.volume),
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
    dialog.addEventListener('close', () => dialog.remove());
    dialog.addEventListener('click', (event) => {
      if (event.target === dialog) dialog.close(); // a tap on the backdrop
    });
    sheet.render(body);
    element.append(dialog);
    dialog.showModal();
  }

  /** @param {string} title */
  const comingLater = (title) => ({
    title,
    render: (/** @type {HTMLElement} */ body) =>
      body.append(h('p', { class: 'dim' }, `${title} arrives in a later story.`)),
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
      body.append(h('dl', { class: 'facts' }, ...rows.flatMap(([k, v]) => [h('dt', {}, k), h('dd', {}, v)])));
    },
  });

  return {
    element,
    slots,
    registerSheet,
    openSheet,
    /** Ask the user to reload (the hub was updated while this page stayed open). */
    showReloadNotice() {
      notice.replaceChildren(
        'The hub was updated. ',
        h('button', { class: 'btn link', type: 'button', onClick: () => location.reload() }, 'Reload'),
      );
      notice.hidden = false;
    },
    dispose: off,
  };
}
