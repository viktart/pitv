// @ts-check
// A press that fires on pointer-down (no 300 ms wait, the lowest latency a browser can offer), repeats while held when
// asked to, and still works from the keyboard (Enter or Space on a focused button arrives as a click with no pointer).

import { browserTimers } from '../core/client.js';
import { HoldRepeater } from '../core/repeat.js';

/**
 * @param {HTMLElement} button
 * @param {object} options
 * @param {() => void} options.fire what the press does
 * @param {{ tap: () => void }} options.haptics
 * @param {boolean} [options.repeat] keep firing while held (arrows, volume)
 * @param {boolean} [options.keepFocus] do not take focus from a text field (the keyboard's special keys: the phone keyboard must stay open)
 * @param {import('../core/client.js').Timers} [options.timers]
 */
export function bindPress(button, { fire, haptics, repeat = false, keepFocus = false, timers = browserTimers() }) {
  const repeater = repeat ? new HoldRepeater({ fire, timers }) : null;
  const release = () => repeater?.release();
  if (keepFocus) {
    // a press on a button normally moves focus to it, which closes the phone keyboard
    button.addEventListener('pointerdown', (event) => event.preventDefault());
    button.addEventListener('mousedown', (event) => event.preventDefault());
  }
  button.addEventListener('pointerdown', (event) => {
    if (
      (button instanceof HTMLButtonElement && button.disabled) || (event.pointerType === 'mouse' && event.button !== 0)
    ) return;
    try {
      button.setPointerCapture(event.pointerId);
    } catch {
      // not every element or browser can capture; the press still works
    }
    haptics.tap();
    if (repeater) repeater.press();
    else fire();
  });
  for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) button.addEventListener(type, release);
  button.addEventListener('click', (event) => {
    if (event.detail !== 0) return; // a pointer press already fired on pointer-down
    haptics.tap();
    fire();
  });
  button.addEventListener('contextmenu', (event) => event.preventDefault()); // no callout menu on a long press
}
