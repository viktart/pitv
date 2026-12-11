import { chunks, graphemes, liveEdit, TypingQueue } from '../app/core/typing.js';
import { SPECIAL_KEYS } from '../app/core/special-keys.js';
import { assert, assertEquals, tick } from './helpers.js';

Deno.test('typing adds only the new text, deleting backs over only what went', () => {
  assertEquals(liveEdit('', 'abc'), { backspaces: 0, text: 'abc' });
  assertEquals(liveEdit('abc', 'abcd'), { backspaces: 0, text: 'd' });
  assertEquals(liveEdit('abcd', 'abc'), { backspaces: 1, text: '' });
  assertEquals(liveEdit('abc', 'abc'), { backspaces: 0, text: '' });
  assertEquals(liveEdit('abc', ''), { backspaces: 3, text: '' });
});

Deno.test('autocorrect and predictions become backspaces plus the replacement', () => {
  assertEquals(liveEdit('teh', 'the'), { backspaces: 2, text: 'he' });
  assertEquals(liveEdit('gonna', 'going to'), { backspaces: 3, text: 'ing to' });
});

Deno.test('an edit in the middle still ends up right: the TV caret is at the end', () => {
  assertEquals(liveEdit('hello world', 'hello brave world'), { backspaces: 5, text: 'brave world' });
});

Deno.test('Polish letters, emoji, skin tones, ZWJ families and flags count as one character each', () => {
  assertEquals(liveEdit('', 'zażółć gęślą jaźń'), { backspaces: 0, text: 'zażółć gęślą jaźń' });
  assertEquals(liveEdit('ż', ''), { backspaces: 1, text: '' }, 'a letter plus a combining dot');
  assertEquals(liveEdit('a👍🏽', 'a'), { backspaces: 1, text: '' }, 'an emoji with a skin tone');
  assertEquals(liveEdit('a👨‍👩‍👧', 'a'), { backspaces: 1, text: '' }, 'a ZWJ family');
  assertEquals(liveEdit('🇵🇱', ''), { backspaces: 1, text: '' }, 'a flag is two code points');
  assertEquals(graphemes('😀a😀').length, 3);
});

Deno.test('long text is split under the hub limit without cutting a character in half', () => {
  const parts = chunks('a'.repeat(1200));
  assertEquals(parts.map((p) => p.length), [500, 500, 200]);
  assertEquals(chunks('👍🏽👍🏽👍🏽', 2), ['👍🏽👍🏽', '👍🏽']);
  assertEquals(chunks(''), []);
  assert(chunks('x'.repeat(5000)).every((p) => new TextEncoder().encode(p).length <= 4096));
});

/** A remote whose calls finish when the test says so, to check ordering. */
function slowRemote() {
  const log = [];
  const waiting = [];
  const make = (kind) => (arg) => {
    log.push([kind, arg]);
    return new Promise((resolve) => waiting.push(resolve));
  };
  return { log, release: () => waiting.shift()?.(), remote: { key: make('key'), text: make('text') } };
}

Deno.test('edits run strictly in order and each step waits for the previous ack', async () => {
  const { log, release, remote } = slowRemote();
  const sleeps = [];
  const queue = new TypingQueue({ remote, sleep: (ms) => (sleeps.push(ms), Promise.resolve()) });
  queue.push({ backspaces: 2, text: 'ab' });
  queue.push({ backspaces: 0, text: 'c' });
  assertEquals(queue.pending, 2);
  await tick();
  assertEquals(log, [['key', 'backspace']], 'the first Backspace is out; nothing else waits behind it');
  release();
  await tick();
  assertEquals(log.length, 2);
  release();
  await tick();
  assertEquals(log.at(-1), ['text', 'ab']);
  release();
  await tick();
  assertEquals(log.at(-1), ['text', 'c'], 'the next edit starts only after the first finished');
  release();
  await queue.idle();
  assertEquals([queue.pending, sleeps], [0, []]);
});

Deno.test('many Backspaces are paced under the hub rate limit, a few are not', async () => {
  const sleeps = [];
  const fast = { key: () => Promise.resolve(), text: () => Promise.resolve() };
  const queue = new TypingQueue({ remote: fast, sleep: (ms) => (sleeps.push(ms), Promise.resolve()) });
  await queue.push({ backspaces: 5, text: '' });
  assertEquals(sleeps, []);
  await queue.push({ backspaces: 8, text: '' });
  assertEquals(sleeps, Array(7).fill(22), 'a pause between Backspaces, none after the last');
});

Deno.test('long text goes out as several text commands, and an empty edit sends nothing', async () => {
  const sent = [];
  const remote = {
    key: (k) => (sent.push(['key', k]), Promise.resolve()),
    text: (t) => (sent.push(['text', t.length]), Promise.resolve()),
  };
  const queue = new TypingQueue({ remote, sleep: () => Promise.resolve() });
  await queue.push({ backspaces: 1, text: 'x'.repeat(1100) });
  assertEquals(sent, [['key', 'backspace'], ['text', 500], ['text', 500], ['text', 100]]);
  sent.length = 0;
  await queue.push({ backspaces: 0, text: '' });
  assertEquals(sent, []);
});

Deno.test('a failing step does not wedge the queue', async () => {
  const sent = [];
  let fail = true;
  const remote = {
    key: () => Promise.resolve(),
    text: (t) => (fail ? ((fail = false), Promise.reject(new Error('offline'))) : (sent.push(t), Promise.resolve())),
  };
  const queue = new TypingQueue({ remote, sleep: () => Promise.resolve() });
  await queue.push({ backspaces: 0, text: 'lost' }); // resolves: the failure is not the caller's problem
  await queue.push({ backspaces: 0, text: 'kept' });
  assertEquals([sent, queue.pending], [['kept'], 0]);
});

Deno.test('the special keys row matches the native apps', () => {
  assertEquals(SPECIAL_KEYS.map((k) => k.label), [
    'Esc',
    'Tab',
    'Enter',
    '⌫',
    '←',
    '→',
    '↑',
    '↓',
    'F11',
    'Ctrl+L',
    'Ctrl+T',
    'Ctrl+W',
    'Alt+←',
  ]);
  assertEquals(SPECIAL_KEYS.filter((k) => k.key).map((k) => k.key), [
    'esc',
    'tab',
    'enter',
    'backspace',
    'left',
    'right',
    'up',
    'down',
    'f11',
  ]);
  assertEquals(SPECIAL_KEYS.filter((k) => k.combo).map((k) => k.combo), ['ctrl+l', 'ctrl+t', 'ctrl+w', 'alt+left']);
  assert(SPECIAL_KEYS.every((k) => k.name && (k.key || k.combo) && !(k.key && k.combo)));
});
