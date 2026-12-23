// @ts-check
// The controller: decides which screen to show (blocked / pairing / the remote), starts the hub client only for a
// paired browser, and sends the user back to pairing when the session ends.

import { attachLifecycle, browserTimers, HubClient, hubSocketUrl } from '../core/client.js';
import { bootDecision } from '../core/boot.js';
import { defaultDeviceName } from '../core/device-name.js';
import { createHaptics } from '../core/haptics.js';
import { HubHttp } from '../core/http.js';
import { keyboardAction } from '../core/keymap.js';
import { PairingFlow } from '../core/pairing.js';
import { createPrefs } from '../core/prefs.js';
import { parseRoute } from '../core/links.js';
import { createRemote, describeError } from '../core/remote.js';
import { createWakeLock } from '../core/wakelock.js';
import { bindStore, createStore, initialState } from '../core/store.js';
import { h } from './dom.js';
import { createActionsController } from './actions.js';
import { createAppsSheet } from './apps.js';
import { createKeyboardSheet } from './keyboard.js';
import { createSendPage } from './send-page.js';
import { createSendPanel } from './send.js';
import { createPairingView } from './pairing-view.js';
import { createPlayerSheets } from './player.js';
import { mountRemote } from './remote.js';
import { createSettingsSheet } from './settings.js';
import { createShell } from './shell.js';
import { createTvSheet } from './tv.js';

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
  const prefs = createPrefs();
  const haptics = createHaptics({ prefs });
  const wakeLock = createWakeLock();
  /** @type {HubClient | null} */
  let client = null;
  /** @type {Array<() => void>} */
  let disposers = [];
  /** @type {import('../core/protocol.js').HubInfo | null} */
  let info = null;
  /** Why the pairing screen is showing, when the user caused it (forgetting this browser). */
  let pendingNotice = /** @type {string | null} */ (null);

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
      return decision.screen === 'main' ? enterRoute(decision.info) : enterPairing(decision.info, null);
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
      if (state.step === 'done') enterRoute(hubInfo);
    });
    show(view.element);
    disposers.push(view.dispose, () => flow.dispose());
  }

  /** The address decides: the remote, or the /send page for a link that was handed over. @param {import('../core/protocol.js').HubInfo} hubInfo */
  function enterRoute(hubInfo) {
    const route = parseRoute(location);
    if (route.name === 'send') {
      client?.stop();
      show(
        createSendPage({
          http,
          prefs,
          link: route.link,
          onUnauthorized: () => enterPairing(hubInfo, 'Pair this browser first, then send the link again.'),
        }),
      );
    } else {
      enterMain(hubInfo);
    }
  }

  /** @param {import('../core/protocol.js').HubInfo} hubInfo */
  function enterMain(hubInfo) {
    const hubClient = ensureClient(hubInfo);
    const shell = createShell({ store, closeFront: () => void remote.closeFront() });
    const remote = createRemote({
      client: hubClient,
      playback: () => store.get().playback,
      onError: (error) => shell.showToast(describeError(error)),
    });
    const sheets = createPlayerSheets({ store, remote, haptics, timers });
    shell.registerSheet('player', sheets.player);
    shell.registerSheet('queue', sheets.queue);
    const remoteView = mountRemote({ shell, store, remote, client: hubClient, wakeLock, prefs, haptics, timers });
    shell.registerSheet('keyboard', createKeyboardSheet({ remote, prefs, haptics, timers }));
    shell.registerSheet('apps', createAppsSheet({ http, remote, store }));
    shell.registerSheet('tv', createTvSheet({ remote, store }));
    shell.registerSheet('send', {
      title: 'Send a link',
      render(body, context) {
        const panel = createSendPanel({
          http,
          prefs,
          notify: (text) => shell.showToast(text),
          onSent: () => context.close(),
        });
        body.append(panel.element);
        context.afterOpen(() => panel.focus());
      },
    });
    const actions = createActionsController({ http, remote, shell });
    shell.registerSheet('actions', actions.sheet);
    shell.registerSheet(
      'settings',
      createSettingsSheet({
        store,
        info: hubInfo,
        host: location.host,
        prefs,
        haptics,
        wakeLock,
        http,
        remote,
        onChange: () => remoteView.syncWakeLock(),
        onForget: () => (pendingNotice = 'This browser was forgotten. Pair it again to use it.'),
      }),
    );
    const offReload = hubClient.on('hub_updated', () => shell.showReloadNotice());
    // action results and the hub's own toasts; reset what was running when the connection drops
    const offEvents = hubClient.on('event', (event) => actions.onEvent(event));
    const offState = hubClient.on('state', (state) => {
      if (state === 'connected') void actions.load();
      else actions.reset();
    });

    /** Hardware keyboard on a tablet or laptop: arrows, Enter, Escape/Backspace, Space. @param {KeyboardEvent} event */
    const onKeyDown = (event) => {
      const el = /** @type {HTMLElement | null} */ (event.target instanceof HTMLElement ? event.target : null);
      const action = keyboardAction(
        event,
        {
          tag: el?.tagName ?? 'body',
          type: el instanceof HTMLInputElement ? el.type : undefined,
          editable: el?.isContentEditable,
        },
        document.querySelector('dialog[open]') !== null,
      );
      if (!action) return;
      event.preventDefault();
      if (action.cmd === 'playPause') void remote.playPause();
      else void remote.key(action.key);
    };
    document.addEventListener('keydown', onKeyDown);

    show(shell.element);
    disposers.push(
      shell.dispose,
      remoteView.dispose,
      offEvents,
      offState,
      offReload,
      () => document.removeEventListener('keydown', onKeyDown),
    );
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
      else if (state === 'revoked') {
        enterPairing(info, pendingNotice ?? 'This browser was removed from the TV. Pair it again.');
        pendingNotice = null;
      } else if (state === 'forbidden') {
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
