import { HubError } from '../app/core/http.js';
import { countdownText, PairingFlow } from '../app/core/pairing.js';
import { assert, assertEquals, FakeTimers } from './helpers.js';

const STARTED = { pairing_id: 'p_1', expires_in: 120, code_length: 6 };
const CONFIRMED = { device_id: 'd_1', hub: { id: 'h', name: 'Pi TV', version: '0.1.0', api: 1 } };

/** A fake HubHttp whose answers each test programs; records every call. */
function setup(
  {
    start = () => Promise.resolve(STARTED),
    confirm = () => Promise.resolve(CONFIRMED),
    notice = null,
    name = 'iPhone · Safari',
  } = {},
) {
  const clock = new FakeTimers();
  const calls = [];
  const http = {
    pairStart: (p) => (calls.push(['start', p]), start()),
    pairConfirm: (p) => (calls.push(['confirm', p]), confirm()),
  };
  const flow = new PairingFlow({ http, timers: clock.timers, deviceName: name, notice });
  const steps = [];
  const ticks = [];
  flow.onChange((s) => steps.push(s.step));
  flow.onTick((n) => ticks.push(n));
  return { flow, clock, calls, steps, ticks };
}

const hubError = (code, message, details = null, status = 400) => new HubError({ code, message, details }, status);

Deno.test('happy path: name → code → done, with the code sent as digits and nothing else secret', async () => {
  const t = setup();
  assertEquals(t.flow.state.step, 'name');
  await t.flow.start();
  assertEquals(t.calls[0], ['start', { deviceName: 'iPhone · Safari' }]);
  assertEquals([t.flow.state.step, t.flow.state.codeLength, t.flow.state.secondsLeft], ['code', 6, 120]);
  await t.flow.submit('482913');
  assertEquals(t.calls[1], ['confirm', { pairingId: 'p_1', code: '482913' }]);
  assertEquals(t.flow.state.step, 'done');
  assertEquals(t.flow.state.result?.device_id, 'd_1');
  assertEquals(t.steps, ['starting', 'code', 'confirming', 'done']);
  assertEquals(t.clock.pending(), 0, 'the countdown stops once paired');
});

Deno.test('the device name is required, trimmed and limited to 64 characters', async () => {
  const empty = setup({ name: '   ' });
  await empty.flow.start();
  assertEquals([empty.flow.state.step, empty.flow.state.message, empty.calls.length], [
    'name',
    'Give this device a name.',
    0,
  ]);

  const long = setup();
  long.flow.setDeviceName('  ' + 'x'.repeat(100) + '  ');
  await long.flow.start();
  assertEquals(long.calls[0][1].deviceName.length, 64);
});

Deno.test('a startup notice (why the user is back) is shown on the first step', () => {
  assertEquals(
    setup({ notice: 'This browser was removed from the TV. Pair it again.' }).flow.state.message,
    'This browser was removed from the TV. Pair it again.',
  );
});

Deno.test('only digits count and a short code is ignored', async () => {
  const t = setup();
  await t.flow.start();
  await t.flow.submit('48 29');
  await t.flow.submit('');
  assertEquals(t.calls.length, 1, 'nothing was confirmed');
  await t.flow.submit('48-29-13');
  assertEquals(t.calls[1][1].code, '482913');
});

Deno.test('a wrong code keeps the pairing and shows the attempts left, then the right code works', async () => {
  const answers = [
    () => Promise.reject(hubError('invalid_code', 'Wrong code', { attempts_left: 3 })),
    () => Promise.reject(hubError('invalid_code', 'Wrong code', { attempts_left: 1 })),
    () => Promise.resolve(CONFIRMED),
  ];
  const t = setup({ confirm: () => answers.shift()() });
  await t.flow.start();
  await t.flow.submit('000000');
  assertEquals([t.flow.state.step, t.flow.state.attemptsLeft, t.flow.state.message], [
    'code',
    3,
    'Wrong code. 3 attempts left.',
  ]);
  await t.flow.submit('111111');
  assertEquals(t.flow.state.message, 'Wrong code. 1 attempt left.');
  await t.flow.submit('482913');
  assertEquals(t.flow.state.step, 'done');
  assertEquals(t.calls.filter(([k]) => k === 'start').length, 1, 'one pairing session throughout');
});

Deno.test('a wrong code without a count still says so', async () => {
  const t = setup({ confirm: () => Promise.reject(hubError('invalid_code', 'Wrong code')) });
  await t.flow.start();
  await t.flow.submit('000000');
  assertEquals([t.flow.state.attemptsLeft, t.flow.state.message], [null, 'Wrong code.']);
});

