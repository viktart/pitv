// @ts-check
// The "touch" control surface (Siri-Remote style): a swipe is an arrow, a tap is OK. Keep dragging for more arrows
// (one per `threshold` pixels), or hold the finger still after a swipe to repeat the last arrow.

/** @typedef {'up' | 'down' | 'left' | 'right' | 'ok'} SwipeKey */

export class SwipeMachine {
  #onKey;
  #timers;
  #threshold;
  #tapMs;
  #tapSlop;
  #holdDelayMs;
  #holdEveryMs;
  #down = false;
  #ox = 0;
  #oy = 0;
  #startedAt = 0;
  #maxDistance = 0;
  #sx = 0;
  #sy = 0;
  /** @type {SwipeKey | null} */
  #last = null;
  #emitted = false;
  /** @type {any} */
  #holdTimer = null;
  /** @type {any} */
  #repeatTimer = null;

  /**
   * @param {object} options
   * @param {(key: SwipeKey) => void} options.onKey
   * @param {Pick<import('./client.js').Timers, 'setTimeout' | 'clearTimeout' | 'setInterval' | 'clearInterval' | 'now'>} options.timers
   * @param {number} [options.threshold] pixels per arrow
   * @param {number} [options.tapMs] longest press that still counts as a tap
   * @param {number} [options.tapSlop] furthest a finger may wander and still tap
   * @param {number} [options.holdDelayMs] stillness after a swipe before it repeats
   * @param {number} [options.holdEveryMs] repeat interval
   */
  constructor({ onKey, timers, threshold = 28, tapMs = 250, tapSlop = 10, holdDelayMs = 400, holdEveryMs = 180 }) {
    this.#onKey = onKey;
    this.#timers = timers;
    this.#threshold = threshold;
    this.#tapMs = tapMs;
    this.#tapSlop = tapSlop;
    this.#holdDelayMs = holdDelayMs;
    this.#holdEveryMs = holdEveryMs;
  }

  /** @param {number} x @param {number} y */
  down(x, y) {
    this.#clearTimers();
    this.#down = true;
    this.#ox = this.#sx = x;
    this.#oy = this.#sy = y;
    this.#startedAt = this.#timers.now();
    this.#maxDistance = 0;
    this.#last = null;
    this.#emitted = false;
  }

  /** @param {number} x @param {number} y */
  move(x, y) {
    if (!this.#down) return;
    this.#maxDistance = Math.max(this.#maxDistance, Math.hypot(x - this.#sx, y - this.#sy));
    const dx = x - this.#ox;
    const dy = y - this.#oy;
    if (Math.max(Math.abs(dx), Math.abs(dy)) < this.#threshold) return;
    /** @type {SwipeKey} */
    const key = Math.abs(dx) >= Math.abs(dy) ? (dx > 0 ? 'right' : 'left') : dy > 0 ? 'down' : 'up';
    this.#ox = x;
    this.#oy = y;
    this.#fire(key);
  }

  up() {
    if (!this.#down) return;
    this.#down = false;
    this.#clearTimers();
    const quick = this.#timers.now() - this.#startedAt <= this.#tapMs;
    if (!this.#emitted && quick && this.#maxDistance < this.#tapSlop) this.#onKey('ok');
  }

  cancel() {
    this.#down = false;
    this.#clearTimers();
  }

  /** @param {SwipeKey} key */
  #fire(key) {
    this.#emitted = true;
    this.#last = key;
    this.#clearTimers();
    this.#onKey(key);
    // stay put after a swipe and the arrow repeats
    this.#holdTimer = this.#timers.setTimeout(() => {
      this.#holdTimer = null;
      this.#repeatTimer = this.#timers.setInterval(() => this.#last && this.#onKey(this.#last), this.#holdEveryMs);
    }, this.#holdDelayMs);
  }

  #clearTimers() {
    if (this.#holdTimer !== null) this.#timers.clearTimeout(this.#holdTimer);
    if (this.#repeatTimer !== null) this.#timers.clearInterval(this.#repeatTimer);
    this.#holdTimer = this.#repeatTimer = null;
  }
}
