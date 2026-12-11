// Shared test helpers: assertions, a manual clock, a fake WebSocket and a client harness. Not shipped to browsers.
import { HubClient } from '../app/core/client.js';

export function assert(condition, message = 'assertion failed') {
  if (!condition) throw new Error(message);
}

function same(a, b) {
  if (Object.is(a, b)) return true;
  if (typeof a !== 'object' || typeof b !== 'object' || a === null || b === null) return false;
  if (Array.isArray(a) !== Array.isArray(b)) return false;
  const ka = Object.keys(a);
  const kb = Object.keys(b);
  return ka.length === kb.length && ka.every((k) => Object.hasOwn(b, k) && same(a[k], b[k]));
}

export function assertEquals(actual, expected, message = '') {
  if (!same(actual, expected)) {
    throw new Error(`${message}\n  expected ${JSON.stringify(expected)}\n  got      ${JSON.stringify(actual)}`);
  }
}

/** Await `promise` and require it to reject with a HubError whose code is `code`. */
export async function assertRejectsWith(promise, code) {
  try {
    await promise;
  } catch (error) {
    assertEquals(error?.code, code, `rejected with ${error?.name}: ${error?.message}`);
    return error;
  }
  throw new Error(`expected a rejection with code ${code}, but it resolved`);
}

/** `null` and an absent key are the same on the wire. */
export function stripNull(value) {
  if (Array.isArray(value)) return value.map(stripNull);
  if (value && typeof value === 'object') {
    return Object.fromEntries(Object.entries(value).filter(([, v]) => v !== null).map(([k, v]) => [k, stripNull(v)]));
  }
  return value;
}

/** Let queued promise callbacks run. */
export async function tick(times = 5) {
  for (let i = 0; i < times; i++) await Promise.resolve();
}

/** A clock the test moves by hand. */
export class FakeTimers {
  #now = 1_000_000;
  #seq = 0;
  #items = new Map();

  /** The object a HubClient takes as `timers`. */
  get timers() {
    return {
      setTimeout: (fn, ms) => this.#add(fn, ms, 0),
      clearTimeout: (id) => void this.#items.delete(id),
      setInterval: (fn, ms) => this.#add(fn, ms, ms),
      clearInterval: (id) => void this.#items.delete(id),
      now: () => this.#now,
    };
  }

  #add(fn, ms, every) {
    const id = ++this.#seq;
    this.#items.set(id, { at: this.#now + ms, fn, every });
    return id;
  }

  now() {
    return this.#now;
  }

  /** Timers still scheduled. */
  pending() {
    return this.#items.size;
  }

  advance(ms) {
    const end = this.#now + ms;
    for (;;) {
      let next = null;
      for (const [id, item] of this.#items) {
        if (item.at <= end && (next === null || item.at < next.item.at || (item.at === next.item.at && id < next.id))) {
          next = { id, item };
        }
      }
      if (next === null) break;
      this.#now = next.item.at;
      if (next.item.every) next.item.at += next.item.every;
      else this.#items.delete(next.id);
      next.item.fn();
    }
    this.#now = end;
  }
}

export class FakeSocket {
  constructor(url) {
    this.url = url;
    this.sent = [];
    this.closed = false;
    this.onopen =
      this.onmessage =
      this.onclose =
      this.onerror =
        null;
  }
  send(data) {
    if (this.closed) throw new Error('socket is closed');
    const message = JSON.parse(data);
    this.sent.push(message);
    // a healthy hub answers every ping at once
    if (this.autoPong && message.t === 'ping') this.receive({ t: 'pong', ts: message.ts, hub_ts: message.ts });
  }
  close() {
    this.closed = true; // a client that closes a socket itself has already detached its handlers
  }
  // --- driven by the tests
  open() {
    this.onopen?.({});
  }
  receive(message) {
    this.onmessage?.({ data: typeof message === 'string' ? message : JSON.stringify(message) });
  }
  serverClose(code = 1006) {
    this.closed = true;
    this.onclose?.({ code });
  }
  /** Frames of one type, e.g. `s.frames('m')`. */
  frames(t) {
    return this.sent.filter((m) => m.t === t);
  }
}

export const HELLO = {
  t: 'hello',
  hub: { id: 'hub-1', name: 'Pi TV', version: '0.1.0', api: 1 },
  session: 's_1',
  device_id: 'd_1',
  state: {
    foreground: { app: 'launcher', app_id: 'pitv-launcher' },
    playback: {
      status: 'idle',
      item: null,
      position: null,
      duration: null,
      paused: false,
      speed: 1,
      live: false,
      queue: [],
    },
    volume: { level: 40, muted: false, sink: { id: '52', name: 'HDMI' } },
    tv: { power: 'on', active_source: true, cec_available: true },
    mirroring: { airplay: { enabled: true, active: false, client: null }, android: { active: false, device: null } },
    apps_version: 1,
    actions_version: 1,
  },
};

/** A client wired to fake time and fake sockets. */
export function harness(options = {}) {
  const clock = new FakeTimers();
  const sockets = [];
  const states = [];
  const client = new HubClient({
    url: 'ws://hub/api/v1/ws',
    createSocket: (url) => {
      const socket = new FakeSocket(url);
      sockets.push(socket);
      return socket;
    },
    timers: clock.timers,
    ...options,
  });
  client.on('state', (s) => states.push(s));
  return { client, clock, sockets, states, last: () => sockets[sockets.length - 1] };
}

/** Start the client and complete the handshake on the newest socket. */
export function connect(h, hello = HELLO) {
  if (h.client.state === 'offline') h.client.start();
  h.last().open();
  h.last().receive(hello);
}
