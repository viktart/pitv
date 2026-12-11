// @ts-check
// "Send a link": the same panel in the dock's Send link sheet (a field to paste into) and on the /send page (a link that
// another page or the bookmarklet handed over). Nothing is ever sent without a tap on one of the buttons.

import { describeSendError, describeSent, extractUrl, playRequest, SEND_CHOICES } from '../core/links.js';
import { h } from './dom.js';

/**
 * @param {object} options
 * @param {{ play: (p: ReturnType<typeof playRequest>) => Promise<{ result: string }> }} options.http
 * @param {{ shareMode: 'auto' | 'now' | 'queue' | 'browser', sponsorblock: 'default' | 'on' | 'off' }} options.prefs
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
  const buttons = new Map();

  /** @returns {string | null} */
  const currentLink = () => (editable ? extractUrl(field.value) : link);

  function refresh() {
    const url = currentLink();
    if (editable) {
      found.textContent = url ? `Will send: ${url}` : field.value.trim() === '' ? '' : 'No link found in that text.';
    }
    for (const b of buttons.values()) b.disabled = url === null;
  }

  /** @param {'auto' | 'now' | 'queue' | 'browser'} mode */
  async function send(mode) {
    const url = currentLink();
    if (url === null) {
      notify('No link found in that text.');
      return;
    }
    for (const b of buttons.values()) b.disabled = true;
    try {
      notify(describeSent(await http.play(playRequest(url, mode, prefs))));
      if (editable) field.value = '';
      onSent();
    } catch (error) {
      notify(describeSendError(error));
      if (/** @type {any} */ (error)?.code === 'unauthorized') onUnauthorized();
    } finally {
      refresh();
    }
  }

  /** @param {'auto' | 'now' | 'queue' | 'browser'} mode @param {string} label @param {boolean} primary */
  function sendButton(mode, label, primary) {
    const b = h('button', {
      class: `btn ${primary ? 'primary' : ''}`.trim(),
      type: 'button',
      'data-mode': mode,
      onClick: () => void send(mode),
    }, label);
    buttons.set(mode, b);
    return b;
  }

  // the remembered default is the highlighted button; "automatic" is its own button, the hub decides
  const remembered = prefs.shareMode;
  const ordered = [...SEND_CHOICES].sort((a, b) => (a.mode === remembered ? -1 : b.mode === remembered ? 1 : 0));
  const choices = h(
    'div',
    { class: 'stack' },
    remembered === 'auto' ? sendButton('auto', 'Send to the TV', true) : null,
    ...ordered.map((c) => sendButton(c.mode, c.label, c.mode === remembered)),
  );

  const pasteSupported = editable && typeof navigator !== 'undefined' &&
    typeof navigator.clipboard?.readText === 'function';
  const paste = h('button', { class: 'btn', type: 'button' }, 'Paste');
  paste.addEventListener('click', async () => {
    try {
      field.value = await navigator.clipboard.readText();
      refresh();
    } catch {
      notify('The browser did not allow reading the clipboard. Paste into the box instead.');
    }
  });

  field.addEventListener('input', refresh);
  const element = h(
    'div',
    { class: 'stack send-panel' },
    editable ? field : shown,
    editable ? found : null,
    pasteSupported ? paste : null,
    choices,
  );
  refresh();
  return { element, focus: () => field.focus() };
}
