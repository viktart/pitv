// @ts-check
// Keep the phone's screen awake while the trackpad is in use. The Screen Wake Lock API needs a secure context, so over
// plain http (the default) it is simply not there and the Settings switch is hidden (E15-S01).

/** @typedef {{ release: () => Promise<void>, addEventListener?: (type: string, listener: () => void) => void }} Sentinel */

/**
 * @param {{ navigator?: { wakeLock?: { request: (type: 'screen') => Promise<Sentinel> } }, document?: Pick<Document, 'addEventListener' | 'removeEventListener' | 'visibilityState'> }} [env]
 */
export function createWakeLock(env = {}) {
  const nav = env.navigator ?? globalThis.navigator;
  const doc = env.document ?? globalThis.document;
  const api = nav?.wakeLock;
  /** @type {Sentinel | null} */
  let sentinel = null;
  let wanted = false;

  async function request() {
    if (!api || !wanted || sentinel) return;
    try {
      sentinel = await api.request('screen');
      sentinel.addEventListener?.('release', () => {
        sentinel = null;
      });
    } catch {
      sentinel = null; // refused (low battery, tab not visible): try again when the page is shown
    }
  }

  const onVisible = () => {
    if (doc?.visibilityState === 'visible') void request(); // the browser drops the lock when the page is hidden
  };
  doc?.addEventListener('visibilitychange', onVisible);

  return {
    supported: Boolean(api),
    /** Keep the screen on from now until `release()`. */
    async acquire() {
      wanted = true;
      await request();
    },
    async release() {
      wanted = false;
      const s = sentinel;
      sentinel = null;
      try {
        await s?.release();
      } catch {
        // already released
      }
    },
    get active() {
      return sentinel !== null;
    },
    dispose() {
      doc?.removeEventListener('visibilitychange', onVisible);
    },
  };
}
