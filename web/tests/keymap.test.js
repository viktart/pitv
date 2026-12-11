import { keyboardAction } from '../app/core/keymap.js';
import { assertEquals } from './helpers.js';

const body = { tag: 'BODY' };
const press = (key, extra = {}, target = body, modal = false) => keyboardAction({ key, ...extra }, target, modal);

Deno.test('arrows and Enter drive the D-pad', () => {
  assertEquals(press('ArrowUp'), { cmd: 'key', key: 'up' });
  assertEquals(press('ArrowDown'), { cmd: 'key', key: 'down' });
  assertEquals(press('ArrowLeft'), { cmd: 'key', key: 'left' });
  assertEquals(press('ArrowRight'), { cmd: 'key', key: 'right' });
  assertEquals(press('Enter'), { cmd: 'key', key: 'ok' });
});

Deno.test('Escape and Backspace are Back, Space is Play/Pause', () => {
  assertEquals(press('Escape'), { cmd: 'key', key: 'back' });
  assertEquals(press('Backspace'), { cmd: 'key', key: 'back' });
  assertEquals(press(' '), { cmd: 'playPause' });
});

Deno.test('nothing fires while typing in a field', () => {
  for (
    const target of [{ tag: 'INPUT', type: 'text' }, { tag: 'INPUT', type: 'search' }, { tag: 'TEXTAREA' }, {
      tag: 'SELECT',
    }, { tag: 'DIV', editable: true }]
  ) {
    for (const key of ['ArrowLeft', 'Enter', ' ', 'Escape', 'Backspace']) {
      assertEquals(press(key, {}, target), null, `${target.tag} ${key}`);
    }
  }
});

Deno.test('a focused button keeps Enter and Space for itself, but arrows still move the TV', () => {
  const button = { tag: 'BUTTON' };
  assertEquals(press('Enter', {}, button), null);
  assertEquals(press(' ', {}, button), null);
  assertEquals(press('ArrowLeft', {}, button), { cmd: 'key', key: 'left' });
  assertEquals(press('Escape', {}, button), { cmd: 'key', key: 'back' });
  assertEquals(press(' ', {}, { tag: 'INPUT', type: 'checkbox' }), null);
});

Deno.test('modifiers, composition, open sheets and handled events are left alone', () => {
  assertEquals(press('ArrowUp', { ctrlKey: true }), null);
  assertEquals(press('ArrowUp', { metaKey: true }), null);
  assertEquals(press('Backspace', { altKey: true }), null);
  assertEquals(press('Enter', { isComposing: true }), null);
  assertEquals(press('Enter', { defaultPrevented: true }), null);
  assertEquals(press('Enter', {}, body, true), null);
  assertEquals(press('Escape', {}, body, true), null);
});

Deno.test('holding an arrow repeats, holding Enter, Space or Escape does not', () => {
  assertEquals(press('ArrowRight', { repeat: true }), { cmd: 'key', key: 'right' });
  for (const key of ['Enter', ' ', 'Escape', 'Backspace']) assertEquals(press(key, { repeat: true }), null, key);
});

Deno.test('other keys are ignored', () => {
  for (const key of ['a', 'Tab', 'Shift', 'F5', '1']) assertEquals(press(key), null, key);
});
