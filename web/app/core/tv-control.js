// @ts-check
// How the web client reaches the TV (E10-S12, FR-CTRL-10). A browser has no infrared emitter, so it is HDMI-CEC or nothing.
// Same rule and test table (`protocol/tv-control-cases.json`) as `PiTVKit` and `:core`.

/**
 * @param {object} o
 * @param {boolean | null} o.cecAvailable `state.tv.cec_available`, or null before the hub's state is known
 * @param {boolean} o.hasEmitter this device can transmit infrared (never a browser)
 * @param {boolean} o.hasIrSet the hub or this device has a saved code set
 * @returns {'cec' | 'infrared' | 'setup' | 'none'}
 */
export function tvControlMethod({ cecAvailable, hasEmitter, hasIrSet }) {
  if (cecAvailable === true) return 'cec';
  if (!hasEmitter) return 'none';
  if (hasIrSet) return 'infrared';
  return cecAvailable === false ? 'setup' : 'none';
}

/** What Settings says instead of buttons when there is nothing to press. */
export const TV_UNAVAILABLE =
  "TV control isn't available: the TV doesn't answer HDMI-CEC and this phone has no infrared.";
