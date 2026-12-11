import { createPointerOutput, pointerDelta, scrollNotches } from '../app/core/pointer.js';
import { assertEquals } from './helpers.js';

Deno.test('pointer gain: slow is precise, fast goes far, capped at three times', () => {
  assertEquals(pointerDelta(10, 0, 1), [15, 0]); // speed 10 → gain 1.5
  assertEquals(pointerDelta(0, 20, 1), [0, 40]); // speed 20 → gain 2
  assertEquals(pointerDelta(100, 0, 1), [300, 0]); // capped: gain 3
  assertEquals(pointerDelta(10, 0, 2), [30, 0]); // sensitivity multiplies
  assertEquals(pointerDelta(0, 0, 1), [0, 0]);
});

Deno.test('scroll notches: 24 px is one notch, natural scrolling flips the sign, speed scales', () => {
  assertEquals(scrollNotches(24, false, 1), 1);
  assertEquals(scrollNotches(24, true, 1), -1);
  assertEquals(scrollNotches(-48, false, 1), -2);
  assertEquals(scrollNotches(24, false, 2), 2);
  assertEquals(scrollNotches(12, true, 0.5), -0.25);
});

function setup(prefs = {}) {
  const calls = [];
  const client = {
    movePointer: (dx, dy) => calls.push(['move', dx, dy]),
    scrollPointer: (dx, dy) => calls.push(['scroll', dx, dy]),
    button: (b, a) => calls.push(['button', b, a]),
  };
  const buzz = [];
  const haptics = { tap: (ms = 10) => buzz.push(ms) };
  const p = { sensitivity: 1, scrollSpeed: 1, natural: true, inertia: false, ...prefs };
  const started = [];
  const out = createPointerOutput({
    client,
    prefs: p,
    haptics,
    inertia: { start: (vx, vy) => started.push([vx, vy]) },
  });
  return { out, calls, buzz, prefs: p, started };
}

Deno.test('moves go out with the gain, scrolls as vertical notches', () => {
  const { out, calls } = setup();
  out.move(10, 0);
  out.scroll(5, 24);
  assertEquals(calls, [['move', 15, 0], ['scroll', 0, -1]]);
});

Deno.test('settings take effect at once, without rebuilding anything', () => {
  const { out, calls, prefs } = setup();
  prefs.sensitivity = 2;
  prefs.natural = false;
  prefs.scrollSpeed = 3;
  out.move(10, 0);
  out.scroll(0, 24);
  assertEquals(calls, [['move', 30, 0], ['scroll', 0, 3]]);
});

Deno.test('taps and drags become the right mouse buttons, with a buzz', () => {
  const { out, calls, buzz } = setup();
  out.tap();
  out.twoFingerTap();
  out.dragBegan();
  out.dragEnded();
  out.click();
  out.rightClick();
  assertEquals(calls, [
    ['button', 'left', 'click'],
    ['button', 'right', 'click'],
    ['button', 'left', 'down'],
    ['button', 'left', 'up'],
    ['button', 'left', 'click'],
    ['button', 'right', 'click'],
  ]);
  assertEquals(buzz, [10, 20, 20]);
});

Deno.test('a fast lift-off glides only when momentum is switched on', () => {
  const off = setup({ inertia: false });
  off.out.scrollEnd(0, -1);
  assertEquals(off.started, []);
  const on = setup({ inertia: true });
  on.out.scrollEnd(0, -1);
  assertEquals(on.started, [[0, -1]]);
});
