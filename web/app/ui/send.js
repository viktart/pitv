// @ts-check
// "Send a link": the same panel in the dock's Send link sheet (a field to paste into) and on the /send page (a link that
// another page or the bookmarklet handed over). Nothing is ever sent without a tap on one of the buttons.

import { describeSendError, describeSent, extractUrl, playRequest, shareChoices } from '../core/links.js';
import { h } from './dom.js';

/** How long the buttons wait for the hub's list before the classic three are shown (E13-S10). */
const OPTIONS_WAIT_MS = 700;

/**
 * @param {object} options
 * @param {{
 *   play: (p: ReturnType<typeof playRequest>) => Promise<{ result: string }>,
 *   playOptions?: (text: string) => Promise<import('../core/protocol.js').PlayOptions>,
 * }} options.http
 * @param {{ shareMode: 'auto' | 'now' | 'queue' | 'browser' | 'app', sponsorblock: 'default' | 'on' | 'off' }} options.prefs
 * @param {(text: string) => void} options.notify where results and errors are told (a toast, or the page's status line)
 * @param {string | null} [options.link] a link that was handed over: shown as text, not editable
 * @param {() => void} [options.onSent]
 * @param {() => void} [options.onUnauthorized] the hub said this browser is not paired
 */
export function createSendPanel({ http, prefs, notify, link = null, onSent = () => {}, onUnauthorized = () => {} }) {
  const editable = link === null;
  const field = h('textarea', {
    id: 'send-text',
    class: 'field',
    rows: 2,
    placeholder: 'Paste a link, or text that contains one',
    autocapitalize: 'off',
    autocorrect: 'off',
    spellcheck: 'false',
    autocomplete: 'off',
    'aria-label': 'Link to send',
  });
  const found = h('p', { class: 'dim found', 'data-role': 'found' });
  const shown = h('p', { class: 'link', 'data-role': 'link' }, link ?? '');
  /** @type {Map<string, HTMLButtonElement>} */
  const buttons = new Map();
  const choices = h('div', { class: 'stack', 'data-role': 'choices' });
  /** The link the shown buttons were asked for, and a counter so a slow answer for an old link is ignored. */
  let askedFor = /** @type {string | null | undefined} */ (undefined);
  let ask = 0;

  /** @returns {string | null} */
  const currentLink = () => (editable ? extractUrl(field.value) : link);

  function refresh() {
    const url = currentLink();
    if (editable) {
      found.textContent = url ? `Will send: ${url}` : field.value.trim() === '' ? '' : 'No link found in that text.';
    }
    for (const b of buttons.values()) b.disabled = url === null;
  }

  /** @param {import('../core/links.js').ShareChoice | { mode: 'auto', app: null, label: string }} choice */
  async function send(choice) {
    const url = currentLink();
    if (url === null) {
      notify('No link found in that text.');
      return;
    }
    for (const b of buttons.values()) b.disabled = true;
    try {
      const title = choice.mode === 'app' ? choice.label.replace(/^Open in /, '') : null;
      notify(describeSent(await http.play(playRequest(url, choice.mode, prefs, choice.app)), title));
      if (editable) field.value = '';
      onSent();
    } catch (error) {
      notify(describeSendError(error));
      if (/** @type {any} */ (error)?.code === 'unauthorized') onUnauthorized();
    } finally {
      refresh();
    }
  }

  /** @param {import('../core/links.js').ShareChoice | { mode: 'auto', app: null, label: string }} choice @param {boolean} primary */
  function sendButton(choice, primary) {
    const b = h('button', {
      class: `btn ${primary ? 'primary' : ''}`.trim(),
      type: 'button',
      'data-mode': choice.mode,
      onClick: () => void send(choice),
    }, choice.label);
    buttons.set(`${choice.mode}:${choice.app ?? ''}`, b);
    return b;
  }

  /**
   * The buttons, in the hub's order, so "Open in YouTube" is first for a YouTube link. With the default "automatic" there is also a
   * "Send to the TV" button (the hub decides), right after the app button if there is one, else first as it always was. The
   * remembered default is highlighted when the list has it; otherwise the first button is.
   * @param {import('../core/links.js').ShareChoice[]} list
   */
  function showChoices(list) {
    buttons.clear();
    const remembered = prefs.shareMode;
    const [app, rest] = list[0]?.mode === 'app' ? [list[0], list.slice(1)] : [null, list];
    const highlighted = remembered === 'auto'
      ? (app ? app.mode : 'auto')
      : list.some((c) => c.mode === remembered)
      ? remembered
      : list[0]?.mode;
    const auto = remembered === 'auto'
      ? [sendButton({ mode: 'auto', app: null, label: 'Send to the TV' }, highlighted === 'auto')]
      : [];
    choices.replaceChildren(
      ...(app ? [sendButton(app, highlighted === 'app')] : []),
      ...auto,
      ...rest.map((c) => sendButton(c, c.mode === highlighted)),
    );
    refresh();
  }

  /** Asks the hub for the choices for this link. Until it answers the buttons' place is kept; after 700 ms, or on any error, the classic three. */
  async function loadChoices() {
    const url = currentLink();
    if (url === askedFor) return;
    askedFor = url;
    const mine = ++ask;
    if (url === null || typeof http.playOptions !== 'function') {
      showChoices(shareChoices(null));
      return;
    }
    choices.replaceChildren(h('p', { class: 'dim', 'data-role': 'choices-loading' }, '…'));
    /** @type {import('../core/protocol.js').PlayOptions | null} */
    let options = null;
    try {
      options = await Promise.race([
        http.playOptions(url),
        new Promise((resolve) => setTimeout(() => resolve(null), OPTIONS_WAIT_MS)),
      ]);
    } catch {
      options = null; // an older hub (404), an error, no network: the classic three
    }
    if (mine === ask) showChoices(shareChoices(options));
  }

  const pasteSupported = editable && typeof navigator !== 'undefined' &&
    typeof navigator.clipboard?.readText === 'function';
  const paste = h('button', { class: 'btn', type: 'button' }, 'Paste');
  paste.addEventListener('click', async () => {
    try {
      field.value = await navigator.clipboard.readText();
      refresh();
      void loadChoices();
    } catch {
      notify('The browser did not allow reading the clipboard. Paste into the box instead.');
    }
  });

  /** @type {ReturnType<typeof setTimeout> | undefined} */
  let typing;
  field.addEventListener('input', () => {
    refresh();
    clearTimeout(typing);
    typing = setTimeout(() => void loadChoices(), 300); // ask once the text has settled
  });
  const element = h(
    'div',
    { class: 'stack send-panel' },
    editable ? field : shown,
    editable ? found : null,
    pasteSupported ? paste : null,
    choices,
  );
  showChoices(shareChoices(null)); // the classic three (disabled) until there is a link to ask about
  if (!editable) void loadChoices();
  return { element, focus: () => field.focus() };
}
