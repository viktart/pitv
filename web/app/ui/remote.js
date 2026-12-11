// @ts-check
// The working remote: a control surface (D-pad buttons or a touch surface), Back/Home/Desktop, the transport row and
// the volume bar. It only sends commands through `remote` and draws what the store says.

import { browserTimers } from '../core/client.js';
import { hasMedia, isPlaying } from '../core/remote.js';
import { SwipeMachine } from '../core/swipe.js';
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

/** @param {{ remote: ReturnType<typeof import('../core/remote.js').createRemote>, haptics: { tap: () => void }, timers: import('../core/client.js').Timers }} options */
function createTouchSurface({ remote, haptics, timers }) {
  const machine = new SwipeMachine({
    onKey: (key) => {
      haptics.tap();
      void remote.key(key);
    },
    timers,
  });
  const surface = h(
    'div',
    {
      class: 'touch-surface',
      role: 'application',
      tabindex: 0,
      'aria-label': 'Touch surface: swipe for arrows, tap for OK',
    },
    h('p', { class: 'dim' }, 'Swipe to move · tap to select'),
  );
  surface.addEventListener('pointerdown', (event) => {
    try {
      surface.setPointerCapture(event.pointerId);
    } catch {
      // fine without capture
    }
    machine.down(event.clientX, event.clientY);
  });
  surface.addEventListener('pointermove', (event) => machine.move(event.clientX, event.clientY));
  surface.addEventListener('pointerup', () => machine.up());
  surface.addEventListener('pointercancel', () => machine.cancel());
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
  });
  return {
    element: h('div', { class: 'transport', role: 'group', 'aria-label': 'Playback' }, back, play, forward),
    dispose: off,
  };
}

/**
 * @param {object} options
 * @param {{ slots: { surface: HTMLElement, controls: HTMLElement, volume: HTMLElement }, openSheet: (id: string) => void }} options.shell
 * @param {Parameters<typeof createTrackpad>[0]['client']} options.client the hub client (pointer channel)
 * @param {{ supported: boolean, acquire: () => Promise<void>, release: () => Promise<void> }} options.wakeLock
 * @param {Parameters<typeof createTransport>[0]['store']} options.store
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
  const touch = createTouchSurface({ remote, haptics, timers });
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

  // --- volume: − · mute · +
  const level = h('span', { class: 'level' });
  const meter = h('progress', { class: 'meter', max: 100, value: 0, 'aria-hidden': 'true' });
  const mute = h('button', { class: 'btn mute', type: 'button', 'aria-label': 'Mute' }, level, meter);
  bindPress(mute, { fire: () => void remote.toggleMute(), haptics });
  volume.replaceChildren(
    h(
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
    ),
  );
  const offVolume = store.subscribe((state) => {
    const v = state.volume;
    const muted = v?.muted ?? false;
    level.textContent = v === null || v === undefined ? '–' : muted ? 'Muted' : `${v.level}%`;
    meter.value = muted ? 0 : (v?.level ?? 0);
    mute.setAttribute('aria-label', muted ? 'Unmute' : 'Mute');
    mute.setAttribute('aria-pressed', String(muted));
  });

  return {
    syncWakeLock,
    dispose() {
      trackpad.cancel();
      void wakeLock.release();
      transport.dispose();
      offVolume();
    },
  };
}
