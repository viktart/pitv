import { displayPosition, formatClock } from '../app/core/position.js';
import { assertEquals } from './helpers.js';

const playing = { status: 'playing', paused: false, live: false, position: 40, duration: 100, speed: 1 };

Deno.test('the position moves between the hub events at the playback speed', () => {
  assertEquals(displayPosition(playing, 1000, 1000), 40);
  assertEquals(displayPosition(playing, 1000, 1500), 40.5);
  assertEquals(displayPosition({ ...playing, speed: 1.5 }, 1000, 3000), 43);
});

Deno.test('it never passes the end, and stands still when paused, loading, live or idle', () => {
  assertEquals(displayPosition(playing, 0, 600_000), 100);
  assertEquals(displayPosition({ ...playing, paused: true }, 0, 5000), 40);
  assertEquals(displayPosition({ ...playing, status: 'paused' }, 0, 5000), 40);
  assertEquals(displayPosition({ ...playing, status: 'loading' }, 0, 5000), 40);
  assertEquals(displayPosition({ ...playing, live: true }, 0, 5000), 40);
  assertEquals(displayPosition({ ...playing, status: 'idle' }, 0, 5000), 40);
});

Deno.test('no position from the hub means none here; a clock that runs backwards does not rewind', () => {
  assertEquals(displayPosition(null, 0, 1000), null);
  assertEquals(displayPosition({ ...playing, position: null }, 0, 1000), null);
  assertEquals(displayPosition(playing, 5000, 1000), 40);
  assertEquals(displayPosition({ ...playing, duration: null }, 0, 2000), 42);
});

Deno.test('clock text is m:ss, then h:mm:ss', () => {
  assertEquals(formatClock(0), '0:00');
  assertEquals(formatClock(9.9), '0:09');
  assertEquals(formatClock(75), '1:15');
  assertEquals(formatClock(3599), '59:59');
  assertEquals(formatClock(3600), '1:00:00');
  assertEquals(formatClock(3725), '1:02:05');
  assertEquals(formatClock(-3), '0:00');
});
