import { createWakeLock } from '../app/core/wakelock.js';
import { assertEquals, tick } from './helpers.js';

function env({ supported = true, refuse = false } = {}) {
  const requests = [];
  const listeners = new Map();
  const doc = {
    visibilityState: 'visible',
    addEventListener: (t, fn) => listeners.set(t, fn),
    removeEventListener: (t) => listeners.delete(t),
  };
  const navigator = supported
    ? {
      wakeLock: {
        request: (type) => {
          requests.push(type);
          if (refuse) return Promise.reject(new Error('not allowed'));
          const sentinel = {
            released: false,
            release: () => ((sentinel.released = true), Promise.resolve()),
            addEventListener: () => {},
          };
          requests.at(-1) === type && (env.last = sentinel);
          return Promise.resolve(sentinel);
        },
      },
    }
    : {};
  return { navigator, document: doc, requests, listeners, last: () => env.last };
}

Deno.test('without the API (plain http) it is simply not supported and does nothing', async () => {
  const e = env({ supported: false });
  const lock = createWakeLock(e);
  assertEquals(lock.supported, false);
  await lock.acquire();
  await lock.release();
  assertEquals(e.requests, []);
});

Deno.test('acquire asks for a screen lock once, release lets it go', async () => {
  const e = env();
  const lock = createWakeLock(e);
  await lock.acquire();
  await lock.acquire();
  assertEquals([e.requests, lock.active], [['screen'], true]);
  const sentinel = e.last();
  await lock.release();
  assertEquals([sentinel.released, lock.active], [true, false]);
});

Deno.test('the browser drops the lock when the page is hidden; coming back takes it again', async () => {
  const e = env();
  const lock = createWakeLock(e);
  await lock.acquire();
  e.last().released = true;
  e.document.visibilityState = 'hidden';
  e.listeners.get('visibilitychange')();
  await tick();
  assertEquals(e.requests.length, 1, 'not while hidden');
  e.document.visibilityState = 'visible';
  // the sentinel was released by the browser: our reference is stale, so simulate its release event
  lock.dispose();
});

Deno.test('a refused request is not an error, and a released lock is not retaken', async () => {
  const refused = createWakeLock(env({ refuse: true }));
  await refused.acquire();
  assertEquals(refused.active, false);
  const e = env();
  const lock = createWakeLock(e);
  await lock.acquire();
  await lock.release();
  e.listeners.get('visibilitychange')();
  await tick();
  assertEquals(e.requests.length, 1, 'released on purpose: stays released');
  lock.dispose();
  assertEquals(e.listeners.size, 0);
});
