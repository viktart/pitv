// @ts-check
// The remote's commands, in one place: what each button sends. Errors never throw into the UI; they go to `onError`
// (a toast). Nothing is queued while offline: the client rejects at once with `disconnected`.

/** A video is loaded (so Play/Pause means the player, not the media key). @param {import('./protocol.js').Playback | null} playback */
export function hasMedia(playback) {
  return playback !== null &&
    (playback.status === 'playing' || playback.status === 'paused' || playback.status === 'loading');
}

/** @param {import('./protocol.js').Playback | null} playback */
export function isPlaying(playback) {
  return playback !== null && playback.status === 'playing' && !playback.paused;
}

/** What to tell the user about a failed command. @param {any} error */
export function describeError(error) {
  switch (error?.code) {
    case 'disconnected':
      return 'Not connected to the TV.';
    case 'timeout':
      return 'The TV did not answer.';
    default:
      return String(error?.message || 'That did not work.');
  }
}

/**
 * @param {object} options
 * @param {{ send: (cmd: string, args?: Record<string, unknown>, timeoutMs?: number) => Promise<any> }} options.client
 * @param {() => import('./protocol.js').Playback | null} options.playback the latest playback snapshot
 * @param {(error: unknown) => void} [options.onError]
 */
export function createRemote({ client, playback, onError = () => {} }) {
  /** @param {string} cmd @param {Record<string, unknown>} [args] @param {number} [timeoutMs] */
  const run = (cmd, args = {}, timeoutMs) =>
    client.send(cmd, args, timeoutMs).catch((error) => {
      onError(error);
      return null;
    });
  return {
    /** A named key: up, down, left, right, ok, back, menu, enter, esc, backspace, tab, f11, … @param {string} name */
    key: (name) => run('key', { key: name }),
    /** A shortcut such as `ctrl+l` or `alt+left`. @param {string} combo */
    combo: (combo) => run('key', { combo }),
    /** Type text on the TV (any Unicode; at most 4096 bytes per call). @param {string} text */
    text: (text) => run('text', { text }),
    /** @param {'home' | 'desktop' | 'tv'} to */
    nav: (to) => run('nav', { to }),
    /** The player when something is loaded, else the media key. */
    playPause: () => (hasMedia(playback()) ? run('playback', { op: 'toggle' }) : run('key', { key: 'playpause' })),
    /** @param {number} seconds negative = back */
    seek: (seconds) => run('playback', { op: 'seek', value: seconds }),
    /** @param {number} seconds absolute position */
    seekTo: (seconds) => run('playback', { op: 'seek_to', value: seconds }),
    /**
     * One step of a scrub from the touch surface (E15-S13): begin, move (at most 30/s), end or cancel.
     * @param {'begin' | 'move' | 'end' | 'cancel'} phase @param {number} [position] absolute seconds
     */
    scrub: (phase, position) =>
      run('playback', { op: 'scrub', value: position === undefined ? { phase } : { phase, position } }),
    /** @param {number} factor */
    speed: (factor) => run('playback', { op: 'speed', value: factor }),
    stop: () => run('playback', { op: 'stop' }),
    /**
     * A control of the YouTube app's video (E13-S12): `next`, `previous`, `subtitles`, or `speed_step` with `down`/`up`.
     * @param {string} op @param {string} [value]
     */
    appControl: (op, value) => run('playback', value === undefined ? { op } : { op, value }),
    /** Choose a menu entry; `id` null turns subtitles off. @param {'subtitles' | 'audio' | 'quality' | 'season' | 'episode'} kind @param {string | null} id */
    selectTrack: (kind, id) => run('playback', { op: 'select_track', value: { kind, id } }),
    /** Full screen for a video in a web page, or back. @param {boolean} on */
    fill: (on) => run('playback', { op: 'fill', value: on }),
    /** Change some of the subtitle settings (only the fields given), or `{ reset: true }`. @param {Record<string, unknown>} value */
    subtitleStyle: (value) => run('playback', { op: 'subtitle_style', value }),
    /** @param {number} percent signed */
    volumeStep: (percent) => run('volume', { op: 'step', value: percent }),
    toggleMute: () => run('volume', { op: 'toggle_mute' }),
    /** @param {string} id */
    queueRemove: (id) => run('queue', { op: 'remove', item_id: id }),
    queueClear: () => run('queue', { op: 'clear' }),
    /** Open an app from `apps.yaml` (or focus it if it already runs). Resolves `{ result }`, or null on failure. @param {string} id */
    launch: (id) => run('launch', { app: id }),
    /** @param {string} id */
    closeApp: (id) => run('close_app', { app: id }),
    /** Close whatever is in front on the TV. */
    closeFront: () => run('close_app'),
    /** Run a quick action. Resolves `{ run_id }` (the result arrives as an `action_finished` event), or null on failure. @param {string} id @param {boolean} [confirm] */
    action: (id, confirm = false) => run('action', { id, confirm }),
    /** @param {'wake' | 'standby' | 'activate_input' | 'status'} op */
    tv: (op) => run('tv', { op }),
    /**
     * Bluetooth audio devices (E16). Pairing and connecting can take a while, so they wait up to a minute for the hub's answer.
     * @param {'list' | 'scan' | 'stop_scan' | 'pair' | 'connect' | 'disconnect' | 'forget'} op @param {string} [address]
     */
    bluetooth: (op, address) =>
      run('bluetooth', address ? { op, address } : { op }, op === 'pair' || op === 'connect' ? 60_000 : undefined),
    /** Read or change the sound settings (E16-S03). @param {Record<string, unknown>} [args] */
    audioSettings: (args = { op: 'get' }) => run('audio_settings', args),
    /** The audio outputs, with `default` marking the current one. */
    audioOutputs: () => run('audio_output', { op: 'list' }),
    /** @param {string} sinkId */
    setAudioOutput: (sinkId) => run('audio_output', { op: 'set', sink_id: sinkId }),
    /** @param {boolean} on the AirPlay receiver */
    airplay: (on) => run('mirror', { op: on ? 'airplay_enable' : 'airplay_disable' }),
    /** @param {'restart_hub' | 'reboot' | 'shutdown'} op @param {boolean} confirm */
    system: (op, confirm) => run('system', { op, confirm }),
  };
}
