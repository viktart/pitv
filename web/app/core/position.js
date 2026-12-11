// @ts-check
// Where the playhead is *now*: the hub reports position once a second, the scrubber moves smoothly in between.

/**
 * @param {import('./protocol.js').Playback | null} playback
 * @param {number} receivedAt wall-clock ms when that snapshot arrived
 * @param {number} now wall-clock ms
 * @returns {number | null} seconds, or null when the hub gave no position
 */
export function displayPosition(playback, receivedAt, now) {
  if (!playback || playback.position === null) return null;
  let position = playback.position;
  if (playback.status === 'playing' && !playback.paused && !playback.live) {
    position += (Math.max(0, now - receivedAt) / 1000) * playback.speed;
  }
  if (playback.duration !== null) position = Math.min(position, playback.duration);
  return Math.max(0, position);
}

/** m:ss, or h:mm:ss from an hour up. @param {number} seconds */
export function formatClock(seconds) {
  const s = Math.max(0, Math.floor(seconds));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const ss = String(s % 60).padStart(2, '0');
  return h > 0 ? `${h}:${String(m).padStart(2, '0')}:${ss}` : `${m}:${ss}`;
}
