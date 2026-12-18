// @ts-check
// The hub connection: hello, typed events, commands with acks, pings, a coalesced pointer channel and reconnect.
// Same behavior as the native clients (PiTVKit HubClient, :core HubClient) with the browser's differences:
//   * auth is the HttpOnly session cookie the browser attaches by itself (no token here, no ?token=);
//   * a browser WebSocket cannot see the HTTP status of a refused upgrade, so a connection that never opened is
//     followed by a cheap HTTP probe to tell "not paired / forbidden" (stop) from "hub or network down" (retry);
//   * the page can be frozen or its socket silently dead after a screen lock, so resume() (visible, pageshow, online)
//     pings at once and replaces a socket that does not answer.

import { HubError } from './http.js';
import {
  CLOSE_REVOKED,
  encodeButton,
  encodeCmd,
  encodeMove,
  encodePing,
  encodeScroll,
  parseServerMessage,
} from './protocol.js';

/** @typedef {{ ackTimeoutMs: number, pingIntervalMs: number, pongTimeoutMs: number, resumePongTimeoutMs: number, backoffStartMs: number, backoffMaxMs: number, pointerIntervalMs: number }} Timing */

/**
 * Timing shared with the native apps (api-protocol.md §3.1, NFR-REL-02).
 * @type {Readonly<Timing>}
 */
export const TIMING = Object.freeze({
  ackTimeoutMs: 3000,
  pingIntervalMs: 5000,
  pongTimeoutMs: 3000,
  resumePongTimeoutMs: 1500,
  backoffStartMs: 250,
  backoffMaxMs: 2000,
  /** 1000 / 120 rounded up: at most 120 pointer messages per second. */
  pointerIntervalMs: 9,
});

/**
 * @typedef {object} SocketLike the part of WebSocket the client uses
 * @property {(data: string) => void} send
 * @property {(code?: number) => void} close
 * @property {((ev: any) => void) | null} onopen
 * @property {((ev: any) => void) | null} onmessage
 * @property {((ev: any) => void) | null} onclose
 * @property {((ev: any) => void) | null} onerror
 */
/** @typedef {'offline' | 'connecting' | 'connected' | 'reconnecting' | 'revoked' | 'unauthorized' | 'forbidden'} ConnectionState */
/** @typedef {'ok' | 'unauthorized' | 'forbidden' | 'down'} ProbeResult */
/**
 * @typedef {object} Timers
 * @property {(fn: () => void, ms: number) => any} setTimeout
 * @property {(id: any) => void} clearTimeout
 * @property {(fn: () => void, ms: number) => any} setInterval
 * @property {(id: any) => void} clearInterval
 * @property {() => number} now wall clock, milliseconds
 */

/** @returns {Timers} */
export function browserTimers() {
  return {
    setTimeout: (fn, ms) => globalThis.setTimeout(fn, ms),
    clearTimeout: (id) => globalThis.clearTimeout(id),
    setInterval: (fn, ms) => globalThis.setInterval(fn, ms),
    clearInterval: (id) => globalThis.clearInterval(id),
    now: () => Date.now(),
  };
}

/** `ws://host/api/v1/ws` (or `wss://`) for the page's own origin. @param {{ protocol: string, host: string }} location */
export function hubSocketUrl(location) {
  return `${location.protocol === 'https:' ? 'wss:' : 'ws:'}//${location.host}/api/v1/ws`;
}

export class HubClient {
  #url;
  #createSocket;
  #timers;
  /** @type {Timing} */
  #timing;
  #probe;
  #expectedVersion;

  /** @type {ConnectionState} */
  #state = 'offline';
  #running = false;
  /** @type {SocketLike | null} */
  #sock = null;
  /** @type {import('./protocol.js').Hello | null} */
  #hello = null;
  #everConnected = false;
  #versionWarned = false;
  /** @type {number} */
  #backoff;
  #nextId = 1;
  /** @type {Map<number, { resolve: (v: any) => void, reject: (e: Error) => void, timer: any }>} */
  #pending = new Map();
  /** @type {Map<string, Set<(...args: any[]) => void>>} */
  #listeners = new Map();
  /** @type {any} */
  #retryTimer = null;
  /** @type {any} */
  #pingTimer = null;
  /** @type {any} */
  #pongTimer = null;
  /** @type {any} */
  #pointerTimer = null;
  #move = { dx: 0, dy: 0 };
  #scroll = { dx: 0, dy: 0 };

