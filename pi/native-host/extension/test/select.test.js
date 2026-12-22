import { pickActive, shouldSend } from '../select.js';

const assertEquals = (actual, expected) => {
  if (JSON.stringify(actual) !== JSON.stringify(expected)) {
    throw new Error(`expected ${JSON.stringify(expected)}, got ${JSON.stringify(actual)}`);
  }
};
const frame = (frameId, status, area, playedAt) => ({
  frameId,
  video: status && { status, position: 1 },
  area,
  playedAt,
});

Deno.test('the playing video wins over a larger paused one', () => {
  assertEquals(pickActive([frame(0, 'paused', 900, 50), frame(1, 'playing', 100, 40)]).frameId, 1);
});

Deno.test('two playing at once: the larger one', () => {
  assertEquals(pickActive([frame(0, 'playing', 100, 90), frame(2, 'loading', 300, 10)]).frameId, 2);
});

Deno.test('nothing playing: the one that played last', () => {
  assertEquals(pickActive([frame(0, 'paused', 900, 10), frame(3, 'ended', 100, 20)]).frameId, 3);
});

Deno.test('frames without a video are not picked', () => {
  assertEquals(pickActive([frame(0, null, 0, 0)]), null);
  assertEquals(pickActive([]), null);
});

Deno.test('send on every change, but the position alone at most once a second', () => {
  const s = { status: 'playing', position: 1, tracks: null };
  assertEquals(shouldSend(null, s, 0), true);
  assertEquals(shouldSend(s, null, 0), true);
  assertEquals(shouldSend(null, null, 5000), false);
  assertEquals(shouldSend(s, { ...s, status: 'paused' }, 0), true);
  assertEquals(shouldSend(s, { ...s, position: 1.4 }, 300), false);
  assertEquals(shouldSend(s, { ...s, position: 2 }, 1000), true);
  assertEquals(shouldSend(s, { ...s }, 5000), false);
});
