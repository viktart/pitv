// @ts-check
// The "TV & audio" sheet: HDMI-CEC power and input, the audio output, and the AirPlay receiver (FR-CTRL-03, -04, FR-MIRROR-02).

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
        'No HDMI-CEC connection found: the TV cannot be switched from here.',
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

      body.append(
        h('h3', { class: 'group' }, 'TV'),
        power,
        h('div', { class: 'row' }, ...buttons),
        note,
        h('h3', { class: 'group' }, 'Audio output'),
        select,
        audioNote,
        h('h3', { class: 'group' }, 'AirPlay'),
        h('p', { class: 'setting' }, h('label', { for: 'airplay' }, 'Let iPhones mirror to this TV'), airplay),
      );

      const off = store.subscribe((state) => {
        const tv = state.tv;
        power.textContent = `Power: ${powerText(tv?.power ?? 'unknown')}`;
        const cec = tv?.cec_available ?? false;
        note.hidden = cec;
        for (const b of buttons) b.disabled = !cec;
        airplay.checked = state.mirroring?.airplay.enabled ?? false;
      });
      void remote.audioOutputs().then(showSinks);
      return off;
    },
  };
}