  /**
   * @param {object} options
   * @param {string} options.url
   * @param {(url: string) => SocketLike} [options.createSocket] default: `new WebSocket(url)`
   * @param {Timers} [options.timers]
   * @param {Partial<Timing>} [options.timing]
   * @param {() => Promise<ProbeResult>} [options.probe] asked after a connection that never opened
   * @param {string | null} [options.expectedHubVersion] the hub version this page was loaded from
   */
  constructor({ url, createSocket, timers, timing, probe, expectedHubVersion = null }) {
    this.#url = url;
    this.#createSocket = createSocket ?? ((u) => new WebSocket(u));
    this.#timers = timers ?? browserTimers();
    this.#timing = { ...TIMING, ...timing };
    this.#probe = probe ?? null;
    this.#expectedVersion = expectedHubVersion;
    this.#backoff = this.#timing.backoffStartMs;
  }

  get state() {
    return this.#state;
  }
  get hello() {
    return this.#hello;
  }

  /**
   * Subscribe to `state` (ConnectionState), `hello` (Hello), `event` (HubEvent) or `hub_updated`
   * ({expected, actual}). Returns the unsubscribe function.
   * @param {string} type @param {(...args: any[]) => void} fn
   */
  on(type, fn) {
    let set = this.#listeners.get(type);
    if (!set) this.#listeners.set(type, set = new Set());
    set.add(fn);
    return () => void set.delete(fn);
  }

