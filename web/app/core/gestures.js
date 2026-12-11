// @ts-check
// Trackpad gestures from raw touches (FR-INPUT-03), the same machine as the native apps' TrackpadGestureMachine:
// one finger moves, a quick tap clicks, two fingers scroll, a quick two-finger tap right-clicks, press-and-hold then
// move drags. Feed it every pressed position on each pointer event (an empty list when all fingers are up) and call
// `tick()` when `msUntilLongPress()` has elapsed. Distances are CSS pixels.

/** @typedef {{ x: number, y: number }} Point */
/**
 * @typedef {object} GestureOutput
 * @property {(dx: number, dy: number) => void} move one finger
 * @property {(dx: number, dy: number) => void} scroll two fingers
 * @property {(vx: number, vy: number) => void} scrollEnd two fingers lifted: velocity in px/ms over the last 100 ms
 * @property {() => void} tap
 * @property {() => void} twoFingerTap
 * @property {() => void} dragBegan
 * @property {() => void} dragEnded
 */

/** How far back the lift-off velocity looks. */
const VELOCITY_WINDOW_MS = 100;

export class GestureMachine {
  #out;
  #touchSlop;
  #longPressMs;
  #twoFingerTapMs;
  /** @type {'idle' | 'pending' | 'move' | 'scroll' | 'drag'} */
  #mode = 'idle';
  #startMs = 0;
  #maxPointers = 0;
  #lastCount = 0;
  /** @type {Point | null} */
  #last = null;
  #pendingX = 0;
  #pendingY = 0;
  /** @type {Array<{ t: number, dx: number, dy: number }>} */
  #scrollSamples = [];

  /**
   * @param {object} options
   * @param {GestureOutput} options.out
   * @param {number} [options.touchSlop] how far a finger may wander before it counts as movement
   * @param {number} [options.longPressMs]
   * @param {number} [options.twoFingerTapMs]
   */
  constructor({ out, touchSlop = 8, longPressMs = 350, twoFingerTapMs = 400 }) {
    this.#out = out;
    this.#touchSlop = touchSlop;
    this.#longPressMs = longPressMs;
    this.#twoFingerTapMs = twoFingerTapMs;
  }

  get mode() {
    return this.#mode;
  }

  /** @param {number} timeMs @param {Point[]} points every finger that is down now */
  touches(timeMs, points) {
    if (points.length === 0) {
      this.#finish(timeMs);
      return;
    }
    if (this.#mode === 'idle') {
      this.#mode = 'pending';
      this.#startMs = timeMs;
      this.#maxPointers = 0;
      this.#lastCount = 0;
      this.#last = null;
      this.#pendingX = this.#pendingY = 0;
      this.#scrollSamples = [];
    }
    this.#maxPointers = Math.max(this.#maxPointers, points.length);
    const centroid = {
      x: points.reduce((sum, p) => sum + p.x, 0) / points.length,
      y: points.reduce((sum, p) => sum + p.y, 0) / points.length,
    };
    const previous = this.#last;
    this.#last = centroid;
    // A finger landed or lifted: re-anchor so the centroid jump is not read as movement.
    if (points.length !== this.#lastCount || previous === null) {
      this.#lastCount = points.length;
      return;
    }
    const dx = centroid.x - previous.x;
    const dy = centroid.y - previous.y;
    switch (this.#mode) {
      case 'pending':
        this.#pendingX += dx;
        this.#pendingY += dy;
        if (Math.hypot(this.#pendingX, this.#pendingY) > this.#touchSlop) {
          this.#mode = this.#maxPointers >= 2 ? 'scroll' : 'move';
          if (this.#mode === 'scroll') this.#scroll(timeMs, this.#pendingX, this.#pendingY);
          else this.#out.move(this.#pendingX, this.#pendingY);
        }
        break;
      case 'move':
        if (points.length >= 2) {
          this.#mode = 'scroll';
          this.#scroll(timeMs, dx, dy);
        } else {
          this.#out.move(dx, dy);
        }
        break;
      case 'scroll':
        this.#scroll(timeMs, dx, dy);
        break;
      case 'drag':
        this.#out.move(dx, dy);
        break;
    }
  }

  /** @param {number} timeMs @param {number} dx @param {number} dy */
  #scroll(timeMs, dx, dy) {
    this.#scrollSamples.push({ t: timeMs, dx, dy });
    this.#out.scroll(dx, dy);
  }

  /** Milliseconds until a held single finger becomes a drag, or null when no long press is possible. @param {number} nowMs */
  msUntilLongPress(nowMs) {
    return this.#mode === 'pending' && this.#maxPointers === 1 && this.#lastCount === 1
      ? Math.max(0, this.#longPressMs - (nowMs - this.#startMs))
      : null;
  }

  /** Call when `msUntilLongPress()` has elapsed. @param {number} nowMs */
  tick(nowMs) {
    if (
      this.#mode === 'pending' && this.#maxPointers === 1 && this.#lastCount === 1 &&
      nowMs - this.#startMs >= this.#longPressMs
    ) {
      this.#mode = 'drag';
      this.#out.dragBegan();
    }
  }

  /** The gesture was taken away (pointercancel, the surface was hidden): end a drag cleanly, never click. */
  cancel() {
    if (this.#mode === 'drag') this.#out.dragEnded();
    this.#reset();
  }

  /** @param {number} timeMs */
  #finish(timeMs) {
    switch (this.#mode) {
      case 'pending':
        if (this.#maxPointers === 1) this.#out.tap();
        else if (timeMs - this.#startMs <= this.#twoFingerTapMs) this.#out.twoFingerTap();
        break;
      case 'drag':
        this.#out.dragEnded();
        break;
      case 'scroll': {
        const recent = this.#scrollSamples.filter((s) => timeMs - s.t <= VELOCITY_WINDOW_MS);
        this.#out.scrollEnd(
          recent.reduce((sum, s) => sum + s.dx, 0) / VELOCITY_WINDOW_MS,
          recent.reduce((sum, s) => sum + s.dy, 0) / VELOCITY_WINDOW_MS,
        );
        break;
      }
    }
    this.#reset();
  }

  #reset() {
    this.#mode = 'idle';
    this.#last = null;
    this.#lastCount = 0;
    this.#scrollSamples = [];
  }
}
