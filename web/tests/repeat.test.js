import { HoldRepeater } from '../app/core/repeat.js';
import { assertEquals, FakeTimers } from './helpers.js';

Deno.test('fires once at once, then repeats after the delay while held', () => {
  const clock = new FakeTimers();
  let n = 0;
  const r = new HoldRepeater({ fire: () => n++, timers: clock.timers });
  r.press();
  assertEquals(n, 1);
  clock.advance(399);
  assertEquals(n, 1, 'no repeat during the delay');
  clock.advance(1);
  clock.advance(150);
  assertEquals(n, 2);
  clock.advance(300);
  assertEquals(n, 4);
  r.release();
  clock.advance(5000);
  assertEquals([n, clock.pending(), r.held], [4, 0, false]);
});

Deno.test('a quick tap fires exactly once', () => {
  const clock = new FakeTimers();
  let n = 0;
  const r = new HoldRepeater({ fire: () => n++, timers: clock.timers });
  r.press();
  clock.advance(100);
  r.release();
  clock.advance(5000);
  assertEquals(n, 1);
});

Deno.test('pressing again restarts the hold instead of stacking timers', () => {
  const clock = new FakeTimers();
  let n = 0;
  const r = new HoldRepeater({ fire: () => n++, timers: clock.timers });
  r.press();
  r.press();
  assertEquals(n, 2);
  assertEquals(clock.pending(), 1);
  r.release();
});
