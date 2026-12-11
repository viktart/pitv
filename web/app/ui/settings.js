// @ts-check
// The Settings sheet (this story: the TV's facts, haptics and the trackpad; E15-S08 adds devices, TV and system).

import { SCROLL_SPEED_RANGE, SENSITIVITY_RANGE } from '../core/prefs.js';
import { connectionLabel } from '../core/view-model.js';
import { h } from './dom.js';

/**
 * @param {object} options
 * @param {{ get: () => import('../core/store.js').AppState }} options.store
 * @param {import('../core/protocol.js').HubInfo} options.info
 * @param {string} options.host
 * @param {ReturnType<typeof import('../core/prefs.js').createPrefs>} options.prefs
 * @param {{ supported: boolean, tap: () => void }} options.haptics
 * @param {{ supported: boolean }} options.wakeLock
 * @param {() => void} [options.onChange] a setting that other parts must react to changed
 * @returns {import('./shell.js').Sheet}
 */
export function createSettingsSheet({ store, info, host, prefs, haptics, wakeLock, onChange = () => {} }) {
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

  return {
    title: 'Settings',
    render(body) {
      const state = store.get();
      const rows = [
        ['TV', info.name],
        ['Hub version', info.version],
        ['API', String(info.api)],
        ['Address', host],
        ['This browser', state.deviceId ?? 'not paired'],
        ['Connection', connectionLabel(state.connection).label],
      ];
      body.append(h('h3', { class: 'group' }, 'Trackpad'));
      body.append(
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
        body.append(h('h3', { class: 'group' }, 'Feedback'));
        body.append(
          switchRow('haptics', 'Haptic feedback', () => prefs.haptics, (on) => {
            prefs.haptics = on;
            if (on) haptics.tap(); // a sample, so the switch can be felt
          }),
        );
      }
      body.append(h('h3', { class: 'group' }, 'This TV'));
      body.append(h('dl', { class: 'facts' }, ...rows.flatMap(([k, v]) => [h('dt', {}, k), h('dd', {}, v)])));
    },
  };
}
