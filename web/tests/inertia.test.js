import { ScrollInertia } from '../app/core/inertia.js';
import { assert, assertEquals, FakeTimers } from './helpers.js';

function setup() {
  const clock = new FakeTimers();
  const frames = [];
  const inertia = new ScrollInertia({ emit: (dx, dy) => frames.push([dx, dy]), timers: clock.timers });
  return { clock, frames, inertia };
}

Deno.test('a fast lift-off glides and fades out by itself', () => {
  const { clock, frames, inertia } = setup();
  inertia.start(0, -1); // 1 px/ms upwards
  assertEquals(inertia.running, true);
  clock.advance(16);
  assertEquals(frames.length, 1);
  assertEquals(Math.round(frames[0][1]), -16);
  clock.advance(5000);
  assert(frames.length > 20 && frames.length < 120, `${frames.length} frames`);
  const speeds = frames.map((f) => Math.abs(f[1]));
  assert(speeds.every((s, i) => i === 0 || s < speeds[i - 1]), 'each frame is slower than the last');
  assertEquals([inertia.running, clock.pending()], [false, 0]);
});

Deno.test('a slow lift-off does not glide, and a touch stops a glide', () => {
  const { clock, frames, inertia } = setup();
  inertia.start(0, 0.05);
  assertEquals([inertia.running, clock.pending()], [false, 0]);
  inertia.start(1, 0);
  clock.advance(48);
  inertia.stop();
  const seen = frames.length;
  clock.advance(1000);
  assertEquals([frames.length, clock.pending()], [seen, 0]);
});

Deno.test('starting again replaces the glide instead of stacking timers', () => {
  const { clock, inertia } = setup();
  inertia.start(1, 0);
  inertia.start(0, 1);
  assertEquals(clock.pending(), 1);
  inertia.stop();
});
