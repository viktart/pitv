// @ts-check
// The Apps sheet: a grid of what `apps.yaml` offers, with a running dot. Tap opens (or focuses) the app and returns to
// the remote; a running app also shows Close. The list refreshes when the hub says it changed, after a launch or
// close, and whenever the foreground app changes.

import { hasMedia } from '../core/remote.js';
import { h } from './dom.js';
import { glyph } from './glyph.js';

/** @typedef {{ apps: () => Promise<import('../core/protocol.js').AppEntry[]> }} AppsSource */

/**
 * @param {object} options
 * @param {AppsSource} options.http
 * @param {ReturnType<typeof import('../core/remote.js').createRemote>} options.remote
 * @param {{ get: () => import('../core/store.js').AppState, subscribe: (fn: (s: import('../core/store.js').AppState) => void) => () => void }} options.store
 * @returns {import('./shell.js').Sheet}
 */
export function createAppsSheet({ http, remote, store }) {
  return {
    title: 'Apps',
    render(body, context) {
      const status = h('p', { class: 'dim', role: 'status' }, 'Loading…');
      const grid = h('div', { class: 'tiles' });
      body.append(status, grid);
      let alive = true;
      let seenKey = '';

      async function load() {
        try {
          const apps = await http.apps();
          if (!alive) return;
          status.hidden = apps.length > 0;
          status.textContent = apps.length === 0 ? 'No apps are set up on the TV.' : '';
          grid.replaceChildren(...apps.map(tile));
        } catch {
          if (!alive) return;
          status.hidden = false;
          status.replaceChildren(
            'Could not load the apps. ',
            h('button', { class: 'btn link', type: 'button', onClick: () => void load() }, 'Try again'),
          );
        }
      }

      /** @param {import('../core/protocol.js').AppEntry} app */
      function tile(app) {
        const open = h(
          'button',
          {
            class: 'btn tile',
            type: 'button',
            'aria-label': app.running ? `${app.title}, open` : app.title,
            'data-app': app.id,
          },
          glyph(app.icon),
          h('span', { class: 'tile-title' }, app.title),
          app.running ? h('span', { class: 'running' }, 'Open') : null,
        );
        open.addEventListener('click', async () => {
          const result = await remote.launch(app.id);
          if (result !== null) context.close(); // the app is coming up on the TV: back to the remote
          else void load();
        });
        if (!app.running) return h('div', { class: 'tile-cell' }, open);
        const close = h(
          'button',
          { class: 'btn quiet small', type: 'button', 'aria-label': `Close ${app.title}` },
          'Close',
        );
        close.addEventListener('click', async () => {
          await remote.closeApp(app.id);
          void load();
        });
        return h('div', { class: 'tile-cell' }, open, close);
      }

      // reload when the hub says apps changed, or the foreground moved (the running dots follow it)
      const off = store.subscribe((state) => {
        const key = `${state.appsVersion}|${state.foreground?.app ?? ''}|${hasMedia(state.playback)}`;
        if (key === seenKey) return;
        const first = seenKey === '';
        seenKey = key;
        if (!first) void load();
      });
      void load();
      return () => {
        alive = false;
        off();
      };
    },
  };
}
