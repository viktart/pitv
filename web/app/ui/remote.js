// @ts-check
// The working remote: a control surface (D-pad buttons or a touch surface), Back/Home/Desktop, the transport row and
// the volume bar. It only sends commands through `remote` and draws what the store says.

import { browserTimers } from '../core/client.js';
import { hasMedia, isPlaying } from '../core/remote.js';
import { SwipeMachine } from '../core/swipe.js';
import { clockText, deltaText, scrubs, SkipAccumulator, TouchGesture } from '../core/touch.js';
import { appOffers } from '../core/view-model.js';
import { mountAppStrip } from './app-player.js';
import { h } from './dom.js';
import { bindPress } from './press.js';
import { icon } from './svg.js';
import { createTrackpad } from './trackpad.js';

/**
 * @param {object} options
 * @param {string} options.iconName
 * @param {string} options.label accessible name (and visible text when `showLabel`)
 * @param {() => void} options.fire
 * @param {{ tap: () => void }} options.haptics
 * @param {string} [options.cls]
 * @param {boolean} [options.showLabel]
 * @param {boolean} [options.repeat]
 */
function iconButton({ iconName, label, fire, haptics, cls = '', showLabel = false, repeat = false }) {
  const button = h(
    'button',
    { class: `btn ${cls}`.trim(), type: 'button', 'aria-label': label },
    icon(iconName),
    showLabel ? h('span', { class: 'label' }, label) : null,
  );
  bindPress(button, { fire, haptics, repeat });
  return button;
}

/** @param {{ remote: ReturnType<typeof import('../core/remote.js').createRemote>, haptics: { tap: () => void } }} options */
function createDPad({ remote, haptics }) {
  /** @param {'up' | 'down' | 'left' | 'right'} key */
  const arrow = (key) =>
    iconButton({
      iconName: key,
      label: key[0].toUpperCase() + key.slice(1),
      cls: `dpad-${key}`,
      fire: () => void remote.key(key),
      haptics,
      repeat: true,
    });
  const ok = h('button', { class: 'btn dpad-ok', type: 'button', 'aria-label': 'OK' }, 'OK');
  bindPress(ok, { fire: () => void remote.key('ok'), haptics });
  return h(
    'div',
    { class: 'dpad', role: 'group', 'aria-label': 'D-pad' },
    arrow('up'),
    arrow('left'),
    ok,
    arrow('right'),
    arrow('down'),
  );
}

/**
 * Siri-Remote style. Outside the player: swipe = arrow, tap = OK (`SwipeMachine`). While a seekable video plays in mpv:
 * slide to scrub, tap the left or right quarter to skip 10 s, tap the middle for OK (`TouchGesture`, E15-S13).
 * @param {{ remote: ReturnType<typeof import('../core/remote.js').createRemote>, haptics: { tap: (ms?: number) => void }, timers: import('../core/client.js').Timers, store: { subscribe: (fn: (s: import('../core/store.js').AppState) => void) => () => void } }} options
 */
