import { createHaptics } from '../app/core/haptics.js';
import { createPrefs } from '../app/core/prefs.js';
import { assertEquals } from './helpers.js';

function fakeStorage(initial = {}) {
  const data = new Map(Object.entries(initial));
  return { data, getItem: (k) => data.get(k) ?? null, setItem: (k, v) => void data.set(k, v) };
}

Deno.test('defaults: haptics on, D-pad surface', () => {
  const p = createPrefs(fakeStorage());
  assertEquals([p.haptics, p.surface], [true, 'dpad']);
});

Deno.test('values persist under a pitv. prefix and read back', () => {
  const storage = fakeStorage();
  const p = createPrefs(storage);
  p.haptics = false;
  p.surface = 'touch';
  assertEquals([...storage.data.entries()], [['pitv.haptics', 'false'], ['pitv.surface', 'touch']]);
  const again = createPrefs(storage);
  assertEquals([again.haptics, again.surface], [false, 'touch']);
});

Deno.test('garbage in storage falls back to the defaults', () => {
  const p = createPrefs(fakeStorage({ 'pitv.surface': 'trackpad-3d', 'pitv.haptics': 'maybe' }));
  assertEquals([p.surface, p.haptics], ['dpad', false]); // anything but "true" reads as off; an unknown surface as D-pad
  const q = createPrefs(fakeStorage({ 'pitv.surface': 'bogus' }));
  assertEquals(q.surface, 'dpad');
  q.surface = 'nonsense';
  assertEquals(q.surface, 'dpad');
});

Deno.test('storage that throws or is missing still holds values for the page', () => {
  const broken = {
    getItem: () => {
      throw new Error('denied');
    },
    setItem: () => {
      throw new Error('full');
    },
  };
  for (const storage of [broken, null]) {
    const p = createPrefs(storage);
    assertEquals(p.haptics, true);
    p.haptics = false;
    p.surface = 'touch';
    assertEquals([p.haptics, p.surface], [false, 'touch']);
  }
});

Deno.test('haptics vibrate only when supported and switched on', () => {
  const buzz = [];
  const prefs = { haptics: true };
  const h = createHaptics({ prefs, vibrate: (ms) => buzz.push(ms) });
  h.tap();
  h.tap(30);
  prefs.haptics = false;
  h.tap();
  assertEquals([h.supported, buzz], [true, [10, 30]]);
  const none = createHaptics({ prefs: { haptics: true }, vibrate: null });
  none.tap();
  assertEquals(none.supported, false);
  const refusing = createHaptics({
    prefs: { haptics: true },
    vibrate: () => {
      throw new Error('needs a gesture');
    },
  });
  refusing.tap(); // must not throw
});

Deno.test('trackpad and keyboard settings: defaults, persistence and limits', () => {
  const storage = fakeStorage();
  const p = createPrefs(storage);
  assertEquals([p.sensitivity, p.scrollSpeed, p.natural, p.inertia, p.keepAwake, p.keyboardMode], [
    1,
    1,
    true,
    false,
    false,
    'live',
  ]);
  p.sensitivity = 1.8;
  p.scrollSpeed = 2.5;
  p.natural = false;
  p.inertia = true;
  p.keepAwake = true;
  p.keyboardMode = 'compose';
  p.surface = 'trackpad';
  const again = createPrefs(storage);
  assertEquals([
    again.sensitivity,
    again.scrollSpeed,
    again.natural,
    again.inertia,
    again.keepAwake,
    again.keyboardMode,
    again.surface,
  ], [1.8, 2.5, false, true, true, 'compose', 'trackpad']);
});

Deno.test('numbers are clamped to the slider range and garbage falls back', () => {
  const p = createPrefs(fakeStorage({ 'pitv.sensitivity': '99', 'pitv.scrollSpeed': '-4' }));
  assertEquals([p.sensitivity, p.scrollSpeed], [3, 0.5]);
  const q = createPrefs(
    fakeStorage({ 'pitv.sensitivity': 'fast', 'pitv.keyboardMode': 'telepathy', 'pitv.surface': 'gamepad' }),
  );
  assertEquals([q.sensitivity, q.keyboardMode, q.surface], [1, 'live', 'dpad']);
  q.keyboardMode = 'nonsense';
  assertEquals(q.keyboardMode, 'live');
});

Deno.test('how links play: defaults and validation', () => {
  const storage = fakeStorage();
  const p = createPrefs(storage);
  assertEquals([p.shareMode, p.sponsorblock], ['auto', 'default']);
  p.shareMode = 'queue';
  p.sponsorblock = 'off';
  const again = createPrefs(storage);
  assertEquals([again.shareMode, again.sponsorblock], ['queue', 'off']);
  again.shareMode = 'teleport';
  again.sponsorblock = 'maybe';
  assertEquals([again.shareMode, again.sponsorblock], ['auto', 'default']);
  assertEquals(createPrefs(fakeStorage({ 'pitv.shareMode': 'bogus' })).shareMode, 'auto');
});
