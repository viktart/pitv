// @ts-check
// A readable default for "This device's name" on the pairing form, e.g. "iPhone · Safari". The hub shows it in the
// paired-devices list and in the "Paired: …" toast on the TV. User-Agent strings are frozen or reduced by browsers, so
// this stays coarse on purpose.

const MAX_LENGTH = 64; // the hub's limit for device_name

/**
 * @param {string} userAgent
 * @param {number} [touchPoints] navigator.maxTouchPoints: iPadOS Safari presents itself as a Mac
 * @returns {string}
 */
export function defaultDeviceName(userAgent, touchPoints = 0) {
  return `${deviceOf(userAgent, touchPoints)} · ${browserOf(userAgent)}`.slice(0, MAX_LENGTH);
}

/** @param {string} ua @param {number} touchPoints */
function deviceOf(ua, touchPoints) {
  if (/iPhone|iPod/.test(ua)) return 'iPhone';
  if (/iPad/.test(ua)) return 'iPad';
  if (/Android/.test(ua)) return /Mobile/.test(ua) ? 'Android phone' : 'Android tablet';
  if (/Macintosh/.test(ua)) return touchPoints > 1 ? 'iPad' : 'Mac';
  if (/Windows/.test(ua)) return 'Windows PC';
  if (/CrOS/.test(ua)) return 'Chromebook';
  if (/Linux|X11/.test(ua)) return 'Linux PC';
  return 'Device';
}

/** @param {string} ua */
function browserOf(ua) {
  if (/EdgiOS|EdgA|Edg\//.test(ua)) return 'Edge';
  if (/OPR\/|OPiOS|Opera/.test(ua)) return 'Opera';
  if (/SamsungBrowser/.test(ua)) return 'Samsung Internet';
  if (/FxiOS|Firefox/.test(ua)) return 'Firefox';
  if (/CriOS/.test(ua)) return 'Chrome';
  if (/Chrome\//.test(ua)) return 'Chrome';
  if (/Safari\//.test(ua) && /Version\//.test(ua)) return 'Safari';
  return 'Browser';
}
