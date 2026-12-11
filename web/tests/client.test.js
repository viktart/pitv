import { attachLifecycle, hubSocketUrl, TIMING } from '../app/core/client.js';
import { assert, assertEquals, assertRejectsWith, connect, harness, HELLO, tick } from './helpers.js';

Deno.test('becomes connected on hello, not on open', () => {
  const h = harness();
  h.client.start();
  assertEquals(h.client.state, 'connecting');
  h.last().open();
  assertEquals(h.client.state, 'connecting');
  const hellos = [];
  h.client.on('hello', (m) => hellos.push(m));
  h.last().receive(HELLO);
  assertEquals(h.client.state, 'connected');
  assertEquals(h.states, ['connecting', 'connected']);
  assertEquals(hellos.length, 1);
  assertEquals(h.client.hello?.device_id, 'd_1');
  assertEquals(h.last().url, 'ws://hub/api/v1/ws');
});

Deno.test('send resolves with the ack result and rejects with the hub error', async () => {
  const h = harness();
  connect(h);
  const ok = h.client.send('volume', { op: 'step', value: 5 });
  assertEquals(h.last().sent.at(-1), { t: 'cmd', id: 1, cmd: 'volume', args: { op: 'step', value: 5 } });
  h.last().receive({ t: 'ack', id: 1, ok: true, result: { level: 45, muted: false } });
  assertEquals(await ok, { level: 45, muted: false });

  const bad = h.client.send('launch', { app: 'nope' });
  h.last().receive({
    t: 'ack',
    id: 2,
    ok: false,
    error: { code: 'not_found', message: 'No such app', details: { app: 'nope' } },
  });
  const error = await assertRejectsWith(bad, 'not_found');
  assertEquals(error.details, { app: 'nope' });
});

Deno.test('send while not connected fails at once and sends nothing', async () => {
  const h = harness();
  await assertRejectsWith(h.client.send('key', { key: 'up' }), 'disconnected'); // never started
  h.client.start();
  h.last().open();
  await assertRejectsWith(h.client.send('key', { key: 'up' }), 'disconnected'); // no hello yet
  assertEquals(h.last().sent, []);
});

Deno.test('a command without an ack fails with timeout after 3 s, and a late ack is ignored', async () => {
  const h = harness();
  connect(h);
  const slow = h.client.send('tv', { op: 'wake' });
  const outcome = assertRejectsWith(slow, 'timeout');
  h.clock.advance(TIMING.ackTimeoutMs - 1);
  h.clock.advance(1);
  await outcome;
  h.last().receive({ t: 'ack', id: 1, ok: true, result: {} }); // too late: nothing to resolve
  const next = h.client.send('key', { key: 'ok' });
  h.last().receive({ t: 'ack', id: 2, ok: true, result: {} });
  assertEquals(await next, {});
});

Deno.test('pings every 5 s with the wall clock and keeps the socket while pongs arrive', () => {
  const h = harness();
  connect(h);
  h.last().autoPong = true;
  h.clock.advance(4999);
  assertEquals(h.last().frames('ping'), []);
  h.clock.advance(1);
  assertEquals(h.last().frames('ping'), [{ t: 'ping', ts: h.clock.now() }]);
  h.clock.advance(60_000);
  assertEquals(h.sockets.length, 1);
  assertEquals(h.last().frames('ping').length, 13);
  assertEquals(h.client.state, 'connected');
});

Deno.test('a ping that gets no pong in 3 s replaces the socket and reconnects at once', () => {
  const h = harness();
  connect(h);
  const first = h.last();
  h.clock.advance(5000); // ping
  h.clock.advance(2999);
  assertEquals(h.sockets.length, 1);
  h.clock.advance(1);
  assertEquals(h.sockets.length, 2);
  assert(first.closed);
  assertEquals(h.client.state, 'reconnecting');
  h.last().open();
  h.last().receive(HELLO);
  assertEquals(h.client.state, 'connected');
});

