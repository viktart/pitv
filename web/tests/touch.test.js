import { clockText, deltaText, gain, scrubs, SkipAccumulator, TouchGesture, zone } from '../app/core/touch.js';
import { assert, assertEquals } from './helpers.js';

// The same table runs in Swift (PiTVKit), Kotlin (:core) and the hub tests: protocol/touch-surface-cases.json
const cases = JSON.parse(Deno.readTextFileSync('../protocol/touch-surface-cases.json'));

const close = (a, b) => Math.abs(a - b) < 0.01;

function matches(actions, expected, name) {
  assertEquals(actions.length, expected.length, `${name}: ${JSON.stringify(actions)} vs ${JSON.stringify(expected)}`);
  actions.forEach((a, i) => {
    const e = expected[i];
    assertEquals(a.type, e.type, name);
    if ('position' in e) assert(close(a.position, e.position), `${name}: position ${a.position} vs ${e.position}`);
    if ('delta' in e) assert(close(a.delta, e.delta), `${name}: delta ${a.delta} vs ${e.delta}`);
    if ('seconds' in e) assertEquals(a.seconds, e.seconds, name);
    if ('key' in e) assertEquals(a.key, e.key, name);
  });
}

Deno.test('zones', () => {
  for (const c of cases.zone) assertEquals(zone(c.x, c.width), c.zone, `x=${c.x}`);
});

Deno.test('gain curve', () => {
  for (const c of cases.gain) assert(Math.abs(gain(c.v, c.duration) - c.gain) < 0.0001, `v=${c.v}`);
});

Deno.test('the surface scrubs only for seekable video in mpv', () => {
  for (const c of cases.scrubs) {
    const playback = { status: c.status, live: c.live, duration: c.duration };
    assertEquals(scrubs(c.app, playback), c.scrubs, JSON.stringify(c));
  }
  assertEquals(scrubs('mpv', null), false);
});

Deno.test('gestures', () => {
  const d = cases.defaults;
  for (const c of cases.gestures) {
    const g = new TouchGesture({
      startX: c.startX,
      width: d.width,
      scrubbing: c.scrubbing,
      position: d.position,
      duration: c.duration ?? d.duration,
    });
    for (const u of c.updates) matches(g.update(u.tx, u.ty, u.t), u.emits ?? [], c.name);
    matches(g.end(c.endT), c.end, c.name);
  }
});

Deno.test('edge taps add up', () => {
  for (const c of cases.skips) {
    const acc = new SkipAccumulator();
    c.taps.forEach((tap, i) => assertEquals(acc.add(tap.s, tap.at), c.totals[i], c.name));
  }
  assertEquals(SkipAccumulator.label(30), '+30');
  assertEquals(SkipAccumulator.label(-20), '\u221220');
});

Deno.test('time text', () => {
  for (const c of cases.text) {
    if ('seconds' in c) assertEquals(clockText(c.seconds), c.clock);
    if ('delta' in c) assertEquals(deltaText(c.delta), c.text);
  }
});
