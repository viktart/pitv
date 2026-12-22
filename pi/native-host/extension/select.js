// @ts-check
/// <reference path="./types.d.ts" />
// Which video the phone controls (E13-S11): pure, so Deno tests it. The service worker keeps one report per frame.

/**
 * @typedef {{status: 'loading'|'playing'|'paused'|'ended', position: number|null}} Video
 * @typedef {{frameId: number, video: Video|null, area: number, playedAt: number}} FrameReport
 */

/** @param {FrameReport} r */
const isPlaying = (r) => r.video?.status === 'playing' || r.video?.status === 'loading';

/**
 * The video that is playing (the larger one when two play at once), else the one that played most recently.
 * @template {FrameReport} T
 * @param {T[]} reports the frames of the visible tab
 * @returns {T|null}
 */
export function pickActive(reports) {
  const videos = reports.filter((r) => r.video);
  const playing = videos.filter(isPlaying);
  if (playing.length) return playing.reduce((a, b) => (b.area > a.area ? b : a));
  if (!videos.length) return null;
  return videos.reduce((a, b) => (b.playedAt > a.playedAt || (b.playedAt === a.playedAt && b.area > a.area) ? b : a));
}

/**
 * What to tell the hub now: `send` when anything but the position changed, or the position moved and a second passed.
 * @param {object|null} previous the state sent last
 * @param {object|null} next
 * @param {number} sinceMs time since the last send
 */
export function shouldSend(previous, next, sinceMs) {
  if (previous === null || next === null) return previous !== next;
  const strip = (/** @type {any} */ s) => JSON.stringify({ ...s, position: 0 });
  if (strip(previous) !== strip(next)) return true;
  return /** @type {any} */ (previous).position !== /** @type {any} */ (next).position && sinceMs >= 900;
}
