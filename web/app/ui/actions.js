// @ts-check
// Quick actions (E08): the sheet, and a controller that outlives it, so a result still arrives after the sheet is closed.

import { describeRun, groupActions, RunTracker, shouldAnnounce } from '../core/actions.js';
import { confirmDialog } from './confirm.js';
import { h } from './dom.js';
import { glyph } from './glyph.js';

/**
 * @param {object} options
 * @param {{ actions: () => Promise<import('../core/protocol.js').ActionEntry[]> }} options.http
 * @param {ReturnType<typeof import('../core/remote.js').createRemote>} options.remote
 * @param {{ showToast: (text: string) => void, registerSheet: (id: string, sheet: import('./shell.js').Sheet) => void, openSheet: (id: string) => void }} options.shell
 */
export function createActionsController({ http, remote, shell }) {
  const tracker = new RunTracker();
  /** @type {import('../core/protocol.js').ActionEntry[]} */
  let actions = [];
  /** @type {Set<() => void>} */
  const listeners = new Set();
  const changed = () => listeners.forEach((fn) => fn());

  async function load() {
    try {
      actions = await http.actions();
    } catch {
      // keep the old list; the sheet offers a retry
    }
    changed();
  }

  /** @param {import('../core/protocol.js').ActionEntry} action */
  async function run(action) {
    if (tracker.isRunning(action.id)) return;
    if (action.confirm) {
      const yes = await confirmDialog({
        title: action.title,
        message: `Run “${action.title}” on the TV?`,
        confirmLabel: 'Run',
        danger: true,
      });
      if (!yes) return;
    }
    const result = await remote.action(action.id, action.confirm);
    const runId = result && typeof result.run_id === 'string' ? result.run_id : null;
    if (runId) tracker.start(runId, action.id);
    changed();
  }

  /** @param {import('../core/protocol.js').HubEvent} event */
  function onEvent(event) {
    if (!event.known) return;
    if (event.evt === 'actions_changed') {
      void load();
    } else if (event.evt === 'action_finished') {
      const data = event.data;
      tracker.finish(data.run_id);
      const action = actions.find((a) => a.id === data.id);
      changed();
      if (!shouldAnnounce(action, data.exit_code)) return;
      const result = describeRun(action, data);
      if (result.kind === 'toast') {
        shell.showToast(result.text);
        return;
      }
      shell.registerSheet('action-result', {
        title: result.title,
        render(body) {
          body.append(
            h('p', { class: result.ok ? '' : 'bad' }, result.text),
            result.tail === ''
              ? h('p', { class: 'dim' }, 'No output.')
              : h('pre', { class: 'output', tabindex: 0 }, result.tail),
          );
        },
      });
      shell.openSheet('action-result');
    } else if (event.evt === 'toast') {
      shell.showToast(event.data.message);
    }
  }

  /** @type {import('./shell.js').Sheet} */
  const sheet = {
    title: 'Actions',
    render(body) {
      const status = h('p', { class: 'dim', role: 'status' });
      const list = h('div', { class: 'stack' });
      body.append(status, list);

      function draw() {
        status.hidden = actions.length > 0;
        status.textContent = actions.length === 0 ? 'No actions are set up on the TV.' : '';
        list.replaceChildren(
          ...groupActions(actions).map((group) =>
            h(
              'section',
              { class: 'action-group' },
              group.name ? h('h3', { class: 'group' }, group.name) : null,
              h('div', { class: 'tiles' }, ...group.items.map(tile)),
            )
          ),
        );
      }

      /** @param {import('../core/protocol.js').ActionEntry} action */
      function tile(action) {
        const running = tracker.isRunning(action.id);
        const button = h(
          'button',
          {
            class: 'btn tile',
            type: 'button',
            'data-action': action.id,
            'aria-busy': running ? 'true' : null,
            disabled: running,
          },
          running ? h('span', { class: 'spinner', role: 'img', 'aria-label': 'Running' }) : glyph(action.icon),
          h('span', { class: 'tile-title' }, action.title),
        );
        button.addEventListener('click', () => void run(action));
        return button;
      }

      listeners.add(draw);
      draw();
      void load();
      return () => void listeners.delete(draw);
    },
  };

  return {
    sheet,
    onEvent,
    /** Fetch the list now (the page just connected). */
    load,
    /** The connection dropped: whatever was running is unknown. */
    reset() {
      tracker.clear();
      changed();
    },
  };
}
