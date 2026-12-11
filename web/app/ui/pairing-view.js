// @ts-check
// The pairing screen: draws a PairingFlow. Typing never rebuilds the form, only step changes do, and the countdown
// only rewrites its own text.

import { countdownText } from '../core/pairing.js';
import { h } from './dom.js';

/**
 * @param {{ hubName: string, flow: import('../core/pairing.js').PairingFlow }} options
 * @returns {{ element: HTMLElement, dispose: () => void }}
 */
export function createPairingView({ hubName, flow }) {
  const message = h('p', { class: 'message', role: 'status' });
  const body = h('div', { class: 'pairing-body' });
  const element = h('section', { class: 'screen pairing' }, h('h1', {}, `Pair with ${hubName}`), message, body);

  /** @type {'name' | 'code' | string | null} */
  let kind = null;
  /** @type {HTMLInputElement | null} */
  let codeInput = null;
  /** @type {HTMLButtonElement | null} */
  let pairButton = null;
  /** @type {HTMLElement | null} */
  let countdown = null;

  /** @param {import('../core/pairing.js').PairingState} state */
  function buildName(state) {
    const input = h('input', {
      id: 'device-name',
      class: 'field',
      type: 'text',
      value: state.deviceName,
      maxlength: 64,
      autocomplete: 'off',
      onInput: () => flow.setDeviceName(input.value),
    });
    const go = h('button', { class: 'btn primary', type: 'submit' }, 'Show the code on the TV');
    body.replaceChildren(
      h(
        'form',
        {
          class: 'stack',
          onSubmit: (/** @type {Event} */ e) => {
            e.preventDefault();
            flow.setDeviceName(input.value);
            void flow.start();
          },
        },
        h('label', { for: 'device-name' }, "This device's name"),
        input,
        go,
        h('p', { class: 'dim' }, 'The TV will show a 6-digit code. Type it on the next screen.'),
      ),
    );
    countdown = null;
  }

  /** @param {import('../core/pairing.js').PairingState} state */
  function buildCode(state) {
    const input = h('input', {
      id: 'pair-code',
      class: 'field code-input',
      type: 'text',
      inputmode: 'numeric',
      pattern: '[0-9]*',
      autocomplete: 'one-time-code',
      'aria-label': `${state.codeLength}-digit code from the TV`,
      onInput: () => {
        // digits only, cut to the code length here (not with maxlength, which would drop digits from a pasted "482 913")
        input.value = input.value.replace(/\D/g, '').slice(0, flow.state.codeLength);
        sync(flow.state);
        if (input.value.length === flow.state.codeLength) void flow.submit(input.value);
      },
    });
    const go = h('button', { class: 'btn primary', type: 'submit' }, 'Pair');
    countdown = h('p', { class: 'dim', 'data-role': 'countdown' });
    codeInput = input;
    pairButton = go;
    body.replaceChildren(
      h(
        'form',
        {
          class: 'stack',
          onSubmit: (/** @type {Event} */ e) => {
            e.preventDefault();
            void flow.submit(input.value);
          },
        },
        h('label', { for: 'pair-code' }, `Enter the ${state.codeLength}-digit code shown on the TV`),
        input,
        go,
        countdown,
        h('button', { class: 'btn link', type: 'button', onClick: () => flow.restart() }, 'Start over'),
      ),
    );
    input.focus();
  }

  /** @param {import('../core/pairing.js').PairingState} state */
  function buildSimple(state) {
    const again = h(
      'button',
      { class: 'btn primary', type: 'button', onClick: () => flow.restart() },
      state.step === 'expired' ? 'Start again' : 'Try again',
    );
    body.replaceChildren(state.step === 'locked' ? h('p', { class: 'dim', 'data-role': 'countdown' }) : again);
    countdown = state.step === 'locked' ? /** @type {HTMLElement} */ (body.firstElementChild) : null;
  }

  /** Update what changes without a rebuild. @param {import('../core/pairing.js').PairingState} state */
  function sync(state) {
    message.textContent = state.message ?? '';
    message.classList.toggle('bad', state.step === 'failed' || state.attemptsLeft !== null);
    if (countdown) countdown.textContent = countdownText(state);
    if (kind === 'name') {
      const go = body.querySelector('button[type=submit]');
      if (go instanceof HTMLButtonElement) go.disabled = state.step === 'starting';
    }
    if (kind === 'code' && codeInput && pairButton) {
      const busy = state.step === 'confirming';
      codeInput.disabled = busy;
      pairButton.disabled = busy || codeInput.value.length !== state.codeLength;
    }
  }

  /** @param {import('../core/pairing.js').PairingState} state */
  function render(state) {
    const next = state.step === 'name' || state.step === 'starting'
      ? 'name'
      : state.step === 'code' || state.step === 'confirming'
      ? 'code'
      : state.step;
    const wasConfirming = kind === 'code' && codeInput?.disabled;
    if (next !== kind) {
      kind = next;
      if (next === 'name') buildName(state);
      else if (next === 'code') buildCode(state);
      else buildSimple(state);
    } else if (next === 'code' && state.step === 'code' && wasConfirming && codeInput) {
      codeInput.value = ''; // a wrong code: clear it and let the user type again
      sync(state);
      codeInput.focus();
      return;
    }
    sync(state);
  }

  const offChange = flow.onChange(render);
  const offTick = flow.onTick(() => sync(flow.state));
  render(flow.state);
  return {
    element,
    dispose() {
      offChange();
      offTick();
    },
  };
}