Deno.test('a closed connection fails pending commands and nothing is replayed', async () => {
  const h = harness();
  connect(h);
  const pending = h.client.send('playback', { op: 'toggle' });
  const failed = assertRejectsWith(pending, 'disconnected');
  h.last().serverClose(1006);
  await failed;
  assertEquals(h.client.state, 'reconnecting');
  h.clock.advance(TIMING.backoffStartMs);
  assertEquals(h.sockets.length, 2);
  h.last().open();
  h.last().receive(HELLO);
  h.clock.advance(100);
  assertEquals(h.last().frames('cmd'), [], 'the old command must not be replayed');
});

Deno.test('reconnect backs off 250, 500, 1000, 2000, 2000 ms and starts over after a hello', () => {
  const h = harness();
  h.client.start();
  for (const delay of [250, 500, 1000, 2000, 2000]) {
    const before = h.sockets.length;
    h.last().serverClose(1006); // refused before it ever opened (no probe configured)
    h.clock.advance(delay - 1);
    assertEquals(h.sockets.length, before, `still waiting at ${delay - 1} ms`);
    h.clock.advance(1);
    assertEquals(h.sockets.length, before + 1, `reconnected after ${delay} ms`);
  }
  h.last().open();
  h.last().receive(HELLO);
  h.last().serverClose(1006);
  h.clock.advance(250);
  assertEquals(h.sockets.length, 7, 'the delay is back to 250 ms after a successful hello');
});

Deno.test('pointer motion is coalesced to at most 120 messages a second without losing any distance', () => {
  const h = harness();
  connect(h);
  for (let i = 0; i < 1000; i++) {
    h.client.movePointer(1, 0.5);
    h.client.scrollPointer(0, 0.01);
    h.clock.advance(1);
  }
  h.clock.advance(TIMING.pointerIntervalMs);
  const moves = h.last().frames('m');
  const scrolls = h.last().frames('s');
  assert(moves.length <= 120 && moves.length > 50, `${moves.length} move frames in one second`);
  assert(scrolls.length <= 120, `${scrolls.length} scroll frames`);
  assertEquals(Math.round(moves.reduce((n, m) => n + m.dx, 0)), 1000);
  assertEquals(Math.round(moves.reduce((n, m) => n + m.dy, 0)), 500);
  assertEquals(Math.round(scrolls.reduce((n, m) => n + m.dy, 0) * 100), 1000);
});

Deno.test('a button flushes pending motion first so the order is kept', () => {
  const h = harness();
  connect(h);
  h.client.movePointer(4, 2);
  h.client.scrollPointer(0, 1);
  h.client.button('left', 'down');
  h.client.movePointer(1, 1);
  h.client.button('left', 'up');
  assertEquals(h.last().sent.map((m) => m.t), ['m', 's', 'b', 'm', 'b']);
  assertEquals(h.last().sent[2], { t: 'b', b: 'left', a: 'down' });
});

Deno.test('pointer input while offline is dropped, not queued or replayed', () => {
  const h = harness();
  h.client.start();
  h.client.movePointer(9, 9); // not connected yet
  h.client.button('left', 'click');
  connect(h);
  h.client.movePointer(1, 1);
  h.last().serverClose(1006);
  h.client.movePointer(7, 7); // reconnecting
  h.client.button('right', 'click');
  h.clock.advance(250);
  h.last().open();
  h.last().receive(HELLO);
  h.clock.advance(100);
  assertEquals(h.sockets[0].frames('m'), [], 'the move before the close never made it out');
  assertEquals(h.last().sent, []);
});

Deno.test('close code 4401 means revoked and stops reconnecting', () => {
  const h = harness();
  connect(h);
  h.last().serverClose(4401);
  assertEquals(h.client.state, 'revoked');
  h.clock.advance(60_000);
  assertEquals(h.sockets.length, 1);
  assertEquals(h.clock.pending(), 0);
  h.client.resume('visible'); // nothing to resume
  assertEquals(h.sockets.length, 1);
});

Deno.test('device_revoked for this device revokes at once; for another device it is just an event', () => {
  const h = harness();
  connect(h);
  const events = [];
  h.client.on('event', (e) => events.push(e));
  h.last().receive({ t: 'evt', evt: 'device_revoked', data: { device_id: 'd_other' } });
  assertEquals(h.client.state, 'connected');
  h.last().receive({ t: 'evt', evt: 'device_revoked', data: { device_id: 'd_1' } });
  assertEquals(h.client.state, 'revoked');
  assertEquals(events.map((e) => e.data.device_id), ['d_other', 'd_1']);
  h.clock.advance(60_000);
  assertEquals(h.sockets.length, 1);
});

