// @ts-check
import { attachLifecycle, HubClient, hubSocketUrl } from './core/client.js';
import { HubHttp } from './core/http.js';
import { compatibility, describeHub } from './core/info.js';
import { bindStore, createStore, initialState } from './core/store.js';

const status = /** @type {HTMLElement} */ (document.getElementById('status'));
const detail = /** @type {HTMLElement} */ (document.getElementById('detail'));
const notice = /** @type {HTMLElement} */ (document.getElementById('notice'));

/** @param {'ok' | 'update_client' | 'update_hub'} verdict */
function verdictText(verdict) {
  if (verdict === 'update_client') return 'This page is too old for the hub. Reload it.';
  if (verdict === 'update_hub') return 'The hub is too old for this page. Update the hub.';
  return '';
}

/** @param {import('./core/store.js').AppState} state */
function connectionText(state) {
  switch (state.connection) {
    case 'connected':
      return `Connected to ${state.hub?.name ?? 'the hub'}. The remote arrives in the next stories.`;
    case 'connecting':
      return 'Connecting…';
    case 'reconnecting':
      return 'Reconnecting…';
    case 'unauthorized':
      return 'Not paired yet. Pairing arrives in the next story.';
    case 'forbidden':
      return 'The hub refused this page. Open it from the address the TV shows.';
    case 'revoked':
      return 'This browser was removed from the hub. Pair it again.';
    default:
      return '';
  }
}

const http = new HubHttp();

/** Tells "not paired" from "hub down" after a socket that never opened. @returns {Promise<import('./core/client.js').ProbeResult>} */
async function probe() {
  const code = await http.probe();
  if (code === 200) return 'ok';
  if (code === 401) return 'unauthorized';
  if (code === 403) return 'forbidden';
  return 'down';
}

try {
  const info = await http.info();
  status.textContent = describeHub(info);
  const verdict = compatibility(info);
  if (verdict !== 'ok') {
    detail.textContent = verdictText(verdict);
  } else {
    const store = createStore(initialState());
    const client = new HubClient({ url: hubSocketUrl(location), probe, expectedHubVersion: info.version });
    bindStore(client, store);
    attachLifecycle(client);
    client.on('hub_updated', () => {
      notice.textContent = 'The hub was updated. Reload this page.';
      notice.hidden = false;
    });
    store.subscribe((state) => {
      detail.textContent = connectionText(state);
    });
    client.start();
  }
} catch (error) {
  status.textContent = 'Cannot reach the hub.';
  status.classList.add('bad');
  detail.textContent = String(error);
}
