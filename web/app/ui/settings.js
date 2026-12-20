// @ts-check
// The Settings sheet: this TV (and forgetting this browser), paired devices, the trackpad and haptics, how links play,
// a shortcut to TV & audio, the system (status, restart, reboot, shut down) and what is running.

import { SCROLL_SPEED_RANGE, SENSITIVITY_RANGE, SHARE_MODES, SPONSORBLOCK_CHOICES } from '../core/prefs.js';
import { connectionLabel, relativeTime, systemFacts } from '../core/view-model.js';
import { bookmarklet } from '../core/links.js';
import { confirmDialog } from './confirm.js';
import { h } from './dom.js';

const SHARE_LABELS = /** @type {Record<string, string>} */ ({
  auto: 'Automatic',
  now: 'Play now',
  queue: 'Add to queue',
  browser: 'Open in browser',
  app: 'YouTube app (YouTube links)',
});
const SPONSORBLOCK_LABELS = /** @type {Record<string, string>} */ ({
  default: "The TV's setting",
  on: 'Skip sponsor segments',
  off: 'Never skip',
});

/**
 * @param {object} options
 * @param {{ get: () => import('../core/store.js').AppState }} options.store
 * @param {import('../core/protocol.js').HubInfo} options.info
 * @param {string} options.host
 * @param {ReturnType<typeof import('../core/prefs.js').createPrefs>} options.prefs
 * @param {{ supported: boolean, tap: () => void }} options.haptics
 * @param {{ supported: boolean }} options.wakeLock
 * @param {{ devices: () => Promise<import('../core/protocol.js').DeviceEntry[]>, revokeDevice: (id: string) => Promise<void>, systemStatus: () => Promise<Record<string, any>>, logout: (revoke?: boolean) => Promise<void> }} options.http
 * @param {ReturnType<typeof import('../core/remote.js').createRemote>} options.remote
 * @param {() => void} [options.onChange] a setting that other parts must react to changed
 * @param {() => void} [options.onForget] this browser is being forgotten (so the pairing screen can say why)
 * @param {() => number} [options.now]
 * @returns {import('./shell.js').Sheet}
 */
