// @ts-check
// Optional scroll momentum: after two fingers lift while still moving, the scroll carries on and fades out.

export class ScrollInertia {
  #emit;
  #timers;
  #frameMs;
  #friction;
  #minSpeed;
  #startSpeed;
  #vx = 0;
  #vy = 0;
  /** @type {any} */
  #timer = null;

  /**
   * @param {object} options
   * @param {(dx: number, dy: number) => void} options.emit one frame of movement in px
   * @param {Pick<import('./client.js').Timers, 'setInterval' | 'clearInterval'>} options.timers
   * @param {number} [options.frameMs]
   * @param {number} [options.friction] speed kept per frame
   * @param {number} [options.minSpeed] px/ms below which it stops
   * @param {number} [options.startSpeed] px/ms a lift-off must exceed to start it
   */
  constructor({ emit, timers, frameMs = 16, friction = 0.94, minSpeed = 0.02, startSpeed = 0.15 }) {
    this.#emit = emit;
    this.#timers = timers;
    this.#frameMs = frameMs;
    this.#friction = friction;
    this.#minSpeed = minSpeed;
    this.#startSpeed = startSpeed;
  }

  get running() {
    return this.#timer !== null;
  }

  /** @param {number} vx px/ms @param {number} vy px/ms */
  start(vx, vy) {
    this.stop();
    if (Math.hypot(vx, vy) < this.#startSpeed) return;
    this.#vx = vx;
    this.#vy = vy;
    this.#timer = this.#timers.setInterval(() => {
      this.#emit(this.#vx * this.#frameMs, this.#vy * this.#frameMs);
      this.#vx *= this.#friction;
      this.#vy *= this.#friction;
      if (Math.hypot(this.#vx, this.#vy) < this.#minSpeed) this.stop();
    }, this.#frameMs);
  }

  /** A new touch stops the glide. */
  stop() {
    if (this.#timer !== null) this.#timers.clearInterval(this.#timer);
    this.#timer = null;
  }
}
