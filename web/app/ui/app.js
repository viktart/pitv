// @ts-check
// The controller: decides which screen to show (blocked / pairing / the remote), starts the hub client only for a
// paired browser, and sends the user back to pairing when the session ends.

import { attachLifecycle, browserTimers, HubClient, hubSocketUrl } from '../core/client.js';
import { bootDecision } from '../core/boot.js';
import { defaultDeviceName } from '../core/device-name.js';
import { HubHttp } from '../core/http.js';
import { PairingFlow } from '../core/pairing.js';
import { bindStore, createStore, initialState } from '../core/store.js';
import { h } from './dom.js';
import { createPairingView } from './pairing-view.js';
import { createShell } from './shell.js';

/** @param {string} title @param {string} text @param {...HTMLElement} actions */
function messageScreen(title, text, ...actions) {
  return h('section', { class: 'screen message-screen' }, h('h1', {}, title), h('p', {}, text), ...actions);
}

/** @param {{ root: HTMLElement, http?: HubHttp, userAgent?: string, touchPoints?: number }} options */
export function startApp(
  { root, http = new HubHttp(), userAgent = navigator.userAgent, touchPoints = navigator.maxTouchPoints },
) {
  const timers = browserTimers();
  const store = createStore(initialState());
  /** @type {HubClient | null} */
  let client = null;
  /** @type {Array<() => void>} */
  let disposers = [];
  /** @type {import('../core/protocol.js').HubInfo | null} */
  let info = null;

  /** Show a screen and tear down whatever the previous one held. @param {HTMLElement} element */
  function show(element) {
    for (const dispose of disposers) dispose();
    disposers = [];
    root.replaceChildren(element);
  }

  /** @param {string} title @param {string} text @param {boolean} reload */
  function blocked(title, text, reload) {
    const retry = h('button', {
      class: 'btn primary',
      type: 'button',
      onClick: reload ? () => location.reload() : () => void boot(),
    }, reload ? 'Reload' : 'Try again');
    show(messageScreen(title, text, retry));
  }

  async function boot() {
    show(messageScreen('Pi TV', 'Looking for the hub…'));
    const decision = await bootDecision(http);
    info = decision.info;
    if (decision.screen !== 'blocked') {
      return decision.screen === 'main' ? enterMain(decision.info) : enterPairing(decision.info, null);
    }
    switch (decision.reason) {
      case 'update_client':
        return blocked('This page is out of date', 'The hub was updated. Reload to get the new page.', true);
      case 'update_hub':
        return blocked('The hub is too old', 'Update Pi TV on the Raspberry Pi, then reload this page.', true);
      case 'forbidden':
        return blocked(
          'The hub refused this page',
          'Open it from the address the TV shows, for example pitv.local:8765.',
          false,
        );
      default:
        return blocked("Can't reach the hub", 'Check that the TV is on and this device is on the same Wi-Fi.', false);
    }
  }

  /** @param {import('../core/protocol.js').HubInfo} hubInfo @param {string | null} notice */
  function enterPairing(hubInfo, notice) {
    client?.stop();
    const flow = new PairingFlow({ http, timers, deviceName: defaultDeviceName(userAgent, touchPoints), notice });
    const view = createPairingView({ hubName: hubInfo.name, flow });
    flow.onChange((state) => {
      if (state.step === 'done') enterMain(hubInfo);
    });
    show(view.element);
    disposers.push(view.dispose, () => flow.dispose());
  }

  /** @param {import('../core/protocol.js').HubInfo} hubInfo */
  function enterMain(hubInfo) {
    const hubClient = ensureClient(hubInfo);
    const shell = createShell({ store, info: hubInfo, host: location.host });
    const offReload = hubClient.on('hub_updated', () => shell.showReloadNotice());
    show(shell.element);
    disposers.push(shell.dispose, offReload);
    hubClient.start();
  }

  /** One client for the page's life; it stops at pairing and starts again after it. @param {import('../core/protocol.js').HubInfo} hubInfo */
  function ensureClient(hubInfo) {
    if (client) return client;
    client = new HubClient({
      url: hubSocketUrl(location),
      expectedHubVersion: hubInfo.version,
      probe: async () => {
        const code = await http.probe();
        return code === 200 ? 'ok' : code === 401 ? 'unauthorized' : code === 403 ? 'forbidden' : 'down';
      },
    });
    bindStore(client, store);
    attachLifecycle(client);
    client.on('state', (state) => {
      if (!info) return;
      if (state === 'unauthorized') enterPairing(info, null);
      else if (state === 'revoked') enterPairing(info, 'This browser was removed from the TV. Pair it again.');
      else if (state === 'forbidden') {
        blocked(
          'The hub refused this page',
          'Open it from the address the TV shows, for example pitv.local:8765.',
          false,
        );
      }
    });
    return client;
  }

  globalThis.addEventListener('online', () => {
    if (root.querySelector('.message-screen')) void boot(); // a "can't reach the hub" screen retries when the network is back
  });
  return boot();
}
