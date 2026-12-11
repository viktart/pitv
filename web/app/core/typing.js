// @ts-check
// Live typing: turn each change of a text field into what the TV must do to match it (Backspaces, then text), strictly
// in order. Counts graphemes, which is what one Backspace removes on the Pi (emoji with a skin tone are one).

const SEGMENTER = typeof Intl !== 'undefined' && 'Segmenter' in Intl
  ? new Intl.Segmenter(undefined, { granularity: 'grapheme' })
  : null;

/** @param {string} text @returns {string[]} */
export function graphemes(text) {
  return SEGMENTER ? Array.from(SEGMENTER.segment(text), (s) => s.segment) : Array.from(text);
}

/**
 * The edit that turns `oldText` into `newText` at the end of the TV's field: Backspace over everything after the common
 * prefix, then type the rest. Editing in the middle still ends up right, because the TV's caret is always at the end.
 * @param {string} oldText @param {string} newText
 * @returns {{ backspaces: number, text: string }}
 */
export function liveEdit(oldText, newText) {
  const a = graphemes(oldText);
  const b = graphemes(newText);
  let common = 0;
  while (common < a.length && common < b.length && a[common] === b[common]) common++;
  return { backspaces: a.length - common, text: b.slice(common).join('') };
}

/** The hub takes at most 4096 bytes per `text` command; stay well under it. @param {string} text @param {number} [size] graphemes */
export function chunks(text, size = 500) {
  const g = graphemes(text);
  /** @type {string[]} */
  const out = [];
  for (let i = 0; i < g.length; i += size) out.push(g.slice(i, i + size).join(''));
  return out;
}

/** Runs edits one after another: each step waits for the previous ack, and many Backspaces are paced under the hub's 50 commands/s. */
export class TypingQueue {
  #remote;
  #sleep;
  #tail = Promise.resolve();
  #pending = 0;

  /**
   * @param {object} options
   * @param {{ key: (name: string) => Promise<unknown>, text: (text: string) => Promise<unknown> }} options.remote
   * @param {(ms: number) => Promise<void>} options.sleep
   */
  constructor({ remote, sleep }) {
    this.#remote = remote;
    this.#sleep = sleep;
  }

  /** Edits waiting or running. */
  get pending() {
    return this.#pending;
  }

  /** Resolves when everything queued so far has been sent. */
  idle() {
    return this.#tail;
  }

  /** @param {{ backspaces: number, text: string }} edit */
  push(edit) {
    if (edit.backspaces === 0 && edit.text === '') return this.#tail;
    this.#pending++;
    this.#tail = this.#tail.then(async () => {
      try {
        for (let i = 0; i < edit.backspaces; i++) {
          await this.#remote.key('backspace');
          if (edit.backspaces > 5 && i < edit.backspaces - 1) await this.#sleep(22);
        }
        for (const part of chunks(edit.text)) await this.#remote.text(part);
      } catch {
        // a step failed (the connection dropped): the remote already told the user; the queue must keep going
      } finally {
        this.#pending--;
      }
    });
    return this.#tail;
  }
}