Deno.test('the code expires after 120 s and Start again goes back to the name step', async () => {
  const t = setup();
  await t.flow.start();
  t.clock.advance(119_000);
  assertEquals([t.flow.state.step, t.flow.state.secondsLeft], ['code', 1]);
  t.clock.advance(1000);
  assertEquals([t.flow.state.step, t.flow.state.message], ['expired', 'The code expired.']);
  assertEquals(t.clock.pending(), 0);
  await t.flow.submit('482913'); // too late: nothing is sent
  assertEquals(t.calls.length, 1);
  t.flow.restart();
  assertEquals(t.flow.state.step, 'name');
  await t.flow.start();
  assertEquals([t.flow.state.step, t.flow.state.secondsLeft], ['code', 120]);
});

Deno.test('an expiry reported by the hub also offers a restart', async () => {
  const t = setup({ confirm: () => Promise.reject(hubError('expired', 'Pairing expired', null, 410)) });
  await t.flow.start();
  await t.flow.submit('482913');
  assertEquals(t.flow.state.step, 'expired');
  assertEquals(t.clock.pending(), 0);
});

Deno.test('a lockout counts down and returns to the name step when it ends', async () => {
  const t = setup({ confirm: () => Promise.reject(hubError('locked', 'Locked', { retry_after_s: 60 }, 429)) });
  await t.flow.start();
  await t.flow.submit('000000');
  assertEquals([t.flow.state.step, t.flow.state.secondsLeft, t.flow.state.message], [
    'locked',
    60,
    'Too many wrong codes.',
  ]);
  assertEquals(countdownText(t.flow.state), 'Try again in 1:00.');
  t.clock.advance(30_000);
  assertEquals([t.flow.state.step, t.flow.state.secondsLeft, countdownText(t.flow.state)], [
    'locked',
    30,
    'Try again in 0:30.',
  ]);
  t.clock.advance(30_000);
  assertEquals([t.flow.state.step, t.flow.state.message], ['name', 'You can try again now.']);
  assertEquals(t.clock.pending(), 0);
});

Deno.test('the rate limit on starting a pairing also counts down', async () => {
  const t = setup({
    start: () => Promise.reject(hubError('locked', 'Too many pairing requests', { retry_after_s: 20 }, 429)),
  });
  await t.flow.start();
  assertEquals([t.flow.state.step, t.flow.state.secondsLeft], ['locked', 20]);
});

Deno.test('failures end in a Try again step with a readable message', async () => {
  const net = setup({ start: () => Promise.reject(hubError('network', 'Cannot reach the hub', null, 0)) });
  await net.flow.start();
  assertEquals([net.flow.state.step, net.flow.state.message], [
    'failed',
    'Cannot reach the hub. Check the Wi-Fi and try again.',
  ]);
  net.flow.restart();
  assertEquals(net.flow.state.step, 'name');

  const origin = setup({
    confirm: () =>
      Promise.reject(hubError('forbidden_source', 'Cross-origin request refused', { reason: 'origin' }, 403)),
  });
  await origin.flow.start();
  await origin.flow.submit('482913');
  assertEquals(origin.flow.state.step, 'failed');
  assert(origin.flow.state.message.includes('address the TV shows'));

  const odd = setup({ start: () => Promise.reject(new Error('boom')) });
  await odd.flow.start();
  assertEquals([odd.flow.state.step, odd.flow.state.message], ['failed', 'boom']);
});

Deno.test('ticks arrive once a second without a step change', async () => {
  const t = setup();
  await t.flow.start();
  const before = t.steps.length;
  t.clock.advance(3000);
  assertEquals(t.ticks, [119, 118, 117]);
  assertEquals(t.steps.length, before);
  assertEquals(countdownText(t.flow.state), 'The code expires in 1:57.');
});

Deno.test('a second submit while one is in flight is ignored, and dispose stops the clock', async () => {
  let release;
  const t = setup({ confirm: () => new Promise((resolve) => (release = () => resolve(CONFIRMED))) });
  await t.flow.start();
  const first = t.flow.submit('482913');
  await t.flow.submit('482913');
  assertEquals(t.calls.filter(([k]) => k === 'confirm').length, 1);
  release();
  await first;
  assertEquals(t.flow.state.step, 'done');

  const d = setup();
  await d.flow.start();
  d.flow.dispose();
  assertEquals(d.clock.pending(), 0);
});

Deno.test('the pairing request carries no token and no cookie of its own', async () => {
  const t = setup();
  await t.flow.start();
  await t.flow.submit('482913');
  assert(!JSON.stringify(t.calls).toLowerCase().includes('token'));
});
