// @ts-check
// Rules of the touch surface in the player (E15-S13, port of E10-S11): slide to scrub, tap an edge to skip 10 s, tap the
// middle for OK. Same constants and test table (`protocol/touch-surface-cases.json`) as `PiTVKit` and `:core`.
// Outside the player the surface keeps `swipe.js` (swipe = arrow, hold repeats).

export const SLOP = 10;
export const TAP_MAX_SECONDS = 0.25;
export const SWIPE_THRESHOLD = 24;
export const SEEK_STEP = 10;
export const MOVE_INTERVAL = 1 / 30;
export const CANCEL_WINDOW = 1;
export const TAP_ACCUMULATE_SECONDS = 1.2;

/**
 * The surface scrubs only while mpv is in front with a seekable video (not live, duration known).
 * @param {string | null | undefined} app the foreground app
 * @param {import('./protocol.js').Playback | null} playback
 */
export function scrubs(app, playback) {
  if (app !== 'mpv' || !playback || playback.live) return false;
  const d = playback.duration;
  return d !== null && d !== undefined && d > 0 && (playback.status === 'playing' || playback.status === 'paused');
}

/**
 * Left and right quarters skip, the middle half is OK. Physical left stays "back" in right-to-left layouts.
 * @param {number} x @param {number} width @returns {'left' | 'middle' | 'right'}
 */
export function zone(x, width) {
  if (width <= 0) return 'middle';
  const f = x / width;
  return f < 0.25 ? 'left' : f >= 0.75 ? 'right' : 'middle';
}

/**
 * Seconds of video per pixel of finger travel: 1 s per 8 px when slow (fine control); from 800 px/s up, 150 px cross the whole
 * video, never less than 13x the slow rate; in between it blends.
 * @param {number} v px/s @param {number} [duration] seconds of video
 */
export function gain(v, duration = 0) {
  const slow = 1 / 8;
  const fast = Math.max(duration / 150, slow * 13);
  const t = Math.min(Math.max((Math.abs(v) - 100) / 700, 0), 1);
  return slow + t * (fast - slow);
}

/** @param {number} t @param {number} duration */
export function clampTarget(t, duration) {
  return Math.min(Math.max(t, 0), Math.max(0, duration - 1));
}

/** @param {number} seconds */
export function clockText(seconds) {
  const s = Math.max(0, Math.round(seconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  const two = (/** @type {number} */ n) => String(n).padStart(2, '0');
  return h > 0 ? `${h}:${two(m)}:${two(sec)}` : `${m}:${two(sec)}`;
}

/** @param {number} delta */
export function deltaText(delta) {
  return (delta >= 0 ? '+' : '\u2212') + clockText(Math.abs(delta));
}

/** @param {number} dx @param {number} dy @param {number} [threshold] */
export function swipeKey(dx, dy, threshold = SWIPE_THRESHOLD) {
  if (Math.abs(dx) < threshold && Math.abs(dy) < threshold) return 'ok';
  return Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? 'right' : 'left') : dy > 0 ? 'down' : 'up';
}

/**
 * @typedef {{ type: 'scrubBegin', position: number } | { type: 'scrubMove', position: number, delta: number }
 *   | { type: 'scrubEnd', position: number } | { type: 'scrubCancel' } | { type: 'seek', seconds: number }
 *   | { type: 'key', key: string }} TouchAction
 */

/** Classifies one touch from finger down to lift: feed it `update` for each movement and `end` on lift. */
export class TouchGesture {
  #startX;
  #width;
  #scrubbing;
  #startPosition;
  #duration;
  /** @type {'undecided' | 'scrubbing' | 'vertical'} */
  #phase = 'undecided';
  #lastX = 0;
  #lastT = 0;
  #lastSent = -1;
  #tx = 0;
  #ty = 0;
  target;

  /**
   * @param {object} o
   * @param {number} o.startX @param {number} o.width
   * @param {boolean} o.scrubbing fixed at touch-down: a drag that started in one mode finishes in it
   * @param {number} [o.position] @param {number} [o.duration]
   */
  constructor({ startX, width, scrubbing, position = 0, duration = 0 }) {
    this.#startX = startX;
    this.#width = width;
    this.#scrubbing = scrubbing;
    this.#startPosition = position;
    this.#duration = duration;
    this.target = position;
  }

  get isScrubbing() {
    return this.#phase === 'scrubbing';
  }

  get delta() {
    return this.target - this.#startPosition;
  }

  /** @param {number} tx @param {number} ty @param {number} t seconds since touch-down @returns {TouchAction[]} */
  update(tx, ty, t) {
    this.#tx = tx;
    this.#ty = ty;
    if (!this.#scrubbing) return [];
    /** @type {TouchAction[]} */
    const out = [];
    if (this.#phase === 'undecided') {
      if (Math.abs(tx) > SLOP && Math.abs(tx) > Math.abs(ty)) {
        this.#phase = 'scrubbing';
        out.push({ type: 'scrubBegin', position: this.#startPosition });
      } else if (Math.abs(ty) > SLOP) {
        this.#phase = 'vertical';
      }
    }
    if (this.#phase !== 'scrubbing') return out;
    const dt = Math.max(t - this.#lastT, 0.001);
    const dx = tx - this.#lastX;
    this.#lastX = tx;
    this.#lastT = t;
    this.target = clampTarget(this.target + dx * gain(dx / dt, this.#duration), this.#duration);
    if (t - this.#lastSent >= MOVE_INTERVAL) {
      this.#lastSent = t;
      out.push({ type: 'scrubMove', position: this.target, delta: this.delta });
    }
    return out;
  }

  /** @param {number} t seconds since touch-down @returns {TouchAction[]} */
  end(t) {
    if (!this.#scrubbing) return [{ type: 'key', key: swipeKey(this.#tx, this.#ty) }];
    if (this.#phase === 'scrubbing') {
      return [
        Math.abs(this.delta) <= CANCEL_WINDOW ? { type: 'scrubCancel' } : { type: 'scrubEnd', position: this.target },
      ];
    }
    if (this.#phase === 'vertical') {
      return Math.abs(this.#ty) >= SWIPE_THRESHOLD ? [{ type: 'key', key: this.#ty > 0 ? 'down' : 'up' }] : [];
    }
    if (t >= TAP_MAX_SECONDS || Math.abs(this.#tx) > SLOP || Math.abs(this.#ty) > SLOP) return [];
    const z = zone(this.#startX, this.#width);
    return z === 'left'
      ? [{ type: 'seek', seconds: -SEEK_STEP }]
      : z === 'right'
      ? [{ type: 'seek', seconds: SEEK_STEP }]
      : [{ type: 'key', key: 'ok' }];
  }
}

/** Edge taps in a row add up (three right taps = +30 s). */
export class SkipAccumulator {
  total = 0;
  #lastAt = -1e9;

  /** @param {number} seconds @param {number} now seconds */
  add(seconds, now) {
    if (now - this.#lastAt > TAP_ACCUMULATE_SECONDS || (this.total !== 0 && (this.total > 0) !== (seconds > 0))) {
      this.total = 0;
    }
    this.total += seconds;
    this.#lastAt = now;
    return this.total;
  }

  /** @param {number} total */
  static label(total) {
    return (total >= 0 ? '+' : '\u2212') + String(Math.abs(Math.trunc(total)));
  }
}