Deno.test('resume pings a live socket and keeps it when the pong arrives', () => {
  const h = harness();
  connect(h);
  h.clock.advance(1000);
  h.client.resume('visible');
  assertEquals(h.last().frames('ping').length, 1);
  h.last().receive({ t: 'pong', ts: 1, hub_ts: 1 });
  h.clock.advance(1499); // the resume deadline passes without a replacement because the pong arrived
  assertEquals(h.sockets.length, 1);
  h.last().autoPong = true; // from here on the hub answers the regular pings too
  h.clock.advance(10_000);
  assertEquals(h.sockets.length, 1);
});

Deno.test('resume replaces a socket that stays silent for 1.5 s (a phone that was locked)', () => {
  const h = harness();
  connect(h);
  h.client.resume('visible');
  h.clock.advance(TIMING.resumePongTimeoutMs - 1);
  assertEquals(h.sockets.length, 1);
  h.clock.advance(1);
  assertEquals(h.sockets.length, 2);
  h.last().open();
  h.last().receive(HELLO);
  assertEquals(h.client.state, 'connected');
});

Deno.test('resume while waiting to retry connects at once and resets the backoff', () => {
  const h = harness();
  h.client.start();
  for (let i = 0; i < 3; i++) {
    h.last().serverClose(1006);
    h.clock.advance(4000);
  }
  h.last().serverClose(1006); // now waiting 2 s
  const before = h.sockets.length;
  h.client.resume('online');
  assertEquals(h.sockets.length, before + 1);
  h.last().serverClose(1006);
  h.clock.advance(250);
  assertEquals(h.sockets.length, before + 2, 'backoff restarted at 250 ms');
});

Deno.test('resume replaces a connection attempt that is stuck', () => {
  const h = harness();
  h.client.start();
  const stuck = h.last();
  h.client.resume('pageshow');
  assertEquals(h.sockets.length, 2);
  assert(stuck.closed);
});

Deno.test('a connection that never opened asks the probe: unauthorized and forbidden stop, down keeps trying', async () => {
  for (const [verdict, final] of [['unauthorized', 'unauthorized'], ['forbidden', 'forbidden']]) {
    const h = harness({ probe: () => Promise.resolve(verdict) });
    h.client.start();
    h.last().serverClose(1006);
    await tick();
    assertEquals(h.client.state, final);
    h.clock.advance(60_000);
    assertEquals(h.sockets.length, 1, `${verdict}: no more attempts`);
    assertEquals(h.clock.pending(), 0);
  }
  for (
    const probe of [() => Promise.resolve('down'), () => Promise.resolve('ok'), () => Promise.reject(new Error('boom'))]
  ) {
    const h = harness({ probe });
    h.client.start();
    h.last().serverClose(1006);
    await tick();
    assertEquals(h.client.state, 'reconnecting');
    h.clock.advance(250);
    assertEquals(h.sockets.length, 2);
  }
});

Deno.test('the probe is only asked when the socket never opened', async () => {
  let asked = 0;
  const h = harness({ probe: () => (asked++, Promise.resolve('unauthorized')) });
  connect(h);
  h.last().serverClose(1006); // it had opened and said hello: an ordinary drop
  await tick();
  assertEquals([asked, h.client.state], [0, 'reconnecting']);
  h.clock.advance(250);
  h.last().open(); // opened but then closed before the hello: still no probe
  h.last().serverClose(1006);
  await tick();
  assertEquals(asked, 0);
});

Deno.test('a resume during the probe wins: the stale verdict is ignored', async () => {
  let release;
  const h = harness({ probe: () => new Promise((resolve) => (release = resolve)) });
  h.client.start();
  h.last().serverClose(1006);
  h.client.resume('online'); // a new attempt starts while the probe is out
  assertEquals(h.sockets.length, 2);
  release('unauthorized');
  await tick();
  assertEquals(h.client.state, 'connecting');
});

