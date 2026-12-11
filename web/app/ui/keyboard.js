// @ts-check
// The keyboard sheet. The phone keyboard opens through a real text field (hidden browsers cannot raise it any other way).
//   Live:    every change of the field is sent as it happens (Backspaces, then text), so the TV mirrors what you type.
//   Compose: type here, with autocorrect and predictions on, then tap Send.
// The special keys row (Esc, Tab, arrows, Ctrl+L, …) never takes focus away from the field, so the keyboard stays open.

import { browserTimers } from '../core/client.js';
import { SPECIAL_KEYS } from '../core/special-keys.js';
import { graphemes, liveEdit, TypingQueue } from '../core/typing.js';
import { h } from './dom.js';
import { bindPress } from './press.js';

/**
 * @param {object} options
 * @param {ReturnType<typeof import('../core/remote.js').createRemote>} options.remote
 * @param {{ keyboardMode: 'live' | 'compose' }} options.prefs
 * @param {{ tap: () => void }} options.haptics
 * @param {import('../core/client.js').Timers} [options.timers]
 * @returns {import('./shell.js').Sheet}
 */
export function createKeyboardSheet({ remote, prefs, haptics, timers = browserTimers() }) {
  return {
    title: 'Keyboard',
    render(body, context) {
      const queue = new TypingQueue({
        remote,
        sleep: (ms) => new Promise((resolve) => timers.setTimeout(resolve, ms)),
      });
      let mirror = ''; // what the TV's field holds, as far as we know

      const mode = h('div', { class: 'segmented', role: 'group', 'aria-label': 'Keyboard mode' });
      const modes = /** @type {Array<['live' | 'compose', string]>} */ ([
        ['live', 'Live'],
        ['compose', 'Compose'],
      ]).map(([id, label]) =>
        h('button', { class: 'btn seg', type: 'button', 'data-mode': id, onClick: () => select(id) }, label)
      );
      mode.append(...modes);

      const live = h('input', {
        id: 'kb-live',
        class: 'field',
        type: 'text',
        autocapitalize: 'off',
        autocorrect: 'off',
        spellcheck: 'false',
        autocomplete: 'off',
        enterkeyhint: 'enter',
        'aria-label': 'Type here: it appears on the TV as you type',
      });
      const compose = h('textarea', {
        id: 'kb-compose',
        class: 'field',
        rows: 3,
        autocomplete: 'off',
        enterkeyhint: 'enter',
        'aria-label': 'Write here, then tap Send',
      });
      const send = h('button', { class: 'btn primary', type: 'button' }, 'Send');
      bindPress(send, { fire: () => sendCompose(), haptics, keepFocus: true, timers });
      const hint = h('p', { class: 'dim' });
      const composeRow = h('div', { class: 'stack' }, compose, send);

      function resetLive() {
        live.value = '';
        mirror = '';
      }

      function sendCompose() {
        const text = compose.value;
        if (text === '') return;
        void queue.push({ backspaces: 0, text });
        compose.value = '';
        compose.focus();
      }

      live.addEventListener('input', () => {
        void queue.push(liveEdit(mirror, live.value));
        mirror = live.value;
      });
      live.addEventListener('keydown', (event) => {
        if (event.isComposing) return;
        if (event.key === 'Enter') {
          event.preventDefault();
          void remote.key('enter');
          resetLive(); // a new line on the TV: the next text starts fresh
        } else if (event.key === 'Backspace' && live.value === '') {
          void remote.key('backspace'); // nothing here to delete, but the TV may have something
        }
      });

      /** @param {'live' | 'compose'} id */
      function select(id) {
        prefs.keyboardMode = id;
        resetLive();
        live.hidden = id !== 'live';
        composeRow.hidden = id !== 'compose';
        modes.forEach((b, i) => b.setAttribute('aria-pressed', String(i === (id === 'live' ? 0 : 1))));
        hint.textContent = id === 'live'
          ? 'Whatever you type appears on the TV straight away.'
          : 'Write it here, then tap Send. Autocorrect works here.';
        (id === 'live' ? live : compose).focus();
      }

      const keys = SPECIAL_KEYS.map((k) => {
        const button = h('button', { class: 'btn key', type: 'button', 'aria-label': k.name }, k.label);
        bindPress(button, {
          fire: () => pressSpecial(k),
          haptics,
          keepFocus: true,
          repeat: k.key === 'backspace' || k.key === 'left' || k.key === 'right' || k.key === 'up' || k.key === 'down',
          timers,
        });
        return button;
      });

      /** @param {import('../core/special-keys.js').SpecialKey} k */
      function pressSpecial(k) {
        if (k.key === 'backspace' && !live.hidden && live.value !== '') {
          // delete from the field so what is on screen and on the TV stay the same
          live.value = graphemes(live.value).slice(0, -1).join('');
          live.dispatchEvent(new Event('input'));
          return;
        }
        if (k.combo) void remote.combo(k.combo);
        else if (k.key) void remote.key(k.key);
        if (k.key === 'enter' || k.key === 'tab') resetLive();
      }

      body.append(
        mode,
        live,
        composeRow,
        hint,
        h('div', { class: 'keys', role: 'group', 'aria-label': 'Special keys' }, ...keys),
      );
      context.afterOpen(() => select(prefs.keyboardMode)); // focus the field once the sheet is on screen, still inside the tap
      return () => {
        void queue.idle();
      };
    },
  };
}