function createTouchSurface({ remote, haptics, timers, store }) {
  const machine = new SwipeMachine({
    onKey: (key) => {
      haptics.tap();
      void remote.key(key);
    },
    timers,
  });
  /** @type {import('../core/store.js').AppState | null} */
  let latest = null;
  store.subscribe((s) => latest = s);
  const hint = h('p', { class: 'dim' }, 'Swipe to move · tap to select');
  const readout = h('div', { class: 'scrub-readout', 'aria-hidden': 'true', hidden: true });
  const skipLabel = h('div', { class: 'skip-label', 'aria-hidden': 'true', hidden: true });
  const surface = h(
    'div',
    {
      class: 'touch-surface',
      role: 'application',
      tabindex: 0,
      'aria-label': 'Touch surface: swipe for arrows, tap for OK',
    },
    hint,
    readout,
    skipLabel,
  );
  /** @type {TouchGesture | null} */
  let gesture = null;
  let startedAt = 0;
  let startX = 0;
  let startY = 0;
  let lastTick = 0;
  /** @type {any} */
  let skipTimer = null;
  const skips = new SkipAccumulator();

  /** @param {import('../core/touch.js').TouchAction} a */
  function apply(a) {
    switch (a.type) {
      case 'scrubBegin':
        haptics.tap();
        void remote.scrub('begin', a.position);
        break;
      case 'scrubMove':
        void remote.scrub('move', a.position);
        readout.hidden = false;
        readout.replaceChildren(
          h('strong', {}, clockText(a.position)),
          h('span', {}, deltaText(a.delta)),
        );
        hint.hidden = true;
        break;
      case 'scrubEnd':
        haptics.tap();
        void remote.scrub('end', a.position);
        break;
      case 'scrubCancel':
        void remote.scrub('cancel');
        break;
      case 'seek': {
        haptics.tap();
        void remote.seek(a.seconds);
        const total = skips.add(a.seconds, timers.now() / 1000);
        skipLabel.hidden = false;
        skipLabel.textContent = SkipAccumulator.label(total);
        skipLabel.classList.toggle('right', total > 0);
        if (skipTimer !== null) timers.clearTimeout(skipTimer);
        skipTimer = timers.setTimeout(() => {
          skipLabel.hidden = true;
          skipTimer = null;
        }, 900);
        break;
      }
      case 'key':
        haptics.tap();
        void remote.key(a.key);
        break;
    }
  }

  function finishScrubUi() {
    readout.hidden = true;
    hint.hidden = false;
    lastTick = 0;
  }

  surface.addEventListener('pointerdown', (event) => {
    try {
      surface.setPointerCapture(event.pointerId);
    } catch {
      // fine without capture
    }
    const playback = latest?.playback ?? null;
    if (scrubs(latest?.foreground?.app, playback)) {
      startedAt = timers.now();
      startX = event.clientX;
      startY = event.clientY;
      gesture = new TouchGesture({
        startX: event.clientX - surface.getBoundingClientRect().left,
        width: surface.getBoundingClientRect().width,
        scrubbing: true,
        position: playback?.position ?? 0,
        duration: playback?.duration ?? 0,
      });
    } else {
      gesture = null;
      machine.down(event.clientX, event.clientY);
    }
  });
  surface.addEventListener('pointermove', (event) => {
    if (!gesture) return machine.move(event.clientX, event.clientY);
    const t = (timers.now() - startedAt) / 1000;
    for (const a of gesture.update(event.clientX - startX, event.clientY - startY, t)) apply(a);
    if (gesture.isScrubbing) {
      const n = Math.floor(gesture.target / 10);
      if (n !== lastTick) {
        lastTick = n;
        haptics.tap(gesture.target <= 0 ? 25 : 10);
      }
    }
  });
  surface.addEventListener('pointerup', (event) => {
    if (!gesture) return machine.up();
    const t = (timers.now() - startedAt) / 1000;
    gesture.update(event.clientX - startX, event.clientY - startY, t);
    for (const a of gesture.end(t)) apply(a);
    gesture = null;
    finishScrubUi();
  });
  surface.addEventListener('pointercancel', () => {
    if (gesture?.isScrubbing) void remote.scrub('cancel');
    gesture = null;
    machine.cancel();
    finishScrubUi();
  });
  surface.addEventListener('contextmenu', (event) => event.preventDefault());
  return surface;
}

/**
 * The transport row: −10 s, Play/Pause, +10 s. Used on the main screen and in the player sheet.
 * @param {object} options
 * @param {{ subscribe: (fn: (s: import('../core/store.js').AppState) => void) => () => void }} options.store
 * @param {ReturnType<typeof import('../core/remote.js').createRemote>} options.remote
 * @param {{ tap: () => void }} options.haptics
 */
export function createTransport({ store, remote, haptics }) {
  const back = h('button', { class: 'btn', type: 'button', 'aria-label': 'Back 10 seconds' }, '−10 s');
  bindPress(back, { fire: () => void remote.seek(-10), haptics });
  const forward = h('button', { class: 'btn', type: 'button', 'aria-label': 'Forward 10 seconds' }, '+10 s');
  bindPress(forward, { fire: () => void remote.seek(10), haptics });
  const play = h('button', { class: 'btn primary round', type: 'button', 'data-role': 'play-pause' });
  bindPress(play, { fire: () => void remote.playPause(), haptics });
  const off = store.subscribe((state) => {
    const media = hasMedia(state.playback);
    const playing = isPlaying(state.playback);
    play.replaceChildren(icon(media ? (playing ? 'pause' : 'play') : 'play'));
    play.setAttribute('aria-label', media ? (playing ? 'Pause' : 'Play') : 'Play/Pause');
    back.disabled = forward.disabled = !media; // nothing to seek in when nothing is loaded
    back.hidden = forward.hidden = state.playback?.player === 'app' && !appOffers(state.playback, 'seek');
  });
  return {
    element: h('div', { class: 'transport', role: 'group', 'aria-label': 'Playback' }, back, play, forward),
    dispose: off,
  };
}

/**
 * The volume bar: − · mute with the level · +. On the remote screen and in Now playing.
 * @param {object} options
 * @param {Parameters<typeof createTransport>[0]['store']} options.store
 * @param {ReturnType<typeof import('../core/remote.js').createRemote>} options.remote
 * @param {{ tap: (ms?: number) => void }} options.haptics
 */
export function createVolume({ store, remote, haptics }) {
  const level = h('span', { class: 'level' });
  const meter = h('progress', { class: 'meter', max: 100, value: 0, 'aria-hidden': 'true' });
  const mute = h('button', { class: 'btn mute', type: 'button', 'aria-label': 'Mute' }, level, meter);
  bindPress(mute, { fire: () => void remote.toggleMute(), haptics });
  const element = h(
    'div',
    { class: 'row volume', role: 'group', 'aria-label': 'Volume' },
    iconButton({
      iconName: 'minus',
      label: 'Volume down',
      fire: () => void remote.volumeStep(-5),
      haptics,
      repeat: true,
    }),
    mute,
    iconButton({
      iconName: 'plus',
      label: 'Volume up',
      fire: () => void remote.volumeStep(5),
      haptics,
      repeat: true,
    }),
  );
  const dispose = store.subscribe((state) => {
    const v = state.volume;
    const muted = v?.muted ?? false;
    level.textContent = v === null || v === undefined ? '–' : muted ? 'Muted' : `${v.level}%`;
    meter.value = muted ? 0 : (v?.level ?? 0);
    mute.setAttribute('aria-label', muted ? 'Unmute' : 'Mute');
    mute.setAttribute('aria-pressed', String(muted));
  });
  return { element, dispose };
}

