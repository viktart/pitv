// @ts-check
// Pure text and labels for the screens (no DOM), so they can be tested.

/**
 * The status pill: one of "Connected", "Connecting…", "Reconnecting…" or "Offline".
 * @param {string} connection a ConnectionState from client.js
 * @returns {{ label: string, tone: 'ok' | 'wait' | 'off' }}
 */
export function connectionLabel(connection) {
  switch (connection) {
    case 'connected':
      return { label: 'Connected', tone: 'ok' };
    case 'connecting':
      return { label: 'Connecting…', tone: 'wait' };
    case 'reconnecting':
      return { label: 'Reconnecting…', tone: 'wait' };
    default:
      return { label: 'Offline', tone: 'off' };
  }
}

/** The line under the pill while the TV cannot be reached. @param {string} connection */
export function connectionBanner(connection) {
  if (connection === 'connected') return '';
  if (connection === 'connecting') return 'Connecting to the TV…';
  if (connection === 'reconnecting') return 'Lost the TV. Reconnecting…';
  return 'Not connected to the TV.';
}

/** @param {number} seconds @returns {string} m:ss */
export function formatCountdown(seconds) {
  const s = Math.max(0, Math.ceil(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

/**
 * One line for "what the TV is doing", from the hub snapshot.
 * @param {{ foreground: import('./protocol.js').Foreground | null, playback: import('./protocol.js').Playback | null }} state
 */
export function onTvSummary(state) {
  const playback = state.playback;
  if (playback && (playback.status === 'playing' || playback.status === 'paused' || playback.status === 'loading')) {
    const title = playback.item?.title || playback.item?.url || 'a video';
    const verb = playback.status === 'paused' ? 'Paused' : playback.status === 'loading' ? 'Loading' : 'Playing';
    return `${verb}: ${title}`;
  }
  const app = state.foreground?.app;
  if (!app) return 'Waiting for the TV…';
  if (app === 'launcher') return 'Home screen';
  if (app === 'desktop') return 'Desktop';
  if (app === 'mirroring') return 'Mirroring a phone';
  if (app === 'mpv') return 'Video player';
  if (app === 'unknown') return 'Something else is open';
  return app;
}

/** "1×", "1.25×", "2×". @param {number} factor */
export function speedLabel(factor) {
  return `${Number(factor.toFixed(2))}×`;
}

/** Speeds offered as chips (hub accepts 0.25 to 3.0). */
export const SPEEDS = Object.freeze([1, 1.25, 1.5, 2]);

/** The host of a media URL without "www.", for the line under the title. @param {string} url */
export function hostOf(url) {
  try {
    return new URL(url).hostname.replace(/^www\./, '');
  } catch {
    return '';
  }
}

/** "Up next · 3 in queue" and friends. @param {number} count */
export function queueLabel(count) {
  return count === 0 ? 'Queue is empty' : count === 1 ? '1 in queue' : `${count} in queue`;
}
