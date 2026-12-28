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

/**
 * What "Close app" would close, for its label, or null when there is nothing to close (the home screen, a bare desktop).
 * @param {import('./protocol.js').Foreground | null} foreground
 */
export function closableName(foreground) {
  if (!foreground?.app_id || foreground.app === 'launcher') return null;
  if (foreground.app === 'mpv') return 'the video';
  return foreground.app === 'unknown' || foreground.app === 'desktop' ? 'this window' : foreground.app;
}

/** The next value of a subtitle step button, inside what the hub accepts. */
export const subtitleStep = Object.freeze({
  size: (/** @type {number} */ size, /** @type {number} */ steps) => Math.min(250, Math.max(50, size + 25 * steps)),
  lift: (/** @type {number} */ lift, /** @type {number} */ steps) => Math.min(10, Math.max(0, lift + steps)),
  delay: (/** @type {number} */ delay, /** @type {number} */ steps) =>
    Math.min(60, Math.max(-60, Math.round((delay + 0.5 * steps) * 10) / 10)),
});

/** "1×", "1.25×", "2×". @param {number} factor */
export function speedLabel(factor) {
  return `${Number(factor.toFixed(2))}×`;
}

/** The video of the YouTube app is what plays (E13-S12). @param {import('./protocol.js').Playback | null} playback */
export function isAppVideo(playback) {
  return playback !== null && playback.player === 'app' &&
    (playback.status === 'playing' || playback.status === 'paused');
}

/** Whether the app's video offers a control. @param {import('./protocol.js').Playback | null} playback @param {string} control */
export function appOffers(playback, control) {
  return playback?.app_player?.controls.includes(control) ?? false;
}

/**
 * The strip keeps its place while the YouTube app is in front, with or without a video, so that the D-pad does not move
 * when one starts. `youtube` is the id of the one app the hub ships that has a video to show.
 * @param {{ foreground: import('./protocol.js').Foreground | null, playback: import('./protocol.js').Playback | null }} state
 */
export function showsAppStrip(state) {
  return isAppVideo(state.playback) || state.foreground?.app === 'youtube';
}

/** "YouTube" for its apps.yaml id, else the id with a capital. @param {string} app */
export function appName(app) {
  return app === 'youtube' ? 'YouTube' : app.charAt(0).toUpperCase() + app.slice(1);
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

/** "just now", "5 min ago", "3 h ago", "2 d ago", or "never" when the hub has not seen the device. @param {number | null} ms epoch ms @param {number} now epoch ms */
export function relativeTime(ms, now) {
  if (ms === null) return 'never';
  const s = Math.max(0, Math.round((now - ms) / 1000));
  if (s < 60) return 'just now';
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return `${Math.floor(s / 86400)} d ago`;
}

/** "3 d 4 h", "5 h 12 min", "7 min". @param {number} seconds */
export function formatUptime(seconds) {
  const s = Math.max(0, Math.floor(seconds));
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (d > 0) return `${d} d ${h} h`;
  if (h > 0) return `${h} h ${m} min`;
  return `${m} min`;
}

/**
 * The status view's rows (FR-CTRL-06): label and value for everything the hub reported, skipping what it did not.
 * @param {Record<string, any>} status a `SystemStatus` from the hub
 * @returns {Array<[string, string]>}
 */
export function systemFacts(status) {
  /** @type {Array<[string, string]>} */
  const rows = [];
  /** @param {string} label @param {unknown} value */
  const add = (label, value) => {
    if (value !== undefined && value !== null && value !== '') rows.push([label, String(value)]);
  };
  add('Hub version', status.hub_version);
  if (typeof status.uptime_s === 'number') add('Uptime', formatUptime(status.uptime_s));
  if (Array.isArray(status.ips) && status.ips.length) add('Address', status.ips.join(', '));
  if (status.wifi && typeof status.wifi === 'object') {
    add(
      'Wi-Fi',
      [status.wifi.ssid, typeof status.wifi.signal_dbm === 'number' ? `${status.wifi.signal_dbm} dBm` : ''].filter(
        Boolean,
      ).join(' · '),
    );
  }
  if (typeof status.cpu_temp_c === 'number') add('CPU temperature', `${status.cpu_temp_c.toFixed(1)} °C`);
  if (Array.isArray(status.load) && status.load.length) {
    add(
      'Load',
      status.load.map((n) => Number(n).toFixed(2)).join(' '),
    );
  }
  if (status.mem && typeof status.mem.total_mb === 'number') {
    add('Memory', `${status.mem.used_mb} of ${status.mem.total_mb} MB used`);
  }
  if (status.disk && typeof status.disk.free_gb === 'number') add('Disk free', `${status.disk.free_gb} GB`);
  if (typeof status.throttled === 'string') {
    add('Power', Number.parseInt(status.throttled, 16) === 0 ? 'OK' : `Throttled (${status.throttled})`);
  }
  const v = status.versions ?? {};
  add('mpv', v.mpv);
  add('yt-dlp', v.yt_dlp);
  add('Deno', v.deno);
  add('Display', status.display?.mode);
  return rows;
}

/**
 * @typedef {{ kind: 'subtitles' | 'audio' | 'quality' | 'season' | 'episode', title: string, entries: { id: string | null, label: string, selected: boolean }[] }} TrackMenu
 */

/**
 * The menus Now Playing shows (E13-S11), the same rules as on the phones: Subtitles needs one track or more and gets
 * "Off"; Audio and Quality need a choice, so two or more.
 * @param {import('./protocol.js').Playback | null} playback
 * @returns {TrackMenu[]}
 */
export function trackMenus(playback) {
  const tracks = playback?.tracks;
  if (!tracks) return [];
  const entry = (/** @type {import('./protocol.js').Track} */ t) => ({
    id: t.id,
    label: t.label,
    selected: t.selected,
  });
  /** @type {TrackMenu[]} */
  const menus = [];
  if ((tracks.season?.length ?? 0) >= 2) {
    menus.push({ kind: 'season', title: 'Season', entries: (tracks.season ?? []).map(entry) });
  }
  if ((tracks.episode?.length ?? 0) >= 2) {
    menus.push({ kind: 'episode', title: 'Episode', entries: (tracks.episode ?? []).map(entry) });
  }
  if (tracks.subtitles?.length) {
    const off = { id: null, label: 'Off', selected: !tracks.subtitles.some((t) => t.selected) };
    menus.push({ kind: 'subtitles', title: 'Subtitles', entries: [off, ...tracks.subtitles.map(entry)] });
  }
  if ((tracks.audio?.length ?? 0) >= 2) {
    menus.push({ kind: 'audio', title: 'Audio', entries: (tracks.audio ?? []).map(entry) });
  }
  if ((tracks.quality?.length ?? 0) >= 2) {
    menus.push({ kind: 'quality', title: 'Quality', entries: (tracks.quality ?? []).map(entry) });
  }
  return menus;
}
