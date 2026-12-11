// @ts-check
// Small, non-secret preferences kept in localStorage (haptics on/off, which control surface). This is the only file
// that touches localStorage, and nothing here ever holds a token: the session is an HttpOnly cookie (ADR-015).
// Safari can refuse storage (private mode, blocked cookies), so every access is guarded and falls back to memory.

const PREFIX = 'pitv.';

/** @typedef {{ haptics: boolean, surface: 'dpad' | 'touch' }} Prefs */
/** @type {Prefs} */
export const DEFAULT_PREFS = Object.freeze({ haptics: true, surface: 'dpad' });

/** @returns {Pick<Storage, 'getItem' | 'setItem'> | null} */
function browserStorage() {
  try {
    return globalThis.localStorage ?? null;
  } catch {
    return null;
  }
}

/** @param {Pick<Storage, 'getItem' | 'setItem'> | null} [storage] defaults to localStorage; pass `null` for memory only */
export function createPrefs(storage = browserStorage()) {
  /** @type {Map<string, string>} */
  const memory = new Map();

  /** @param {string} key @returns {string | null} */
  function read(key) {
    try {
      const v = storage?.getItem(PREFIX + key);
      if (v !== null && v !== undefined) return v;
    } catch {
      // fall through to memory
    }
    return memory.get(key) ?? null;
  }

  /** @param {string} key @param {string} value */
  function write(key, value) {
    memory.set(key, value);
    try {
      storage?.setItem(PREFIX + key, value);
    } catch {
      // storage is full or refused: the value still holds for this page
    }
  }

  return {
    get haptics() {
      const v = read('haptics');
      return v === null ? DEFAULT_PREFS.haptics : v === 'true';
    },
    set haptics(on) {
      write('haptics', String(Boolean(on)));
    },
    get surface() {
      const v = read('surface');
      return v === 'touch' || v === 'dpad' ? v : DEFAULT_PREFS.surface;
    },
    set surface(value) {
      write('surface', value === 'touch' ? 'touch' : 'dpad');
    },
  };
}
