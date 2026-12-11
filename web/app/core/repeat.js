// @ts-check
// Press-and-hold: fire once at once, then keep firing while held (arrows, volume).

export class HoldRepeater {
  #fire;
  #timers;
  #delayMs;
  #everyMs;
  /** @type {any} */
  #delay = null;
  /** @type {any} */
  #interval = null;

  /**
   * @param {{ fire: () => void, timers: Pick<import('./client.js').Timers, 'setTimeout' | 'clearTimeout' | 'setInterval' | 'clearInterval'>, delayMs?: number, everyMs?: number }} options
   */
  constructor({ fire, timers, delayMs = 400, everyMs = 150 }) {
    this.#fire = fire;
    this.#timers = timers;
    this.#delayMs = delayMs;
    this.#everyMs = everyMs;
  }

  get held() {
    return this.#delay !== null || this.#interval !== null;
  }

  press() {
    this.release();
    this.#fire();
    this.#delay = this.#timers.setTimeout(() => {
      this.#delay = null;
      this.#interval = this.#timers.setInterval(() => this.#fire(), this.#everyMs);
    }, this.#delayMs);
  }

  release() {
    if (this.#delay !== null) this.#timers.clearTimeout(this.#delay);
    if (this.#interval !== null) this.#timers.clearInterval(this.#interval);
    this.#delay = this.#interval = null;
  }
}