/**
 * @param {object} options
 * @param {{ slots: { strip: HTMLElement, surface: HTMLElement, controls: HTMLElement, volume: HTMLElement }, openSheet: (id: string) => void }} options.shell
 * @param {Parameters<typeof createTrackpad>[0]['client']} options.client the hub client (pointer channel)
 * @param {{ supported: boolean, acquire: () => Promise<void>, release: () => Promise<void> }} options.wakeLock
 * @param {Parameters<typeof createTransport>[0]['store'] & { get: () => import('../core/store.js').AppState }} options.store
 * @param {ReturnType<typeof import('../core/remote.js').createRemote>} options.remote
 * @param {ReturnType<typeof import('../core/prefs.js').createPrefs>} options.prefs
 * @param {{ tap: (ms?: number) => void }} options.haptics
 * @param {import('../core/client.js').Timers} [options.timers]
 * @returns {{ dispose: () => void, syncWakeLock: () => void }}
 */
export function mountRemote({ shell, store, remote, client, wakeLock, prefs, haptics, timers = browserTimers() }) {
  const { surface, controls, volume } = shell.slots;
  for (const slot of [surface, controls, volume]) slot.classList.remove('placeholder');

  // --- control surface: D-pad buttons or touch
  const dpad = createDPad({ remote, haptics });
  const touch = createTouchSurface({ remote, haptics, timers, store });
  const trackpad = createTrackpad({ client, prefs, haptics, timers });
  /** @type {Array<['dpad' | 'touch' | 'trackpad', string]>} */
  const modes = [
    ['dpad', 'D-pad'],
    ['touch', 'Touch'],
    ['trackpad', 'Trackpad'],
  ];
  const picker = h('div', { class: 'segmented', role: 'group', 'aria-label': 'Control surface' });
  const buttons = modes.map(([id, label]) =>
    h('button', { class: 'btn seg', type: 'button', 'data-mode': id, onClick: () => select(id) }, label)
  );
  picker.append(...buttons);
  /** @param {'dpad' | 'touch' | 'trackpad'} id */
  function select(id) {
    prefs.surface = id;
    dpad.hidden = id !== 'dpad';
    touch.hidden = id !== 'touch';
    trackpad.element.hidden = id !== 'trackpad';
    if (id !== 'trackpad') trackpad.cancel(); // a drag or a glide must not outlive the surface
    buttons.forEach((b, i) => b.setAttribute('aria-pressed', String(modes[i][0] === id)));
    syncWakeLock();
  }

  /** The screen stays on only while the trackpad is showing and the user asked for it. */
  function syncWakeLock() {
    if (wakeLock.supported && prefs.surface === 'trackpad' && prefs.keepAwake) void wakeLock.acquire();
    else void wakeLock.release();
  }
  surface.replaceChildren(picker, dpad, touch, trackpad.element);
  select(prefs.surface);

  // --- Back, Home, Desktop and the transport row
  const nav = h(
    'div',
    { class: 'row nav-row' },
    iconButton({
      iconName: 'back',
      label: 'Back',
      cls: 'stacked',
      showLabel: true,
      fire: () => void remote.key('back'),
      haptics,
    }),
    iconButton({
      iconName: 'home',
      label: 'Home',
      cls: 'stacked',
      showLabel: true,
      fire: () => void remote.nav('home'),
      haptics,
    }),
    iconButton({
      iconName: 'desktop',
      label: 'Desktop',
      cls: 'stacked',
      showLabel: true,
      fire: () => void remote.nav('desktop'),
      haptics,
    }),
    iconButton({
      iconName: 'keyboard',
      label: 'Keyboard',
      cls: 'stacked',
      showLabel: true,
      fire: () => shell.openSheet('keyboard'),
      haptics,
    }),
  );
  const transport = createTransport({ store, remote, haptics });
  controls.replaceChildren(nav, transport.element);

  // --- the YouTube app's video, next to the D-pad
  const disposeStrip = mountAppStrip({
    element: shell.slots.strip,
    store,
    remote,
    haptics,
    timers,
    openPlayer: () => shell.openSheet('player'),
  });

  // --- volume: − · mute · +
  const volumeRow = createVolume({ store, remote, haptics });
  volume.replaceChildren(volumeRow.element);

  return {
    syncWakeLock,
    dispose() {
      trackpad.cancel();
      void wakeLock.release();
      transport.dispose();
      volumeRow.dispose();
      disposeStrip();
    },
  };
}