  /** @param {string} type @param {any} payload */
  #emit(type, payload) {
    for (const fn of [...(this.#listeners.get(type) ?? [])]) {
      try {
        fn(payload);
      } catch (error) {
        console.error(`listener for ${type} failed`, error);
      }
    }
  }

  /** @param {ConnectionState} next */
  #setState(next) {
    if (next === this.#state) return;
    this.#state = next;
    this.#emit('state', next);
  }

  // ------------------------------------------------------------------------------------------- lifecycle

  /** Start connecting (and reconnecting). Returns at once. */
  start() {
    if (this.#running) return;
    this.#running = true;
    this.#backoff = this.#timing.backoffStartMs;
    this.#connect();
  }

  /** Close for good. Pending commands fail with `disconnected`. */
  stop() {
    this.#halt('offline');
  }

  /** @param {ConnectionState} final */
  #halt(final) {
    this.#running = false;
    this.#clearRetry();
    this.#dropSocket();
    this.#hello = final === 'offline' ? null : this.#hello;
    this.#setState(final);
  }

  /**
   * The page is back (became visible, restored from the back/forward cache, or the network returned): do not wait for
   * the next ping or backoff. A live socket is pinged now and replaced if it does not answer in 1.5 s; anything else
   * reconnects immediately.
   * @param {string} [reason]
   */
  resume(reason = 'resume') {
    if (!this.#running) return;
    if (this.#state === 'connected' && this.#sock) {
      this.#ping(this.#timing.resumePongTimeoutMs);
      return;
    }
    void reason;
    this.#replace();
  }

  // ------------------------------------------------------------------------------------------- connection

  #connect() {
    this.#clearRetry();
    if (!this.#running || this.#sock) return;
    this.#setState(this.#everConnected ? 'reconnecting' : 'connecting');
    /** @type {SocketLike} */
    let sock;
    try {
      sock = this.#createSocket(this.#url);
    } catch {
      this.#scheduleRetry();
      return;
    }
    this.#sock = sock;
    let opened = false;
    sock.onopen = () => {
      if (this.#sock === sock) opened = true;
    };
    sock.onmessage = (ev) => {
      if (this.#sock === sock) this.#onFrame(String(ev.data));
    };
    sock.onclose = (ev) => {
      if (this.#sock === sock) this.#onClose(opened, typeof ev?.code === 'number' ? ev.code : 0);
    };
    sock.onerror = () => {}; // a close always follows
  }

  /** @param {boolean} opened @param {number} code */
  #onClose(opened, code) {
    this.#dropSocket(false);
    if (code === CLOSE_REVOKED) {
      this.#halt('revoked');
      return;
    }
    if (!this.#running) return;
    if (!opened && this.#probe) {
      this.#setState('reconnecting');
      void this.#afterRefusedOpen();
      return;
    }
    this.#scheduleRetry();
  }

  async #afterRefusedOpen() {
    /** @type {ProbeResult} */
    let verdict = 'down';
    try {
      verdict = this.#probe ? await this.#probe() : 'down';
    } catch {
      verdict = 'down';
    }
    if (!this.#running || this.#sock) return; // stopped, or resume() already started a new attempt
    if (verdict === 'unauthorized') this.#halt('unauthorized');
    else if (verdict === 'forbidden') this.#halt('forbidden');
    else this.#scheduleRetry();
  }

  #scheduleRetry() {
    if (!this.#running) return;
    this.#setState('reconnecting');
    const delay = this.#backoff;
    this.#backoff = Math.min(delay * 2, this.#timing.backoffMaxMs);
    this.#clearRetry();
    this.#retryTimer = this.#timers.setTimeout(() => {
      this.#retryTimer = null;
      this.#connect();
    }, delay);
  }

  #clearRetry() {
    if (this.#retryTimer !== null) this.#timers.clearTimeout(this.#retryTimer);
    this.#retryTimer = null;
  }

  /** Throw away the current socket without waiting for its close and connect again now. */
  #replace() {
    this.#dropSocket();
    this.#backoff = this.#timing.backoffStartMs;
    this.#connect();
  }

  /** @param {boolean} [closeIt] close the socket too (false when it already closed) */
  #dropSocket(closeIt = true) {
    const sock = this.#sock;
    this.#sock = null;
    if (sock) {
      sock.onopen =
        sock.onmessage =
        sock.onclose =
        sock.onerror =
          null;
      if (closeIt) {
        try {
          sock.close();
        } catch {
          // already closed
        }
      }
    }
    if (this.#pingTimer !== null) this.#timers.clearInterval(this.#pingTimer);
    if (this.#pointerTimer !== null) this.#timers.clearInterval(this.#pointerTimer);
    if (this.#pongTimer !== null) this.#timers.clearTimeout(this.#pongTimer);
    this.#pingTimer = this.#pointerTimer = this.#pongTimer = null;
    this.#move = { dx: 0, dy: 0 };
    this.#scroll = { dx: 0, dy: 0 };
    for (const p of this.#pending.values()) {
      this.#timers.clearTimeout(p.timer);
      p.reject(new HubError({ code: 'disconnected', message: 'Not connected to the hub' }));
    }
    this.#pending.clear(); // never replayed (NFR-REL-02)
  }

  // ------------------------------------------------------------------------------------------- incoming

  /** @param {string} text */
  #onFrame(text) {
    const msg = parseServerMessage(text);
    if (!msg) return;
    switch (msg.t) {
      case 'hello':
        this.#hello = msg;
        this.#everConnected = true;
        this.#backoff = this.#timing.backoffStartMs;
        this.#setState('connected');
        this.#pingTimer = this.#timers.setInterval(
          () => this.#ping(this.#timing.pongTimeoutMs),
          this.#timing.pingIntervalMs,
        );
        this.#pointerTimer = this.#timers.setInterval(() => this.#flushPointer(), this.#timing.pointerIntervalMs);
        this.#emit('hello', msg);
        this.#checkVersion(msg);
        break;
      case 'ack': {
        const p = this.#pending.get(msg.id);
        if (!p) break; // late ack for a command that already timed out
        this.#pending.delete(msg.id);
        this.#timers.clearTimeout(p.timer);
        if (msg.ok) p.resolve(msg.result);
        else p.reject(new HubError(msg.error ?? { code: 'internal', message: 'The hub refused the command' }));
        break;
      }
      case 'pong':
        if (this.#pongTimer !== null) this.#timers.clearTimeout(this.#pongTimer);
        this.#pongTimer = null;
        break;
      case 'evt':
        this.#emit('event', msg);
        if (msg.evt === 'device_revoked' && msg.known && msg.data.device_id === this.#hello?.device_id) {
          this.#halt('revoked');
        }
        break;
    }
  }

  /** The hub was updated while this page stayed open: ask for a reload (once). @param {import('./protocol.js').Hello} hello */
  #checkVersion(hello) {
    const actual = hello.hub.version;
    if (this.#versionWarned || !this.#expectedVersion || !actual || actual === this.#expectedVersion) return;
    this.#versionWarned = true;
    this.#emit('hub_updated', { expected: this.#expectedVersion, actual });
  }

  // ------------------------------------------------------------------------------------------- ping

  /** Send a ping; if no pong comes back in `timeoutMs` the socket is dead and is replaced. @param {number} timeoutMs */
  #ping(timeoutMs) {
    if (!this.#sock || this.#state !== 'connected') return;
    if (this.#pongTimer !== null) this.#timers.clearTimeout(this.#pongTimer); // a resume ping tightens an older deadline
    // arm the deadline before sending, so an answer can never arrive "before" it exists
    this.#pongTimer = this.#timers.setTimeout(() => {
      this.#pongTimer = null;
      this.#replace();
    }, timeoutMs);
    this.#safeSend(encodePing(this.#timers.now()));
  }

  /** @param {string} text */
  #safeSend(text) {
    try {
      this.#sock?.send(text);
    } catch {
      // the close event follows
    }
  }

  // ------------------------------------------------------------------------------------------- commands

  /**
   * Send a command and wait for its ack (3 s). Resolves with the ack's `result`; rejects with a HubError carrying the
   * hub's code, or `disconnected` / `timeout`. Never queued while offline.
   * @param {string} cmd @param {Record<string, unknown>} [args] @param {number} [timeoutMs] longer than the default for slow steps such as Bluetooth pairing
   * @returns {Promise<any>}
   */
  send(cmd, args = {}, timeoutMs = this.#timing.ackTimeoutMs) {
    const sock = this.#sock;
    if (this.#state !== 'connected' || !sock) {
      return Promise.reject(new HubError({ code: 'disconnected', message: 'Not connected to the hub' }));
    }
    const id = this.#nextId++;
    return new Promise((resolve, reject) => {
      const timer = this.#timers.setTimeout(() => {
        this.#pending.delete(id);
        reject(new HubError({ code: 'timeout', message: 'The hub did not answer in time' }));
      }, timeoutMs);
      this.#pending.set(id, { resolve, reject, timer });
      try {
        sock.send(encodeCmd(id, cmd, args));
      } catch {
        this.#pending.delete(id);
        this.#timers.clearTimeout(timer);
        reject(new HubError({ code: 'disconnected', message: 'Not connected to the hub' }));
      }
    });
  }

  // ------------------------------------------------------------------------------------------- pointer

  /** Relative pointer motion in pixels (already accelerated). Coalesced; dropped while offline. @param {number} dx @param {number} dy */
  movePointer(dx, dy) {
    if (this.#state !== 'connected') return;
    this.#move.dx += dx;
    this.#move.dy += dy;
  }

  /** Scroll in wheel notches. Coalesced; dropped while offline. @param {number} dx @param {number} dy */
  scrollPointer(dx, dy) {
    if (this.#state !== 'connected') return;
    this.#scroll.dx += dx;
    this.#scroll.dy += dy;
  }

  /** Buttons go out at once, after pending motion, so the order is kept. @param {'left' | 'right' | 'middle'} b @param {'down' | 'up' | 'click' | 'double'} a */
  button(b, a) {
    if (this.#state !== 'connected' || !this.#sock) return;
    this.#flushPointer();
    this.#safeSend(encodeButton(b, a));
  }

  #flushPointer() {
    if (!this.#sock || this.#state !== 'connected') return;
    const { dx: mx, dy: my } = this.#move;
    const { dx: sx, dy: sy } = this.#scroll;
    this.#move = { dx: 0, dy: 0 };
    this.#scroll = { dx: 0, dy: 0 };
    if (mx !== 0 || my !== 0) this.#safeSend(encodeMove(mx, my));
    if (sx !== 0 || sy !== 0) this.#safeSend(encodeScroll(sx, sy));
  }
}

/**
 * Reconnect at once when the page is shown again: visibilitychange (visible), pageshow and online.
 * @param {{ resume: (reason?: string) => void }} client
 * @param {{ document: Pick<Document, 'addEventListener' | 'removeEventListener' | 'visibilityState'>, window: Pick<Window, 'addEventListener' | 'removeEventListener'> }} [target]
 * @returns {() => void} detach
 */
export function attachLifecycle(client, target) {
  const doc = target?.document ?? document;
  const win = target?.window ?? window;
  const onVisibility = () => {
    if (doc.visibilityState === 'visible') client.resume('visible');
  };
  const onPageShow = () => client.resume('pageshow');
  const onOnline = () => client.resume('online');
  doc.addEventListener('visibilitychange', onVisibility);
  win.addEventListener('pageshow', onPageShow);
  win.addEventListener('online', onOnline);
  return () => {
    doc.removeEventListener('visibilitychange', onVisibility);
    win.removeEventListener('pageshow', onPageShow);
    win.removeEventListener('online', onOnline);
  };
}
