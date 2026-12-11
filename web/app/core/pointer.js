// @ts-check
// Pointer maths and the glue from trackpad gestures to hub messages. The maths are the native apps' (TrackpadMath), so
// the same sensitivity feels the same on every client.

/** Pointer delta after the speed-dependent gain: slow movement is precise, fast movement goes far. */
/** @param {number} dx @param {number} dy @param {number} sensitivity @returns {[number, number]} */
export function pointerDelta(dx, dy, sensitivity) {
  const gain = sensitivity * (1 + Math.min(Math.hypot(dx, dy) / 20, 2));
  return [dx * gain, dy * gain];
}

/**
 * Wheel notches for a two-finger drag. The hub's convention: positive = content moves up. Natural scrolling: the page
 * follows the fingers.
 * @param {number} translation px
 * @param {boolean} natural
 * @param {number} speed
 * @param {number} [pxPerNotch]
 */
export function scrollNotches(translation, natural, speed, pxPerNotch = 24) {
  const notches = (translation / pxPerNotch) * speed;
  return natural ? -notches : notches;
}

/**
 * What the trackpad does with each gesture. `client` is the hub client (only its pointer methods are used).
 * @param {object} options
 * @param {{ movePointer: (dx: number, dy: number) => void, scrollPointer: (dx: number, dy: number) => void, button: (b: 'left' | 'right' | 'middle', a: 'down' | 'up' | 'click' | 'double') => void }} options.client
 * @param {{ sensitivity: number, scrollSpeed: number, natural: boolean, inertia: boolean }} options.prefs read at every event, so Settings take effect at once
 * @param {{ tap: (ms?: number) => void }} options.haptics
 * @param {{ start: (vx: number, vy: number) => void }} [options.inertia] where a scroll that ends fast carries on
 * @returns {import('./gestures.js').GestureOutput & { click: () => void, rightClick: () => void }}
 */
export function createPointerOutput({ client, prefs, haptics, inertia }) {
  /** @param {number} dy */
  const scrollY = (dy) => client.scrollPointer(0, scrollNotches(dy, prefs.natural, prefs.scrollSpeed));
  return {
    move(dx, dy) {
      const [x, y] = pointerDelta(dx, dy, prefs.sensitivity);
      client.movePointer(x, y);
    },
    scroll(_dx, dy) {
      scrollY(dy);
    },
    scrollEnd(vx, vy) {
      if (prefs.inertia && inertia) inertia.start(vx, vy);
    },
    tap() {
      haptics.tap();
      client.button('left', 'click');
    },
    twoFingerTap() {
      haptics.tap(20);
      client.button('right', 'click');
    },
    dragBegan() {
      haptics.tap(20);
      client.button('left', 'down');
    },
    dragEnded() {
      client.button('left', 'up');
    },
    click() {
      client.button('left', 'click');
    },
    rightClick() {
      client.button('right', 'click');
    },
  };
}
