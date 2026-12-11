import { GestureMachine } from '../app/core/gestures.js';
import { assert, assertEquals } from './helpers.js';

/** A machine that records what it outputs. */
function setup(options = {}) {
  const log = [];
  const out = {
    move: (dx, dy) => log.push(['move', dx, dy]),
    scroll: (dx, dy) => log.push(['scroll', dx, dy]),
    scrollEnd: (vx, vy) => log.push(['scrollEnd', vx, vy]),
    tap: () => log.push(['tap']),
    twoFingerTap: () => log.push(['twoFingerTap']),
    dragBegan: () => log.push(['dragBegan']),
    dragEnded: () => log.push(['dragEnded']),
  };
  const m = new GestureMachine({ out, ...options });
  return { m, log, names: () => log.map((e) => e[0]) };
}
const p = (x, y) => ({ x, y });

Deno.test('one finger moves once it passes the slop, then follows each step', () => {
  const { m, log } = setup();
  m.touches(0, [p(0, 0)]);
  m.touches(16, [p(3, 0)]);
  assertEquals(log, [], 'under the slop: nothing yet');
  m.touches(32, [p(10, 0)]);
  assertEquals(log, [['move', 10, 0]], 'the distance gathered so far arrives at once');
  m.touches(48, [p(14, 3)]);
  assertEquals(log.at(-1), ['move', 4, 3]);
  m.touches(64, []);
  assertEquals(log.length, 2, 'lifting after movement is not a tap');
  assertEquals(m.mode, 'idle');
});

Deno.test('a tap clicks, however long, unless it turned into a drag', () => {
  const quick = setup();
  quick.m.touches(0, [p(50, 50)]);
  quick.m.touches(100, []);
  assertEquals(quick.names(), ['tap']);
  const slow = setup();
  slow.m.touches(0, [p(50, 50)]);
  slow.m.touches(900, []); // nobody called tick(), so it never became a drag
  assertEquals(slow.names(), ['tap']);
});

Deno.test('a two-finger tap right-clicks, but only if it is quick', () => {
  const quick = setup();
  quick.m.touches(0, [p(0, 0)]);
  quick.m.touches(10, [p(0, 0), p(40, 0)]);
  quick.m.touches(200, [p(0, 0)]); // one lifts
  quick.m.touches(210, []);
  assertEquals(quick.names(), ['twoFingerTap']);
  const slow = setup();
  slow.m.touches(0, [p(0, 0), p(40, 0)]);
  slow.m.touches(500, []);
  assertEquals(slow.names(), [], 'a slow two-finger rest is neither a tap nor a click');
});

Deno.test('two fingers scroll by the centroid movement and report their lift-off speed', () => {
  const { m, log } = setup();
  m.touches(0, [p(0, 0), p(40, 0)]);
  for (let i = 1; i <= 6; i++) m.touches(i * 16, [p(0, -i * 10), p(40, -i * 10)]);
  const scrolls = log.filter((e) => e[0] === 'scroll');
  assert(scrolls.length >= 5, 'scrolling started after the slop');
  assertEquals(Math.round(scrolls.reduce((n, s) => n + s[2], 0)), -60, 'every pixel of movement arrives exactly once');
  assertEquals(scrolls.every((s) => s[1] === 0), true);
  m.touches(6 * 16 + 10, []); // lift 10 ms after the last move
  const end = log.at(-1);
  assertEquals(end[0], 'scrollEnd');
  assert(end[2] < -0.5 && end[2] > -1.2, `lift-off speed ${end[2]} px/ms`);
  assertEquals(end[1], 0);
});

Deno.test('lifting after a pause has no speed, so there is no glide', () => {
  const { m, log } = setup();
  m.touches(0, [p(0, 0), p(40, 0)]);
  for (let i = 1; i <= 4; i++) m.touches(i * 16, [p(0, i * 12), p(40, i * 12)]);
  m.touches(500, []);
  assertEquals(log.at(-1), ['scrollEnd', 0, 0]);
});

Deno.test('a second finger landing or lifting does not make the pointer jump', () => {
  const { m, log } = setup();
  m.touches(0, [p(0, 0)]);
  m.touches(16, [p(20, 0)]); // moving
  const before = log.length;
  m.touches(32, [p(20, 0), p(120, 0)]); // a second finger far away: the centroid leaps 50 px
  assertEquals(log.length, before, 'the jump is swallowed');
  m.touches(48, [p(20, 10), p(120, 10)]);
  assertEquals(log.at(-1), ['scroll', 0, 10], 'from here two fingers scroll');
  m.touches(64, [p(20, 10)]); // one lifts: the centroid leaps back
  assertEquals(log.length, before + 1);
  m.touches(80, []);
});

Deno.test('hold, then move drags: long press starts it, moves need no slop, lifting ends it', () => {
  const { m, log } = setup();
  m.touches(0, [p(100, 100)]);
  assertEquals(m.msUntilLongPress(0), 350);
  assertEquals(m.msUntilLongPress(100), 250);
  m.tick(349);
  assertEquals(log, [], 'too early');
  m.tick(350);
  assertEquals(log, [['dragBegan']]);
  assertEquals(m.mode, 'drag');
  m.touches(360, [p(101, 100)]); // a one-pixel move already drags
  assertEquals(log.at(-1), ['move', 1, 0]);
  m.touches(380, [p(110, 105)]);
  assertEquals(log.at(-1), ['move', 9, 5]);
  m.touches(400, []);
  assertEquals(log.map((e) => e[0]), ['dragBegan', 'move', 'move', 'dragEnded']);
  assertEquals(m.msUntilLongPress(500), null);
});

Deno.test('a long press is only possible for one still finger', () => {
  const moved = setup();
  moved.m.touches(0, [p(0, 0)]);
  moved.m.touches(16, [p(30, 0)]);
  assertEquals(moved.m.msUntilLongPress(20), null, 'once it moves it is a move, not a long press');
  moved.m.tick(1000);
  assertEquals(moved.names(), ['move']);
  const two = setup();
  two.m.touches(0, [p(0, 0), p(40, 0)]);
  assertEquals(two.m.msUntilLongPress(0), null);
  assertEquals(setup().m.msUntilLongPress(0), null, 'idle');
});

Deno.test('cancel ends an open drag and never clicks', () => {
  const drag = setup();
  drag.m.touches(0, [p(0, 0)]);
  drag.m.tick(400);
  drag.m.cancel();
  assertEquals(drag.names(), ['dragBegan', 'dragEnded']);
  assertEquals(drag.m.mode, 'idle');
  const pending = setup();
  pending.m.touches(0, [p(0, 0)]);
  pending.m.cancel();
  pending.m.touches(50, []);
  assertEquals(pending.names(), []);
});

Deno.test('after a gesture the machine is ready for the next one', () => {
  const { m, names } = setup();
  m.touches(0, [p(0, 0)]);
  m.touches(50, []);
  m.touches(1000, [p(0, 0)]);
  m.touches(1050, []);
  assertEquals(names(), ['tap', 'tap']);
});
