import { applyEvent, applyHello, bindStore, createStore, initialState } from '../app/core/store.js';
import { parseServerMessage } from '../app/core/protocol.js';
import { assert, assertEquals, connect, harness, HELLO } from './helpers.js';

const evt = (name, data) => parseServerMessage(JSON.stringify({ t: 'evt', evt: name, data }));

Deno.test('hello fills the snapshot', () => {
  const s = applyHello(initialState(), parseServerMessage(JSON.stringify(HELLO)));
  assertEquals([s.hub?.name, s.session, s.deviceId], ['Pi TV', 's_1', 'd_1']);
  assertEquals([s.volume?.level, s.foreground?.app, s.tv?.power], [40, 'launcher', 'on']);
  assertEquals([s.appsVersion, s.actionsVersion], [1, 1]);
  assertEquals(s.playback?.status, 'idle');
});

Deno.test('events update their part of the state and nothing else', () => {
  let s = applyHello(initialState(), parseServerMessage(JSON.stringify(HELLO)));
  s = applyEvent(s, evt('playback', { status: 'playing', speed: 1.25, position: 5, duration: 60, queue: [] }));
  assertEquals([s.playback?.status, s.playback?.speed, s.volume?.level], ['playing', 1.25, 40]);
  s = applyEvent(s, evt('volume', { level: 55, muted: true }));
  assertEquals([s.volume?.level, s.volume?.muted], [55, true]);
  s = applyEvent(s, evt('foreground', { app: 'mpv', app_id: 'mpv' }));
  assertEquals(s.foreground?.app, 'mpv');
  s = applyEvent(s, evt('tv', { power: 'standby', active_source: false, cec_available: true }));
  assertEquals(s.tv?.power, 'standby');
  s = applyEvent(
    s,
    evt('mirroring', { airplay: { enabled: true, active: true, client: 'iPhone' }, android: { active: false } }),
  );
  assertEquals(s.mirroring?.airplay.client, 'iPhone');
  s = applyEvent(s, evt('apps_changed', { apps_version: 4 }));
  s = applyEvent(s, evt('actions_changed', { actions_version: 3 }));
  assertEquals([s.appsVersion, s.actionsVersion], [4, 3]);
});

Deno.test('one-shot and unknown events leave the state object untouched', () => {
  const s = applyHello(initialState(), parseServerMessage(JSON.stringify(HELLO)));
  for (
    const e of [
      evt('toast', { level: 'info', message: 'x' }),
      evt('action_finished', { run_id: 'r', id: 'a' }),
      evt('hologram', {}),
    ]
  ) {
    assert(applyEvent(s, e) === s);
  }
});

Deno.test('the store notifies on change only and supports unsubscribe', () => {
  const store = createStore({ a: 1, b: 'x' });
  const seen = [];
  const off = store.subscribe((s) => seen.push(s.a));
  assertEquals(seen, [1]);
  store.set({ a: 1 });
  assertEquals(seen, [1], 'same value: no notification');
  store.set({ a: 2 });
  off();
  store.set({ a: 3 });
  assertEquals(seen, [1, 2]);
  assertEquals(store.get(), { a: 3, b: 'x' });
});

Deno.test('bindStore keeps the store in step with a client', () => {
  const h = harness();
  const store = createStore(initialState());
  const unbind = bindStore(h.client, store);
  h.client.start();
  assertEquals(store.get().connection, 'connecting');
  connect(h);
  assertEquals([store.get().connection, store.get().hub?.name], ['connected', 'Pi TV']);
  h.last().receive({ t: 'evt', evt: 'volume', data: { level: 12, muted: false } });
  assertEquals(store.get().volume?.level, 12);
  unbind();
  h.last().receive({ t: 'evt', evt: 'volume', data: { level: 99, muted: false } });
  assertEquals(store.get().volume?.level, 12);
});

Deno.test('playback snapshots are stamped so the scrubber can interpolate from them', () => {
  const hello = applyHello(initialState(), parseServerMessage(JSON.stringify(HELLO)), 5000);
  assertEquals(hello.playbackAt, 5000);
  const playing = applyEvent(hello, evt('playback', { status: 'playing', position: 10, speed: 1 }), 7000);
  assertEquals([playing.playbackAt, playing.playback?.position], [7000, 10]);
  const volume = applyEvent(playing, evt('volume', { level: 1, muted: false }), 9000);
  assertEquals(volume.playbackAt, 7000, 'only playback events move the stamp');
});
