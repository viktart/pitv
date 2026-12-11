// @ts-check
// Hardware-keyboard shortcuts for the remote (tablet or laptop): arrows and Enter drive the D-pad, Escape or Backspace
// is Back, Space is Play/Pause. Nothing fires while typing in a field, while a sheet is open, or with a modifier held.

/** @typedef {{ cmd: 'key', key: 'up' | 'down' | 'left' | 'right' | 'ok' | 'back' } | { cmd: 'playPause' }} KeyAction */

const ARROWS = /** @type {const} */ ({ ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right' });

/**
 * @param {{ key: string, ctrlKey?: boolean, metaKey?: boolean, altKey?: boolean, isComposing?: boolean, defaultPrevented?: boolean, repeat?: boolean }} event
 * @param {{ tag: string, type?: string, editable?: boolean }} target the focused element
 * @param {boolean} modalOpen a sheet is open
 * @returns {KeyAction | null}
 */
export function keyboardAction(event, target, modalOpen) {
  if (modalOpen || event.defaultPrevented || event.isComposing) return null;
  if (event.ctrlKey || event.metaKey || event.altKey) return null;
  const tag = target.tag.toLowerCase();
  const textual = target.editable === true || tag === 'textarea' || tag === 'select' ||
    (tag === 'input' && !['button', 'checkbox', 'radio'].includes(target.type ?? 'text'));
  if (textual) return null;

  if (Object.hasOwn(ARROWS, event.key)) {
    return { cmd: 'key', key: ARROWS[/** @type {keyof typeof ARROWS} */ (event.key)] };
  }
  if (event.repeat) return null; // holding Enter, Space or Escape must not fire again and again
  // a focused button, link or checkbox has its own Enter/Space meaning
  const activates = tag === 'button' || tag === 'a' || tag === 'input' || tag === 'summary';
  switch (event.key) {
    case 'Enter':
      return activates ? null : { cmd: 'key', key: 'ok' };
    case ' ':
    case 'Spacebar':
      return activates ? null : { cmd: 'playPause' };
    case 'Escape':
    case 'Backspace':
      return { cmd: 'key', key: 'back' };
    default:
      return null;
  }
}
