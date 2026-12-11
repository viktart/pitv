// @ts-check
// The pairing flow as a state machine with no DOM: name → pair/start → code → pair/confirm (cookie session).
// Wrong codes keep the pairing and show the attempts left, an expired code offers a restart, and a lockout counts down.
// The token never reaches this code: the hub puts it in an HttpOnly cookie.

import { formatCountdown } from './view-model.js';

/** @typedef {'name' | 'starting' | 'code' | 'confirming' | 'expired' | 'locked' | 'failed' | 'done'} PairingStep */
/**
 * @typedef {object} PairingState
 * @property {PairingStep} step
 * @property {string} deviceName
 * @property {number} codeLength
 * @property {number | null} attemptsLeft after a wrong code
 * @property {string | null} message what to tell the user, if anything
 * @property {number} secondsLeft code validity (step `code`) or lockout (step `locked`)
 * @property {import('./protocol.js').PairConfirm | null} result set in step `done`
 */

const NAME_MAX = 64;

export class PairingFlow {
  #http;
  #timers;
  /** @type {PairingState} */
  #state;
  /** @type {string | null} */
  #pairingId = null;
  /** @type {any} */
  #timer = null;
  #deadline = 0;
  /** @type {Set<(state: PairingState) => void>} */
  #onChange = new Set();
  /** @type {Set<(secondsLeft: number) => void>} */
  #onTick = new Set();

  /**
   * @param {object} options
   * @param {{ pairStart: (p: { deviceName: string }) => Promise<import('./protocol.js').PairStart>, pairConfirm: (p: { pairingId: string, code: string }) => Promise<import('./protocol.js').PairConfirm> }} options.http
   * @param {import('./client.js').Timers} options.timers
   * @param {string} options.deviceName
   * @param {string | null} [options.notice] shown first, e.g. why the user is back here
   */
  constructor({ http, timers, deviceName, notice = null }) {
    this.#http = http;
    this.#timers = timers;
    this.#state = {
      step: 'name',
      deviceName,
      codeLength: 6,
      attemptsLeft: null,
      message: notice,
      secondsLeft: 0,
      result: null,
    };
  }

  get state() {
    return this.#state;
  }

  /** Called on every step or message change. Returns the unsubscribe function. @param {(state: PairingState) => void} fn */
  onChange(fn) {
    this.#onChange.add(fn);
    return () => void this.#onChange.delete(fn);
  }

  /** Called once a second while a countdown runs. @param {(secondsLeft: number) => void} fn */
  onTick(fn) {
    this.#onTick.add(fn);
    return () => void this.#onTick.delete(fn);
  }

  /** @param {Partial<PairingState>} patch */
  #set(patch) {
    this.#state = { ...this.#state, ...patch };
    for (const fn of [...this.#onChange]) fn(this.#state);
  }

  /** @param {string} name */
  setDeviceName(name) {
    this.#state = { ...this.#state, deviceName: name }; // typing must not re-render the form
  }

  /** Step 1: ask the hub to show a code on the TV. */
  async start() {
    if (this.#state.step !== 'name' && this.#state.step !== 'failed') return;
    const name = this.#state.deviceName.trim().slice(0, NAME_MAX);
    if (!name) {
      this.#set({ step: 'name', message: 'Give this device a name.' });
      return;
    }
    this.#set({ step: 'starting', deviceName: name, message: null, attemptsLeft: null });
    try {
      const started = await this.#http.pairStart({ deviceName: name });
      this.#pairingId = started.pairing_id;
      this.#countdown(
        started.expires_in,
        () => this.#set({ step: 'expired', message: 'The code expired.', secondsLeft: 0 }),
      );
      this.#set({ step: 'code', codeLength: started.code_length, message: null, attemptsLeft: null });
    } catch (error) {
      this.#fail(error);
    }
  }

  /** Step 2: the code typed from the TV. Anything but digits is ignored; a short code does nothing. @param {string} code */
  async submit(code) {
    if (this.#state.step !== 'code' || !this.#pairingId) return;
    const digits = code.replace(/\D/g, '');
    if (digits.length !== this.#state.codeLength) return;
    this.#set({ step: 'confirming', message: null });
    try {
      const result = await this.#http.pairConfirm({ pairingId: this.#pairingId, code: digits });
      this.#stopCountdown();
      this.#set({ step: 'done', result, message: null });
    } catch (error) {
      this.#fail(error);
    }
  }

  /** Back to the name step (after an expired code, a failure, or to change the name). */
  restart() {
    this.#stopCountdown();
    this.#pairingId = null;
    this.#set({ step: 'name', message: null, attemptsLeft: null, secondsLeft: 0 });
  }

  /** Stop timers; the flow is not used afterwards. */
  dispose() {
    this.#stopCountdown();
    this.#onChange.clear();
    this.#onTick.clear();
  }

  /** @param {unknown} error */
  #fail(error) {
    const code = /** @type {any} */ (error)?.code;
    const details = /** @type {any} */ (error)?.details ?? {};
    switch (code) {
      case 'invalid_code': {
        const left = typeof details.attempts_left === 'number' ? details.attempts_left : null;
        const text = left === null ? 'Wrong code.' : `Wrong code. ${left} ${left === 1 ? 'attempt' : 'attempts'} left.`;
        this.#set({ step: 'code', attemptsLeft: left, message: text });
        return;
      }
      case 'expired':
        this.#stopCountdown();
        this.#set({ step: 'expired', message: 'The code expired.', secondsLeft: 0 });
        return;
      case 'locked': {
        const seconds = typeof details.retry_after_s === 'number' ? details.retry_after_s : 60;
        this.#stopCountdown();
        this.#countdown(seconds, () => this.#set({ step: 'name', message: 'You can try again now.', secondsLeft: 0 }));
        this.#set({ step: 'locked', message: 'Too many wrong codes.', attemptsLeft: null });
        return;
      }
      case 'forbidden_source':
        this.#set({ step: 'failed', message: 'The hub refused this page. Open it from the address the TV shows.' });
        return;
      case 'network':
        this.#set({ step: 'failed', message: 'Cannot reach the hub. Check the Wi-Fi and try again.' });
        return;
      default:
        this.#set({ step: 'failed', message: String(/** @type {any} */ (error)?.message || 'Pairing failed.') });
    }
  }

  /** @param {number} seconds @param {() => void} onZero */
  #countdown(seconds, onZero) {
    this.#stopCountdown();
    this.#deadline = this.#timers.now() + seconds * 1000;
    this.#state = { ...this.#state, secondsLeft: seconds };
    this.#timer = this.#timers.setInterval(() => {
      const left = Math.max(0, Math.ceil((this.#deadline - this.#timers.now()) / 1000));
      this.#state = { ...this.#state, secondsLeft: left };
      if (left <= 0) {
        this.#stopCountdown();
        onZero();
        return;
      }
      for (const fn of [...this.#onTick]) fn(left);
    }, 1000);
  }

  #stopCountdown() {
    if (this.#timer !== null) this.#timers.clearInterval(this.#timer);
    this.#timer = null;
  }
}

/** "Code expires in 1:52" and friends, shared by the view and the tests. @param {PairingState} state */
export function countdownText(state) {
  if (state.step === 'locked') return `Try again in ${formatCountdown(state.secondsLeft)}.`;
  if (state.step === 'code' || state.step === 'confirming') {
    return `The code expires in ${formatCountdown(state.secondsLeft)}.`;
  }
  return '';
}