Deno.test('a hub updated under an open page asks for a reload, once', () => {
  const h = harness({ expectedHubVersion: '0.0.9' });
  const seen = [];
  h.client.on('hub_updated', (d) => seen.push(d));
  connect(h);
  assertEquals(seen, [{ expected: '0.0.9', actual: '0.1.0' }]);
  h.last().serverClose(1006);
  h.clock.advance(250);
  h.last().open();
  h.last().receive(HELLO);
  assertEquals(seen.length, 1);

  const same = harness({ expectedHubVersion: '0.1.0' });
  const none = [];
  same.client.on('hub_updated', (d) => none.push(d));
  connect(same);
  assertEquals(none, []);
});

Deno.test('stop closes everything: pending commands fail and no timer is left', async () => {
  const h = harness();
  connect(h);
  const pending = h.client.send('key', { key: 'ok' });
  const failed = assertRejectsWith(pending, 'disconnected');
  const socket = h.last();
  h.client.stop();
  await failed;
  assertEquals(h.client.state, 'offline');
  assert(socket.closed);
  assertEquals(h.clock.pending(), 0);
  h.clock.advance(60_000);
  assertEquals(h.sockets.length, 1);
  h.client.start(); // can be started again
  assertEquals(h.sockets.length, 2);
});

Deno.test('events are typed, unknown ones are passed on as unknown, garbage is ignored', () => {
  const h = harness();
  connect(h);
  const events = [];
  h.client.on('event', (e) => events.push(e));
  h.last().receive({ t: 'evt', evt: 'playback', data: { status: 'playing', speed: 1.25, queue: [] } });
  h.last().receive({ t: 'evt', evt: 'hologram', data: { x: 1 } });
  h.last().receive('not json at all');
  h.last().receive({ t: 'from_the_future' });
  h.last().receive({ t: 'pong', ts: 1, hub_ts: 1 });
  assertEquals(h.client.state, 'connected');
  assertEquals(events.map((e) => [e.evt, e.known]), [['playback', true], ['hologram', false]]);
  assertEquals(events[0].data.status, 'playing');
  assertEquals(events[0].data.speed, 1.25);
});

Deno.test('a listener that throws does not break the client', () => {
  const h = harness();
  const real = console.error;
  console.error = () => {};
  try {
    h.client.on('hello', () => {
      throw new Error('bad listener');
    });
    const later = [];
    h.client.on('hello', (m) => later.push(m));
    connect(h);
    assertEquals(h.client.state, 'connected');
    assertEquals(later.length, 1);
  } finally {
    console.error = real;
  }
});

Deno.test('unsubscribing stops delivery', () => {
  const h = harness();
  const seen = [];
  const off = h.client.on('state', (s) => seen.push(s));
  h.client.start();
  off();
  h.client.stop();
  assertEquals(seen, ['connecting']);
});

Deno.test('the socket URL follows the page: ws for http, wss for https, same host', () => {
  assertEquals(hubSocketUrl({ protocol: 'http:', host: 'pitv.local:8765' }), 'ws://pitv.local:8765/api/v1/ws');
  assertEquals(hubSocketUrl({ protocol: 'https:', host: 'pitv.local:8765' }), 'wss://pitv.local:8765/api/v1/ws');
});

Deno.test('the client never puts a token anywhere: the socket URL has no query', () => {
  const h = harness();
  h.client.start();
  assertEquals(new URL(h.last().url).search, '');
});

Deno.test('lifecycle events resume the client: visible, pageshow, online', () => {
  const listeners = { doc: new Map(), win: new Map() };
  const target = (bag) => ({
    addEventListener: (type, fn) => bag.set(type, fn),
    removeEventListener: (type) => bag.delete(type),
  });
  const doc = { ...target(listeners.doc), visibilityState: 'hidden' };
  const win = target(listeners.win);
  const calls = [];
  const detach = attachLifecycle({ resume: (reason) => calls.push(reason) }, { document: doc, window: win });
  listeners.doc.get('visibilitychange')();
  assertEquals(calls, [], 'hidden does not resume');
  doc.visibilityState = 'visible';
  listeners.doc.get('visibilitychange')();
  listeners.win.get('pageshow')();
  listeners.win.get('online')();
  assertEquals(calls, ['visible', 'pageshow', 'online']);
  detach();
  assertEquals([listeners.doc.size, listeners.win.size], [0, 0]);
});
