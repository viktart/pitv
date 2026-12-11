// @ts-check
// A short vibration on a press, where the browser has one (Android Chrome). iOS Safari has no Vibration API, so there
// it does nothing; the Settings toggle is only offered when the API exists.

/**
 * @param {{ prefs: { haptics: boolean }, vibrate?: ((ms: number) => unknown) | null }} options
 */
export function createHaptics({ prefs, vibrate = defaultVibrate() }) {
  return {
    /** Whether this browser can vibrate at all. */
    supported: typeof vibrate === 'function',
    /** A press. @param {number} [ms] */
    tap(ms = 10) {
      if (typeof vibrate === 'function' && prefs.haptics) {
        try {
          vibrate(ms);
        } catch {
          // some browsers refuse without a user gesture; that is fine
        }
      }
    },
  };
}

/** @returns {((ms: number) => unknown) | null} */
function defaultVibrate() {
  const nav = globalThis.navigator;
  return nav && typeof nav.vibrate === 'function' ? (ms) => nav.vibrate(ms) : null;
}
