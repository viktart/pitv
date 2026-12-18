// @ts-check
// A tiny observable store for what the hub tells us (the `hello` snapshot plus events), and the reducers that keep
// it current. The screens subscribe; nothing here touches the DOM.

import { parseHubRef, parseState } from './protocol.js';

/**
 * @typedef {object} AppState
 * @property {string} connection offline | connecting | connected | reconnecting | revoked | unauthorized | forbidden
 * @property {import('./protocol.js').HubRef | null} hub
 * @property {string | null} session
 * @property {string | null} deviceId
 * @property {import('./protocol.js').Foreground | null} foreground
 * @property {import('./protocol.js').Playback | null} playback
 * @property {number} playbackAt wall-clock ms when `playback` last arrived (the scrubber interpolates from it)
 * @property {import('./protocol.js').Volume | null} volume
 * @property {import('./protocol.js').Tv | null} tv
 * @property {import('./protocol.js').Mirroring | null} mirroring
 * @property {import('./protocol.js').BluetoothState | null} bluetooth the last Bluetooth list the hub sent (null until a phone asks)
 * @property {import('./protocol.js').AudioSettings | null} audioSettings
 * @property {number} appsVersion
 * @property {number} actionsVersion
 */

/** @returns {AppState} */
export function initialState() {
  return {
    connection: 'offline',
    hub: null,
    session: null,
    deviceId: null,
    foreground: null,
    playback: null,
    playbackAt: 0,
    volume: null,
    tv: null,
    mirroring: null,
    bluetooth: null,
    audioSettings: null,
    appsVersion: 0,
    actionsVersion: 0,
  };
}

/**
 * @template T
 * @param {T} initial
 */
export function createStore(initial) {
  let state = initial;
  /** @type {Set<(state: T) => void>} */
  const listeners = new Set();
  return {
    get: () => state,
    /** Shallow-merge a patch (only changed values notify). @param {Partial<T>} patch */
    set(patch) {
      const next = { ...state, ...patch };
      if (
        Object.keys(patch).every((k) => Object.is(state[/** @type {keyof T} */ (k)], next[/** @type {keyof T} */ (k)]))
      ) return;
      state = next;
      for (const fn of [...listeners]) fn(state);
    },
    /** Call `fn` now and after every change. Returns the unsubscribe function. @param {(state: T) => void} fn */
    subscribe(fn) {
      listeners.add(fn);
      fn(state);
      return () => listeners.delete(fn);
    },
  };
}

/** @param {AppState} state @param {import('./protocol.js').Hello} hello @param {number} [now] @returns {AppState} */
export function applyHello(state, hello, now = Date.now()) {
  const s = parseState(hello.state);
  return {
    ...state,
    hub: parseHubRef(hello.hub),
    session: hello.session,
    deviceId: hello.device_id,
    foreground: s.foreground,
    playback: s.playback,
    playbackAt: now,
    volume: s.volume,
    tv: s.tv,
    mirroring: s.mirroring,
    appsVersion: s.apps_version,
    actionsVersion: s.actions_version,
  };
}

/** @param {AppState} state @param {import('./protocol.js').HubEvent} event @param {number} [now] @returns {AppState} */
export function applyEvent(state, event, now = Date.now()) {
  if (!event.known) return state;
  switch (event.evt) {
    case 'playback':
      return { ...state, playback: event.data, playbackAt: now };
    case 'volume':
      return { ...state, volume: event.data };
    case 'foreground':
      return { ...state, foreground: event.data };
    case 'tv':
      return { ...state, tv: event.data };
    case 'mirroring':
      return { ...state, mirroring: event.data };
    case 'bluetooth':
      return { ...state, bluetooth: event.data };
    case 'audio_settings':
      return { ...state, audioSettings: event.data };
    case 'apps_changed':
      return { ...state, appsVersion: event.data.apps_version };
    case 'actions_changed':
      return { ...state, actionsVersion: event.data.actions_version };
    default:
      return state; // toast, action_finished and device_revoked are one-shot: screens listen to the client for those
  }
}

/**
 * Keep `store` in step with a client (anything with `on(type, fn)`). Returns the function that stops it.
 * @param {{ on: (type: string, fn: (...args: any[]) => void) => () => void }} client
 * @param {ReturnType<typeof createStore<AppState>>} store
 */
export function bindStore(client, store) {
  const offs = [
    client.on('state', (connection) => store.set({ connection })),
    client.on('hello', (hello) => store.set(applyHello(store.get(), hello))),
    client.on('event', (event) => store.set(applyEvent(store.get(), event))),
  ];
  return () => offs.forEach((off) => off());
}
