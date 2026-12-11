// @ts-check
// The /send page: something else (a bookmarklet, a Shortcut, a link) opened this address with a link in it. Show the link
// and the buttons and wait. Never play on arrival: any web page can link here.

import { createSendPanel } from './send.js';
import { h } from './dom.js';

/**
 * @param {object} options
 * @param {import('../core/http.js').HubHttp} options.http
 * @param {ReturnType<typeof import('../core/prefs.js').createPrefs>} options.prefs
 * @param {string | null} options.link the link from the address, or null when there was none
 * @param {() => void} options.onUnauthorized
 */
export function createSendPage({ http, prefs, link, onUnauthorized }) {
  const status = h(
    'p',
    { class: 'message', role: 'status' },
    link === null ? 'No link was found in this address. Paste one below.' : '',
  );
  const panel = createSendPanel({
    http,
    prefs,
    link,
    notify: (text) => {
      status.textContent = text;
    },
    onUnauthorized,
  });
  return h(
    'section',
    { class: 'screen send-page' },
    h('h1', {}, 'Send to Pi TV'),
    link === null
      ? null
      : h('p', { class: 'dim' }, 'This link was sent to this page. Check it, then choose what the TV should do:'),
    panel.element,
    status,
    h('a', { class: 'btn', href: '/' }, 'Open the remote'),
  );
}
