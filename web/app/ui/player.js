// @ts-check
// The Now Playing sheet (artwork, title, scrubber, elapsed/remaining, transport, speed, stop, queue count) and the
// queue sheet (remove one, clear all). The scrubber moves smoothly between the hub's 1 Hz position events.

import { browserTimers } from '../core/client.js';
import { displayPosition, formatClock } from '../core/position.js';
import { hasMedia } from '../core/remote.js';
import { hostOf, queueLabel, speedLabel, SPEEDS } from '../core/view-model.js';
import { h } from './dom.js';
import { bindPress } from './press.js';
import { icon } from './svg.js';
import { createTransport } from './remote.js';

/** How long the scrubber keeps showing where you let go, until the hub reports the new position. */
const SETTLE_MS = 1200;

/**
 * @param {object} options
 * @param {Parameters<typeof createTransport>[0]['store'] & { get: () => import('../core/store.js').AppState }} options.store
 * @param {ReturnType<typeof import('../core/remote.js').createRemote>} options.remote
 * @param {{ tap: () => void }} options.haptics
 * @param {import('../core/client.js').Timers} [options.timers]
 * @returns {{ player: import('./shell.js').Sheet, queue: import('./shell.js').Sheet }}
 */
export function createPlayerSheets({ store, remote, haptics, timers = browserTimers() }) {
  return {
    player: {
      title: 'Now playing',
      render(body, context) {
        const artwork = h('img', { class: 'artwork', alt: '', referrerpolicy: 'no-referrer', hidden: true });
        artwork.addEventListener('error', () => {
          artwork.hidden = true; // a thumbnail that fails to load is just left out
        });
        const title = h('h3', { class: 'media-title' });
        const host = h('span', {});
        const live = h('span', { class: 'live', hidden: true }, 'LIVE');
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
        const times = h('div', { class: 'times dim', 'aria-hidden': 'true' }, elapsed, remaining);
        const transport = createTransport({ store, remote, haptics });
        const chips = SPEEDS.map((factor) => {
          const chip = h('button', {
            class: 'btn chip',
            type: 'button',
            'aria-label': `Speed ${speedLabel(factor)}`,
            'data-speed': factor,
          }, speedLabel(factor));
          bindPress(chip, { fire: () => void remote.speed(factor), haptics });
          return chip;
        });
        const stop = h('button', { class: 'btn danger', type: 'button' }, icon('stop'), 'Stop');
        bindPress(stop, {
          fire: () => {
            void remote.stop();
            context.close();
          },
          haptics,
        });
        const queueButton = h('button', { class: 'btn', type: 'button', onClick: () => context.openSheet('queue') });
        const idle = h('p', { class: 'dim' }, 'Nothing is playing.');
        const content = h(
          'div',
          { class: 'stack player' },
          artwork,
          title,
          h('p', { class: 'dim media-meta' }, host, live),
          range,
          times,
          transport.element,
          h('div', { class: 'chips', role: 'group', 'aria-label': 'Speed' }, ...chips),
          h('div', { class: 'row' }, queueButton, stop),
        );
        body.append(idle, content);

        /** @type {{ value: number, until: number } | null} */
        let override = null;
        let scrubbing = false;

        /** Redraw the time-dependent parts (called by the timer and by every state change). */
        function tick() {
          const state = store.get();
          const pb = state.playback;
          if (!hasMedia(pb) || pb === null) return;
          const now = timers.now();
          if (override && now > override.until) override = null;
          const shown = scrubbing || override
            ? (override?.value ?? Number(range.value))
            : (displayPosition(pb, state.playbackAt, now) ?? 0);
          if (!scrubbing) range.value = String(shown);
          elapsed.textContent = formatClock(shown);
          remaining.textContent = pb.duration === null ? '' : `−${formatClock(Math.max(0, pb.duration - shown))}`;
        }

        /** @param {import('../core/store.js').AppState} state */
        function update(state) {
          const pb = state.playback;
          const media = hasMedia(pb);
          content.hidden = !media;
          idle.hidden = media;
          if (!media || pb === null) return;
          title.textContent = pb.item?.title || pb.item?.url || 'Loading…';
          host.textContent = hostOf(pb.item?.url ?? '');
          live.hidden = !pb.live;
          const thumb = pb.item?.thumbnail ?? '';
          if (artwork.dataset.src !== thumb) {
            artwork.dataset.src = thumb;
            if (thumb) {
              artwork.src = thumb;
              artwork.hidden = false;
            } else {
              artwork.removeAttribute('src');
              artwork.hidden = true;
            }
          }
          const seekable = pb.duration !== null && !pb.live;
          range.hidden = times.hidden = !seekable;
          if (seekable && pb.duration !== null) range.max = String(Math.max(1, Math.floor(pb.duration)));
          chips.forEach((chip, i) => chip.setAttribute('aria-pressed', String(Math.abs(pb.speed - SPEEDS[i]) < 0.01)));
          queueButton.textContent = queueLabel(pb.queue.length);
          tick();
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

        const off = store.subscribe(update);
        const timer = timers.setInterval(tick, 250);
        return () => {
          off();
          timers.clearInterval(timer);
          transport.dispose();
        };
      },
    },

    queue: {
      title: 'Queue',
      render(body) {
        const list = h('ul', { class: 'queue-list' });
        const empty = h('p', { class: 'dim' }, 'Nothing is queued.');
        const clear = h('button', { class: 'btn danger', type: 'button' }, 'Clear queue');
        bindPress(clear, { fire: () => void remote.queueClear(), haptics });
        body.append(empty, list, clear);

        /** @param {import('../core/store.js').AppState} state */
        function update(state) {
          const queue = state.playback?.queue ?? [];
          empty.hidden = queue.length > 0;
          clear.hidden = queue.length === 0;
          list.replaceChildren(
            ...queue.map((item) => {
              const remove = h('button', {
                class: 'btn',
                type: 'button',
                'aria-label': `Remove ${item.title || item.url}`,
              }, 'Remove');
              bindPress(remove, { fire: () => void remote.queueRemove(item.id), haptics });
              return h(
                'li',
                { class: 'queue-item', 'data-id': item.id },
                h('span', { class: 'queue-title' }, item.title || item.url),
                remove,
              );
            }),
          );
        }
        return store.subscribe(update);
      },
    },
  };
}
