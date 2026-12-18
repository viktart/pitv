// @ts-check
// The "TV & audio" sheet: HDMI-CEC power and input, the audio output, and the AirPlay receiver (FR-CTRL-03, -04, FR-MIRROR-02).

import { TV_UNAVAILABLE, tvControlMethod } from '../core/tv-control.js';
import { parseAudioSettings, parseBluetooth } from '../core/protocol.js';
import { confirmDialog } from './confirm.js';
import { h } from './dom.js';

/** @param {string} power */
const powerText = (power) => (power === 'on' ? 'On' : power === 'standby' ? 'Standby' : 'Unknown');

/**
 * @param {object} options
 * @param {ReturnType<typeof import('../core/remote.js').createRemote>} options.remote
 * @param {{ get: () => import('../core/store.js').AppState, subscribe: (fn: (s: import('../core/store.js').AppState) => void) => () => void }} options.store
 * @returns {import('./shell.js').Sheet}
 */
export function createTvSheet({ remote, store }) {
  return {
    title: 'TV & audio',
    render(body) {
      // --- TV power and input
      const power = h('p', { class: 'setting-line' });
      const note = h(
        'p',
        { class: 'dim', hidden: true },
        TV_UNAVAILABLE,
      );
      /** @param {string} label @param {'wake' | 'standby' | 'activate_input'} op */
      const tvButton = (label, op) =>
        h('button', { class: 'btn', type: 'button', 'data-tv': op, onClick: () => void remote.tv(op) }, label);
      const buttons = [
        tvButton('Turn on', 'wake'),
        tvButton('Standby', 'standby'),
        tvButton('Switch to Pi', 'activate_input'),
      ];

      // --- audio output
      const select = h('select', { id: 'audio-output', class: 'field', 'aria-label': 'Audio output' });
      const audioNote = h('p', { class: 'dim', hidden: true });
      /** @param {{ sinks?: Array<{ id: string, name: string, default: boolean }> } | null} result */
      function showSinks(result) {
        const sinks = result?.sinks ?? [];
        audioNote.hidden = sinks.length > 0;
        audioNote.textContent = sinks.length === 0 ? 'No audio outputs found.' : '';
        select.hidden = sinks.length === 0;
        select.replaceChildren(...sinks.map((s) => h('option', { value: s.id, selected: s.default }, s.name)));
      }
      select.addEventListener('change', async () => showSinks(await remote.setAudioOutput(select.value)));

      // --- AirPlay
      const airplay = h('input', {
        id: 'airplay',
        type: 'checkbox',
        onChange: async () => {
          const result = await remote.airplay(airplay.checked);
          if (result === null) airplay.checked = !airplay.checked; // the hub refused: show the truth again
        },
      });

      // --- Bluetooth (E16)
      const btNote = h('p', { class: 'dim', hidden: true });
      const btList = h('ul', { class: 'bt-list', 'aria-label': 'Bluetooth audio devices' });
      const scanButton = h('button', { class: 'btn', type: 'button', 'data-bt': 'scan' }, 'Scan for speakers');
      /** @type {import('../core/protocol.js').BluetoothState | null} */
      let bt = null;
      /** The answer to a Bluetooth command is the new list, which this phone shows at once (the event may not repeat it). @param {Parameters<typeof remote.bluetooth>[0]} op @param {string} [address] */
      const btCall = async (op, address) => {
        const result = await remote.bluetooth(op, address);
        if (result) showBluetooth(parseBluetooth(result));
      };
      /** @param {Record<string, unknown>} [args] */
      const settingsCall = async (args) => {
        const result = await remote.audioSettings(args);
        if (result) showSettings(parseAudioSettings(result));
      };
      scanButton.addEventListener('click', () => void btCall(bt?.scanning ? 'stop_scan' : 'scan'));
      /** @param {import('../core/protocol.js').BluetoothDevice} d */
      function deviceRow(d) {
        const working = bt?.pairing === d.address;
        const state = working ? 'Pairing…' : d.connected ? 'Connected' : d.paired ? 'Paired' : 'Not paired';
        /** @param {string} label @param {() => void} fn @param {string} [cls] */
        const button = (label, fn, cls = '') =>
          h('button', { class: `btn ${cls}`.trim(), type: 'button', disabled: working, onClick: fn }, label);
        const actions = [];
        if (!d.paired) actions.push(button('Pair', () => void btCall('pair', d.address), 'primary'));
        else {
          actions.push(
            d.connected
              ? button('Disconnect', () => void btCall('disconnect', d.address))
              : button('Connect', () => void btCall('connect', d.address)),
            button('Forget', async () => {
              const ok = await confirmDialog({
                title: `Forget ${d.name}?`,
                message: 'It will have to be paired again.',
                confirmLabel: 'Forget',
                danger: true,
              });
              if (ok) void btCall('forget', d.address);
            }, 'danger'),
          );
        }
        return h(
          'li',
          { class: 'bt-device', 'data-address': d.address },
          h('span', { class: 'bt-name' }, d.name),
          h('span', { class: 'dim' }, state),
          h('span', { class: 'row' }, ...actions),
        );
      }
      /** @param {import('../core/protocol.js').BluetoothState | null} state */
      function showBluetooth(state) {
        bt = state;
        scanButton.textContent = state?.scanning ? 'Stop scanning' : 'Scan for speakers';
        scanButton.disabled = !state?.available;
        btNote.hidden = state === null || state.available;
        btNote.textContent = state && !state.available ? 'No Bluetooth adapter is ready on the Pi.' : '';
        const devices = state?.devices ?? [];
        btList.replaceChildren(
          ...(devices.length ? devices.map(deviceRow) : [
            h(
              'li',
              { class: 'dim' },
              state?.scanning ? 'Looking… put the speaker in pairing mode.' : 'No audio devices yet.',
            ),
          ]),
        );
      }

      // --- sound settings (E16-S03)
      const maxInput = h('input', {
        id: 'max-volume',
        type: 'range',
        min: '30',
        max: '150',
        step: '5',
        'aria-label': 'Volume ceiling',
      });
      const maxText = h('span', { class: 'dim' });
      const startOn = h('input', { id: 'start-on', type: 'checkbox' });
      const startInput = h('input', {
        id: 'start-volume',
        type: 'range',
        min: '0',
        max: '100',
        step: '5',
        'aria-label': 'Start volume',
      });
      const startText = h('span', { class: 'dim' });
      const delayInput = h('input', {
        id: 'audio-delay',
        type: 'range',
        min: '-500',
        max: '1000',
        step: '10',
        'aria-label': 'Audio delay',
      });
      const delayText = h('span', { class: 'dim' });
      const testButton = h('button', { class: 'btn', type: 'button', 'data-audio': 'test' }, 'Play a test sound');
      /** @type {import('../core/protocol.js').AudioSettings | null} */
      let settings = null;
      const outputName = () => select.selectedOptions[0]?.textContent ?? store.get().volume?.sink?.name ?? '';
      /** @param {import('../core/protocol.js').AudioSettings | null} s */
      function showSettings(s) {
        settings = s;
        if (!s) return;
        maxInput.value = String(s.max_volume);
        maxText.textContent = `${s.max_volume}%`;
        startOn.checked = s.start_volume !== null;
        startInput.disabled = !startOn.checked;
        startInput.value = String(s.start_volume ?? 30);
        startText.textContent = s.start_volume === null ? 'off' : `${s.start_volume}%`;
        const ms = s.delay_ms[outputName()] ?? 0;
        delayInput.value = String(ms);
        delayText.textContent = `${ms > 0 ? '+' : ''}${ms} ms`;
      }
      maxInput.addEventListener('change', () => void settingsCall({ op: 'set', max_volume: Number(maxInput.value) }));
      startOn.addEventListener('change', () =>
        void settingsCall(
          startOn.checked
            ? { op: 'set', start_volume: Number(startInput.value) }
            : { op: 'set', clear_start_volume: true },
        ));
      startInput.addEventListener(
        'change',
        () => void settingsCall({ op: 'set', start_volume: Number(startInput.value) }),
      );
      delayInput.addEventListener('input', () => (delayText.textContent = `${Number(delayInput.value)} ms`));
      delayInput.addEventListener(
        'change',
        () => void settingsCall({ op: 'set', output: outputName(), delay_ms: Number(delayInput.value) }),
      );
      testButton.addEventListener('click', () => void settingsCall({ op: 'test' }));

      body.append(
        h('h3', { class: 'group' }, 'TV'),
        power,
        h('div', { class: 'row' }, ...buttons),
        note,
        h('h3', { class: 'group' }, 'Audio output'),
        select,
        audioNote,
        h('h3', { class: 'group' }, 'Sound'),
        h('p', { class: 'setting' }, h('label', { for: 'max-volume' }, 'Volume ceiling'), maxInput, maxText),
        h('p', { class: 'setting' }, h('label', { for: 'start-on' }, 'Start volume'), startOn, startInput, startText),
        h(
          'p',
          { class: 'setting' },
          h('label', { for: 'audio-delay' }, 'Audio delay for this output'),
          delayInput,
          delayText,
        ),
        h('p', { class: 'dim' }, 'Bluetooth speakers play a little late: move the slider until lips and sound match.'),
        testButton,
        h('h3', { class: 'group' }, 'Bluetooth'),
        h('div', { class: 'row' }, scanButton),
        btNote,
        btList,
        h('h3', { class: 'group' }, 'AirPlay'),
        h('p', { class: 'setting' }, h('label', { for: 'airplay' }, 'Let iPhones mirror to this TV'), airplay),
      );

      const off = store.subscribe((state) => {
        const tv = state.tv;
        power.textContent = `Power: ${powerText(tv?.power ?? 'unknown')}`;
        const cec =
          tvControlMethod({ cecAvailable: tv?.cec_available ?? null, hasEmitter: false, hasIrSet: false }) === 'cec';
        note.hidden = cec || tv === null || tv === undefined;
        for (const b of buttons) b.hidden = !cec; // a button that cannot work is not shown (FR-CTRL-10)
        airplay.checked = state.mirroring?.airplay.enabled ?? false;
        if (state.bluetooth && state.bluetooth !== bt) showBluetooth(state.bluetooth);
        if (state.audioSettings && state.audioSettings !== settings) showSettings(state.audioSettings);
      });
      void remote.audioOutputs().then((r) => {
        showSinks(r);
        showSettings(settings);
      });
      void btCall('list');
      void settingsCall();
      return () => {
        off();
        if (bt?.scanning) void btCall('stop_scan'); // a scan the user walked away from ends with the sheet
      };
    },
  };
}
