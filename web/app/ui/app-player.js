// @ts-check
// The video of the YouTube app in front (E13-S12, ADR-024): a strip with title, seek bar and buttons next to the D-pad
// that YouTube needs for browsing, and the extra controls of the player sheet. Only the controls the hub lists are shown.

import { displayPosition, formatClock } from '../core/position.js';
import { hasMedia, isPlaying } from '../core/remote.js';
import { appOffers, isAppVideo } from '../core/view-model.js';
import { h } from './dom.js';
import { bindPress } from './press.js';
import { icon } from './svg.js';

/** How long the slider keeps showing where you let go, until the hub reports the new position. */
const SETTLE_MS = 1200;

/** @typedef {ReturnType<typeof import('../core/remote.js').createRemote>} Remote */
/** @typedef {{ get: () => import('../core/store.js').AppState, subscribe: (fn: (s: import('../core/store.js').AppState) => void) => () => void }} Store */

/**
 * The buttons that only an app's video has. `control` is the name in `app_player.controls` that shows it.
 * @type {ReadonlyArray<{ control: string, op: string, value?: string, icon: string, sign?: string, label: string, title: string }>}
 */
const APP_BUTTONS = [
  { control: 'previous', op: 'previous', icon: 'skipPrevious', label: 'Previous video', title: 'Previous' },
  { control: 'next', op: 'next', icon: 'skipNext', label: 'Next video', title: 'Next' },
  { control: 'subtitles', op: 'subtitles', icon: 'captions', label: 'Subtitles on or off', title: 'Subtitles' },
  {
    control: 'speed_step',
    op: 'speed_step',
    value: 'down',
    icon: 'gauge',
    sign: '−',
    label: 'Slower',
    title: 'Slower',
  },
  { control: 'speed_step', op: 'speed_step', value: 'up', icon: 'gauge', sign: '+', label: 'Faster', title: 'Faster' },
];

/**
 * @param {Remote} remote
 * @param {{ tap: () => void }} haptics
 * @param {(typeof APP_BUTTONS)[number]} spec
 * @param {boolean} labelled with its name under it, in the player sheet
 */
function appButton(remote, haptics, spec, labelled) {
  const button = h(
    'button',
    {
      class: labelled ? 'btn stacked' : 'btn',
      type: 'button',
      'aria-label': spec.label,
      'data-app-control': spec.value ?? spec.op,
    },
    icon(spec.icon),
    spec.sign && !labelled ? h('span', { 'aria-hidden': 'true', class: 'sign' }, spec.sign) : null,
    labelled ? h('span', { class: 'label', 'aria-hidden': 'true' }, spec.title) : null,
  );
  bindPress(button, { fire: () => void remote.appControl(spec.op, spec.value), haptics });
  return button;
}

/**
 * A position slider for the app's video, redrawn by `tick`.
 * @param {Store} store
 * @param {Remote} remote
 * @param {import('../core/client.js').Timers} timers
 */
function createSeekBar(store, remote, timers) {
  const range = h('input', {
    class: 'scrubber',
    type: 'range',
    min: 0,
    max: 1,
    step: 1,
    value: 0,
    'aria-label': 'Position',
  });
  const elapsed = h('span', {});
  const remaining = h('span', {});
  const element = h('div', { class: 'app-seek dim' }, elapsed, range, remaining);
  /** @type {{ value: number, until: number } | null} */
  let override = null;
  let scrubbing = false;
  function tick() {
    const state = store.get();
    const pb = state.playback;
    if (pb === null || pb.duration === null) {
      element.hidden = true;
      return;
    }
    element.hidden = false;
    const now = timers.now();
    if (override && now > override.until) override = null;
    range.max = String(Math.max(1, Math.floor(pb.duration)));
    range.disabled = !appOffers(pb, 'seek');
    const shown = scrubbing || override
      ? (override?.value ?? Number(range.value))
      : (displayPosition(pb, state.playbackAt, now) ?? 0);
    if (!scrubbing) range.value = String(shown);
    elapsed.textContent = formatClock(shown);
    remaining.textContent = `−${formatClock(Math.max(0, pb.duration - shown))}`;
  }
  range.addEventListener('input', () => {
    scrubbing = true;
    override = { value: Number(range.value), until: Number.POSITIVE_INFINITY };
    tick();
  });
  range.addEventListener('change', () => {
    const target = Number(range.value);
    void remote.seekTo(target); // on release
    scrubbing = false;
    override = { value: target, until: timers.now() + SETTLE_MS };
    tick();
  });
  return { element, tick };
}