export function createSettingsSheet(
  {
    store,
    info,
    host,
    prefs,
    haptics,
    wakeLock,
    http,
    remote,
    onChange = () => {},
    onForget = () => {},
    now = () => Date.now(),
  },
) {
  /** @param {string} id @param {string} label @param {() => boolean} get @param {(on: boolean) => void} set */
  function switchRow(id, label, get, set) {
    const input = h('input', {
      id,
      type: 'checkbox',
      checked: get(),
      onChange: () => {
        set(input.checked);
        onChange();
      },
    });
    return h('p', { class: 'setting' }, h('label', { for: id }, label), input);
  }

  /** @param {string} id @param {string} label @param {{ min: number, max: number, step: number }} range @param {() => number} get @param {(v: number) => void} set */
  function sliderRow(id, label, range, get, set) {
    const value = h('span', { class: 'dim value' }, `${get().toFixed(1)}×`);
    const input = h('input', {
      id,
      type: 'range',
      min: range.min,
      max: range.max,
      step: range.step,
      value: get(),
      onInput: () => {
        set(Number(input.value));
        value.textContent = `${Number(input.value).toFixed(1)}×`;
        onChange();
      },
    });
    return h('div', { class: 'setting slider' }, h('label', { for: id }, label, ' ', value), input);
  }

  /** @param {string} id @param {string} label @param {readonly string[]} values @param {Record<string, string>} names @param {() => string} get @param {(v: any) => void} set */
  function selectRow(id, label, values, names, get, set) {
    const select = h(
      'select',
      { id, class: 'field', onChange: () => set(select.value) },
      ...values.map((v) => h('option', { value: v, selected: v === get() }, names[v] ?? v)),
    );
    return h('div', { class: 'setting select' }, h('label', { for: id }, label), select);
  }

  /**
   * A bookmark that sends the page you are on to the TV: its code to copy, and how to save it in Safari or Chrome.
   * (A bookmarklet cannot be dragged on a phone, so it is copied and pasted into a bookmark's address.)
   */
  function bookmarkletBox() {
    const code = bookmarklet(location.origin);
    if (code === '') return document.createDocumentFragment(); // an origin we cannot quote safely: no bookmark offered
    const box = h('textarea', {
      class: 'field code',
      readonly: true,
      rows: 3,
      'aria-label': 'Bookmark code',
      spellcheck: 'false',
    }, code);
    const copy = h('button', { class: 'btn', type: 'button' }, 'Copy the code');
    copy.addEventListener('click', async () => {
      try {
        await navigator.clipboard.writeText(code);
      } catch {
        box.focus();
        box.select(); // no clipboard access here: the code is selected, copy it by hand
      }
      copy.textContent = 'Copied';
      setTimeout(() => (copy.textContent = 'Copy the code'), 2000);
    });
    return h(
      'details',
      { class: 'bookmarklet' },
      h('summary', {}, 'Send the page you are on, from your browser'),
      h(
        'p',
        { class: 'dim' },
        'Save a bookmark that sends the current page to the TV. It only opens a page here; you still choose what the TV does.',
      ),
      box,
      copy,
      h(
        'ol',
        { class: 'dim' },
        h('li', {}, 'Copy the code above.'),
        h(
          'li',
          {},
          'Safari (iPhone): bookmark any page (Share, Add Bookmark), open Bookmarks, tap Edit, tap that bookmark, name it "Send to Pi TV", and paste the code as its address.',
        ),
        h(
          'li',
          {},
          'Chrome (Android): bookmark any page (menu, star), open Bookmarks, edit it, name it "Send to Pi TV", and paste the code into the URL.',
        ),
        h('li', {}, 'On a video page, open the bookmark. It opens this remote with the link ready.'),
      ),
    );
  }

  /** @param {Array<[string, string]>} rows */
  const facts = (rows) => h('dl', { class: 'facts' }, ...rows.flatMap(([k, v]) => [h('dt', {}, k), h('dd', {}, v)]));

  return {
    title: 'Settings',
    render(body, context) {
      const state = store.get();
      let alive = true;

      // --- this TV
      const forget = h('button', { class: 'btn danger', type: 'button' }, 'Forget this TV');
      forget.addEventListener('click', async () => {
        const yes = await confirmDialog({
          title: 'Forget this TV?',
          message: 'This browser is removed from the TV. You will need the code on the TV to pair it again.',
          confirmLabel: 'Forget',
          danger: true,
        });
        if (!yes) return;
        onForget();
        try {
          await http.logout(true);
        } catch {
          // already gone or unreachable: the connection state takes it from here
        }
      });

      // --- paired devices
      const devices = h('ul', { class: 'device-list' });
      const devicesNote = h('p', { class: 'dim', role: 'status' }, 'Loading…');
      async function loadDevices() {
        try {
          const list = await http.devices();
          if (!alive) return;
          devicesNote.hidden = list.length > 0;
          devicesNote.textContent = list.length === 0 ? 'No devices.' : '';
          devices.replaceChildren(...list.map(deviceRow));
        } catch {
          if (!alive) return;
          devicesNote.hidden = false;
          devicesNote.textContent = 'Could not load the devices.';
        }
      }
      /** @param {import('../core/protocol.js').DeviceEntry} d */
      function deviceRow(d) {
        const detail = `${d.platform} · ${d.is_self ? 'this browser' : `seen ${relativeTime(d.last_seen, now())}`}`;
        const revoke = h('button', { class: 'btn small', type: 'button', 'aria-label': `Remove ${d.name}` }, 'Remove');
        revoke.addEventListener('click', async () => {
          const yes = await confirmDialog({
            title: `Remove ${d.name}?`,
            message: 'It will have to pair again with a new code.',
            confirmLabel: 'Remove',
            danger: true,
          });
          if (!yes) return;
          try {
            await http.revokeDevice(d.id);
          } catch {
            devicesNote.hidden = false;
            devicesNote.textContent = 'Could not remove it.';
          }
          void loadDevices();
        });
        return h(
          'li',
          { class: 'device', 'data-id': d.id },
          h('div', {}, h('div', { class: 'device-name' }, d.name), h('div', { class: 'dim' }, detail)),
          d.is_self ? null : revoke,
        );
      }

      // --- system
      const systemBox = h('div', {}, h('p', { class: 'dim' }, 'Loading…'));
      async function loadSystem() {
        try {
          const status = await http.systemStatus();
          if (alive) systemBox.replaceChildren(facts(systemFacts(status)));
        } catch {
          if (alive) systemBox.replaceChildren(h('p', { class: 'dim' }, 'Could not read the status.'));
        }
      }
      /** @param {'restart_hub' | 'reboot' | 'shutdown'} op @param {string} label @param {string} message */
      function systemButton(op, label, message) {
        const b = h('button', { class: 'btn danger', type: 'button' }, label);
        b.addEventListener('click', async () => {
          const yes = await confirmDialog({ title: `${label}?`, message, confirmLabel: label, danger: true });
          if (yes) void remote.system(op, true);
        });
        return b;
      }

      body.append(
        h('h3', { class: 'group' }, 'This TV'),
        facts([
          ['TV', info.name],
          ['Address', host],
          ['This browser', state.deviceId ?? 'not paired'],
          ['Connection', connectionLabel(state.connection).label],
        ]),
        forget,
        h('h3', { class: 'group' }, 'Paired devices'),
        devicesNote,
        devices,
        h('h3', { class: 'group' }, 'Input'),
        sliderRow(
          'sensitivity',
          'Pointer speed',
          SENSITIVITY_RANGE,
          () => prefs.sensitivity,
          (v) => (prefs.sensitivity = v),
        ),
        sliderRow(
          'scroll-speed',
          'Scroll speed',
          SCROLL_SPEED_RANGE,
          () => prefs.scrollSpeed,
          (v) => (prefs.scrollSpeed = v),
        ),
        switchRow(
          'natural',
          'Natural scrolling (the page follows your fingers)',
          () => prefs.natural,
          (on) => (prefs.natural = on),
        ),
        switchRow('inertia', 'Scroll momentum', () => prefs.inertia, (on) => (prefs.inertia = on)),
      );
      if (wakeLock.supported) {
        body.append(
          switchRow(
            'keep-awake',
            'Keep the screen on while using the trackpad',
            () => prefs.keepAwake,
            (on) => (prefs.keepAwake = on),
          ),
        );
      }
      if (haptics.supported) {
        body.append(
          switchRow('haptics', 'Haptic feedback', () => prefs.haptics, (on) => {
            prefs.haptics = on;
            if (on) haptics.tap(); // a sample, so the switch can be felt
          }),
        );
      }
      body.append(
        h('h3', { class: 'group' }, 'Links you send'),
        selectRow(
          'share-mode',
          'How a link plays',
          SHARE_MODES,
          SHARE_LABELS,
          () => prefs.shareMode,
          (v) => (prefs.shareMode = v),
        ),
        selectRow(
          'sponsorblock',
          'SponsorBlock',
          SPONSORBLOCK_CHOICES,
          SPONSORBLOCK_LABELS,
          () => prefs.sponsorblock,
          (v) => (prefs.sponsorblock = v),
        ),
        bookmarkletBox(),
        h('h3', { class: 'group' }, 'TV and audio'),
        h('button', { class: 'btn', type: 'button', onClick: () => context.openSheet('tv') }, 'Open TV & audio'),
        h('h3', { class: 'group' }, 'System'),
        systemBox,
        h(
          'div',
          { class: 'row wrap' },
          systemButton('restart_hub', 'Restart hub', 'Restart the Pi TV hub? The remote reconnects in a few seconds.'),
          systemButton(
            'reboot',
            'Reboot',
            'Reboot the Pi? The TV goes dark for about a minute and the remote reconnects when it is back.',
          ),
          systemButton('shutdown', 'Shut down', 'Shut down the Pi? You will have to switch it on again by hand.'),
        ),
        h('h3', { class: 'group' }, 'About'),
        facts([
          ['Pi TV web client', 'served by the hub'],
          ['Hub version', info.version],
          ['API', String(info.api)],
        ]),
      );
      void loadDevices();
      void loadSystem();
      return () => {
        alive = false;
      };
    },
  };
}
