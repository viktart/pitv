// @ts-check
// The keys a phone keyboard does not have, as on the native apps (E10-S04, FR-INPUT-04).

/** @typedef {{ label: string, name: string, key?: string, combo?: string }} SpecialKey */

/** @type {ReadonlyArray<SpecialKey>} */
export const SPECIAL_KEYS = Object.freeze([
  { label: 'Esc', name: 'Escape', key: 'esc' },
  { label: 'Tab', name: 'Tab', key: 'tab' },
  { label: 'Enter', name: 'Enter', key: 'enter' },
  { label: '⌫', name: 'Backspace', key: 'backspace' },
  { label: '←', name: 'Left', key: 'left' },
  { label: '→', name: 'Right', key: 'right' },
  { label: '↑', name: 'Up', key: 'up' },
  { label: '↓', name: 'Down', key: 'down' },
  { label: 'F11', name: 'F11', key: 'f11' },
  { label: 'Ctrl+L', name: 'Control L', combo: 'ctrl+l' },
  { label: 'Ctrl+T', name: 'Control T', combo: 'ctrl+t' },
  { label: 'Ctrl+W', name: 'Control W', combo: 'ctrl+w' },
  { label: 'Alt+←', name: 'Alt Left', combo: 'alt+left' },
]);
