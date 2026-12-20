// @ts-check
// Small, non-secret preferences kept in localStorage (haptics, control surface, trackpad and keyboard settings). This is
// the only file that touches localStorage, and nothing here ever holds a token: the session is an HttpOnly cookie
// (ADR-015). Safari can refuse storage (private mode, blocked cookies), so every access is guarded and falls back to
// memory for the life of the page. Stored values are validated on read, so a bad value can never break a screen.

const PREFIX = 'pitv.';

/** Ranges of the two sliders (1.0 is the native apps' default). */
export const SENSITIVITY_RANGE = Object.freeze({ min: 0.5, max: 3, step: 0.1 });
export const SCROLL_SPEED_RANGE = Object.freeze({ min: 0.5, max: 3, step: 0.1 });

export const SURFACES = /** @type {const} */ (['dpad', 'touch', 'trackpad']);
export const KEYBOARD_MODES = /** @type {const} */ (['live', 'compose']);
/** How "Send a link" plays by default (api-protocol.md `play.mode`). */
export const SHARE_MODES = /** @type {const} */ (['auto', 'now', 'queue', 'browser', 'app']);
/** SponsorBlock for links sent from here: the hub's setting, or forced on or off. */
export const SPONSORBLOCK_CHOICES = /** @type {const} */ (['default', 'on', 'off']);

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

  /** @param {string} key @param {boolean} fallback */
  const readBool = (key, fallback) => {
    const v = read(key);
    return v === null ? fallback : v === 'true';
  };
  /** @param {string} key @param {{ min: number, max: number }} range @param {number} fallback */
  const readNumber = (key, range, fallback) => {
    const v = Number(read(key));
    return read(key) !== null && Number.isFinite(v) ? Math.min(range.max, Math.max(range.min, v)) : fallback;
  };
  /** @template {string} T @param {string} key @param {readonly T[]} values @returns {T} */
  const readEnum = (key, values) => {
    const v = read(key);
    return /** @type {T} */ (values.find((x) => x === v) ?? values[0]);
  };

  return {
    get haptics() {
      return readBool('haptics', true);
    },
    set haptics(on) {
      write('haptics', String(Boolean(on)));
    },
    /** Which control surface is showing. */
    get surface() {
      return readEnum('surface', SURFACES);
    },
    set surface(value) {
      write('surface', SURFACES.includes(value) ? value : SURFACES[0]);
    },
    /** Pointer speed multiplier. */
    get sensitivity() {
      return readNumber('sensitivity', SENSITIVITY_RANGE, 1);
    },
    set sensitivity(value) {
      write('sensitivity', String(value));
    },
    get scrollSpeed() {
      return readNumber('scrollSpeed', SCROLL_SPEED_RANGE, 1);
    },
    set scrollSpeed(value) {
      write('scrollSpeed', String(value));
    },
    /** Natural scrolling: the page follows the fingers. */
    get natural() {
      return readBool('natural', true);
    },
    set natural(on) {
      write('natural', String(Boolean(on)));
    },
    /** Scroll momentum after two fingers lift. */
    get inertia() {
      return readBool('inertia', false);
    },
    set inertia(on) {
      write('inertia', String(Boolean(on)));
    },
    /** Keep the phone awake while the trackpad is showing (needs the Wake Lock API). */
    get keepAwake() {
      return readBool('keepAwake', false);
    },
    set keepAwake(on) {
      write('keepAwake', String(Boolean(on)));
    },
    get shareMode() {
      return readEnum('shareMode', SHARE_MODES);
    },
    set shareMode(value) {
      write('shareMode', SHARE_MODES.includes(value) ? value : SHARE_MODES[0]);
    },
    get sponsorblock() {
      return readEnum('sponsorblock', SPONSORBLOCK_CHOICES);
    },
    set sponsorblock(value) {
      write('sponsorblock', SPONSORBLOCK_CHOICES.includes(value) ? value : SPONSORBLOCK_CHOICES[0]);
    },
    get keyboardMode() {
      return readEnum('keyboardMode', KEYBOARD_MODES);
    },
    set keyboardMode(value) {
      write('keyboardMode', KEYBOARD_MODES.includes(value) ? value : KEYBOARD_MODES[0]);
    },
  };
}

/** @returns {Pick<Storage, 'getItem' | 'setItem'> | null} */
function browserStorage() {
  try {
    return globalThis.localStorage ?? null;
  } catch {
    return null;
  }
}