/**
 * The strip on the remote screen. It keeps one height whatever is in it, so that the D-pad does not move when a video
 * starts.
 * @param {object} options
 * @param {HTMLElement} options.element the slot it fills
 * @param {Store} options.store
 * @param {Remote} options.remote
 * @param {{ tap: () => void }} options.haptics
 * @param {() => void} options.openPlayer
 * @param {import('../core/client.js').Timers} options.timers
 */
export function mountAppStrip({ element, store, remote, haptics, openPlayer, timers }) {
  const titleText = h('span', { class: 'app-strip-name' });
  const title = h('button', { class: 'btn quiet app-strip-title', type: 'button', onClick: openPlayer }, titleText);
  const seek = createSeekBar(store, remote, timers);
  const live = h('span', { class: 'live', hidden: true }, 'LIVE');
  /** @param {string} name @param {string} label @param {string} text @param {() => void} fire */
  const plain = (name, label, text, fire) => {
    const button = h('button', { class: 'btn', type: 'button', 'aria-label': label, 'data-app-control': name }, text);
    bindPress(button, { fire, haptics });
    return button;
  };
  const back = plain('back', 'Back 10 seconds', '−10', () => void remote.seek(-10));
  const forward = plain('forward', 'Forward 10 seconds', '+10', () => void remote.seek(10));
  const play = plain('play', 'Pause', '', () => void remote.playPause());
  const extras = APP_BUTTONS.filter((spec) => spec.control !== 'previous').map((spec) => ({
    spec,
    button: appButton(remote, haptics, spec, false),
  }));
  const video = h(
    'div',
    { class: 'app-strip-video' },
    title,
    seek.element,
    live,
    h('div', { class: 'app-strip-buttons' }, back, play, forward, ...extras.map((e) => e.button)),
  );
  const player = h('button', { class: 'btn', type: 'button', onClick: openPlayer }, 'Now playing');
  const hint = h('p', { class: 'dim app-strip-hint' }, 'Controls for a video in YouTube show here.');
  element.replaceChildren(video, player, hint);

  const off = store.subscribe((state) => {
    const pb = state.playback;
    const app = isAppVideo(pb);
    video.hidden = !app;
    player.hidden = app || !hasMedia(pb); // a video of the TV player may wait behind the app
    hint.hidden = app || hasMedia(pb);
    if (!app || pb === null) return;
    const name = pb.item?.title || 'Video';
    titleText.textContent = name;
    title.setAttribute('aria-label', `Now playing: ${name}. Open player`);
    const playing = isPlaying(pb);
    play.replaceChildren(icon(playing ? 'pause' : 'play'));
    play.setAttribute('aria-label', playing ? 'Pause' : 'Play');
    back.hidden = forward.hidden = !appOffers(pb, 'seek');
    for (const { spec, button } of extras) button.hidden = !appOffers(pb, spec.control);
    live.hidden = !pb.live;
    seek.tick();
  });
  const timer = timers.setInterval(() => {
    if (isAppVideo(store.get().playback)) seek.tick();
  }, 250);
  return () => {
    off();
    timers.clearInterval(timer);
  };
}

/**
 * The row of the player sheet that only an app's video has.
 * @param {Remote} remote
 * @param {{ tap: () => void }} haptics
 */
export function createAppControls(remote, haptics) {
  const buttons = APP_BUTTONS.map((spec) => ({ spec, button: appButton(remote, haptics, spec, true) }));
  const element = h(
    'div',
    { class: 'row app-controls', role: 'group', 'aria-label': 'YouTube', hidden: true },
    ...buttons.map((b) => b.button),
  );
  return {
    element,
    /** @param {import('../core/protocol.js').Playback} pb */
    update(pb) {
      element.hidden = pb.player !== 'app';
      for (const { spec, button } of buttons) button.hidden = !appOffers(pb, spec.control);
    },
  };
}
