// @ts-check
// The trackpad surface: draws the pad, turns Pointer Events into the gesture machine's input, and wires its output to
// the hub's pointer channel. `touch-action: none` keeps the page from scrolling, zooming or going back under a finger.

import { browserTimers } from '../core/client.js';
import { GestureMachine } from '../core/gestures.js';
import { ScrollInertia } from '../core/inertia.js';
import { createPointerOutput } from '../core/pointer.js';
import { h } from './dom.js';
import { bindPress } from './press.js';

/**
 * @param {object} options
 * @param {Parameters<typeof createPointerOutput>[0]['client']} options.client
 * @param {Parameters<typeof createPointerOutput>[0]['prefs']} options.prefs
 * @param {{ tap: (ms?: number) => void }} options.haptics
 * @param {import('../core/client.js').Timers} [options.timers]
 */
export function createTrackpad({ client, prefs, haptics, timers = browserTimers() }) {
  const inertia = new ScrollInertia({ emit: (dx, dy) => output.scroll(dx, dy), timers });
  const output = createPointerOutput({ client, prefs, haptics, inertia });
  const machine = new GestureMachine({ out: output });
  /** @type {Map<number, { x: number, y: number }>} */
  const pressed = new Map();
  /** @type {any} */
  let longPress = null;

  const pad = h(
    'div',
    {
      class: 'trackpad',
      role: 'application',
      tabindex: 0,
      'aria-label':
        'Trackpad. Drag to move the pointer, tap to click, two fingers to scroll, two-finger tap to right-click',
    },
    h('p', { class: 'dim' }, 'One finger moves · tap clicks'),
    h('p', { class: 'dim' }, 'Two fingers scroll · tap right-clicks'),
    h('p', { class: 'dim' }, 'Hold, then move to drag'),
  );

  function feed() {
    machine.touches(timers.now(), [...pressed.values()]);
    if (longPress !== null) timers.clearTimeout(longPress);
    longPress = null;
    const wait = machine.msUntilLongPress(timers.now());
    if (wait !== null) {
      longPress = timers.setTimeout(() => {
        longPress = null;
        machine.tick(timers.now());
      }, wait);
    }
  }

  pad.addEventListener('pointerdown', (event) => {
    try {
      pad.setPointerCapture(event.pointerId);
    } catch {
      // fine without capture
    }
    inertia.stop(); // touching the pad stops a glide
    pressed.set(event.pointerId, { x: event.clientX, y: event.clientY });
    feed();
  });
  pad.addEventListener('pointermove', (event) => {
    if (!pressed.has(event.pointerId)) return;
    pressed.set(event.pointerId, { x: event.clientX, y: event.clientY });
    feed();
  });
  /** @param {PointerEvent} event */
  const lift = (event) => {
    if (pressed.delete(event.pointerId)) feed();
  };
  pad.addEventListener('pointerup', lift);
  pad.addEventListener('pointercancel', () => {
    pressed.clear();
    if (longPress !== null) timers.clearTimeout(longPress);
    longPress = null;
    machine.cancel(); // never a click, and an open drag is released
  });
  for (const type of ['contextmenu', 'gesturestart']) pad.addEventListener(type, (event) => event.preventDefault());

  /** @param {string} text @param {string} name @param {() => void} fire @param {string} [cls] @param {boolean} [repeat] */
  const button = (text, name, fire, cls = '', repeat = false) => {
    const b = h('button', { class: `btn ${cls}`.trim(), type: 'button', 'aria-label': name }, text);
    bindPress(b, { fire, haptics, repeat, timers });
    return b;
  };
  const buttons = h(
    'div',
    { class: 'row pointer-buttons', role: 'group', 'aria-label': 'Click and scroll buttons' },
    button('Click', 'Click', () => output.click(), 'wide'),
    button('Right click', 'Right click', () => output.rightClick(), 'wide'),
    button('↑', 'Scroll up', () => client.scrollPointer(0, -1), '', true),
    button('↓', 'Scroll down', () => client.scrollPointer(0, 1), '', true),
  );

  return {
    element: h('div', { class: 'trackpad-wrap' }, pad, buttons),
    /** Stop everything in flight: the surface is being hidden or the page is going away. */
    cancel() {
      pressed.clear();
      if (longPress !== null) timers.clearTimeout(longPress);
      longPress = null;
      machine.cancel();
      inertia.stop();
    },
  };
}
