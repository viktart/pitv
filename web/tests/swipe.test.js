import { SwipeMachine } from '../app/core/swipe.js';
import { assertEquals, FakeTimers } from './helpers.js';

function setup(options = {}) {
  const clock = new FakeTimers();
  const keys = [];
  const m = new SwipeMachine({ onKey: (k) => keys.push(k), timers: clock.timers, ...options });
  return { m, clock, keys };
}

Deno.test('a quick tap is OK', () => {
  const { m, clock, keys } = setup();
  m.down(100, 100);
  clock.advance(120);
  m.up();
  assertEquals(keys, ['ok']);
});

Deno.test('a tap that wanders a little is still a tap, one that wanders far is not', () => {
  const a = setup();
  a.m.down(100, 100);
  a.m.move(106, 104);
  a.clock.advance(100);
  a.m.up();
  assertEquals(a.keys, ['ok']);
  const b = setup({ threshold: 100 });
  b.m.down(100, 100);
  b.m.move(130, 100); // 30 px: no arrow yet, but too far for a tap
  b.clock.advance(100);
  b.m.up();
  assertEquals(b.keys, []);
});

Deno.test('a long press without moving does nothing', () => {
  const { m, clock, keys } = setup();
  m.down(0, 0);
  clock.advance(251);
  m.up();
  assertEquals(keys, []);
});

Deno.test('a swipe is an arrow in the dominant direction', () => {
  for (const [to, key] of [[[60, 0], 'right'], [[-60, 5], 'left'], [[3, 60], 'down'], [[-4, -60], 'up']]) {
    const { m, clock, keys } = setup();
    m.down(100, 100);
    m.move(100 + to[0], 100 + to[1]);
    clock.advance(50);
    m.up();
    assertEquals(keys, [key], `swipe ${to}`);
  }
});

Deno.test('dragging on gives an arrow every threshold, and lifting after a swipe is not a tap', () => {
  const { m, clock, keys } = setup({ threshold: 30 });
  m.down(0, 0);
  for (let x = 10; x <= 100; x += 10) m.move(x, 0);
  assertEquals(keys, ['right', 'right', 'right']);
  m.up();
  assertEquals(keys.length, 3);
  assertEquals(clock.pending(), 0);
});

Deno.test('holding still after a swipe repeats the last arrow until the finger lifts', () => {
  const { m, clock, keys } = setup();
  m.down(0, 0);
  m.move(40, 0);
  assertEquals(keys, ['right']);
  clock.advance(399);
  assertEquals(keys.length, 1);
  clock.advance(1); // repeat starts
  clock.advance(180 * 3);
  assertEquals(keys, ['right', 'right', 'right', 'right']);
  m.up();
  clock.advance(5000);
  assertEquals([keys.length, clock.pending()], [4, 0]);
});

Deno.test('moving again resets the hold; a cancelled gesture is neither tap nor swipe', () => {
  const { m, clock, keys } = setup();
  m.down(0, 0);
  m.move(40, 0);
  clock.advance(300);
  m.move(40, 40); // a new direction
  assertEquals(keys, ['right', 'down']);
  clock.advance(300);
  assertEquals(keys.length, 2, 'the hold timer restarted');
  m.cancel();
  clock.advance(5000);
  assertEquals([keys.length, clock.pending()], [2, 0]);
  m.down(0, 0);
  clock.advance(10);
  m.cancel();
  m.up();
  assertEquals(keys.length, 2);
});

Deno.test('move and up without a down are ignored', () => {
  const { m, keys } = setup();
  m.move(100, 100);
  m.up();
  assertEquals(keys, []);
});
